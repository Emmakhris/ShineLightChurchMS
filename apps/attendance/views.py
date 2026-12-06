from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView

from apps.core.mixins import StaffPermissionMixin, leader_group_scope
from apps.members.models import Member

from .forms import HeadCountForm, MeetingForm, VisitorForm
from .models import AttendanceRecord, HeadCount, Meeting, Visitor


def scoped_meetings(user):
    qs = Meeting.objects.select_related("group", "headcount")
    scope = leader_group_scope(user)
    if scope is not None:
        qs = qs.filter(group_id__in=scope)
    return qs


class MeetingListView(StaffPermissionMixin, ListView):
    permission_required = "attendance.view_meeting"
    template_name = "attendance/meeting_list.html"
    paginate_by = 25

    def get_queryset(self):
        qs = scoped_meetings(self.request.user).annotate(
            present=Count("records", filter=Q(records__present=True))
        )
        if t := self.request.GET.get("type"):
            qs = qs.filter(meeting_type=t)
        if start := self.request.GET.get("start"):
            qs = qs.filter(date__gte=start)
        if end := self.request.GET.get("end"):
            qs = qs.filter(date__lte=end)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["types"] = Meeting.MeetingType.choices
        return ctx


class MeetingCreateView(StaffPermissionMixin, CreateView):
    permission_required = "attendance.add_meeting"
    model = Meeting
    form_class = MeetingForm
    template_name = "form.html"
    extra_context = {"title": "New service or meeting"}

    def get_initial(self):
        initial = super().get_initial()
        if group := self.request.GET.get("group"):
            initial.update(group=group, meeting_type=Meeting.MeetingType.GROUP)
        return initial

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["group_scope"] = leader_group_scope(self.request.user)
        return kwargs


class MeetingUpdateView(StaffPermissionMixin, UpdateView):
    permission_required = "attendance.change_meeting"
    form_class = MeetingForm
    template_name = "form.html"
    extra_context = {"title": "Edit service or meeting"}

    def get_queryset(self):
        return scoped_meetings(self.request.user)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["group_scope"] = leader_group_scope(self.request.user)
        return kwargs


class MeetingDetailView(StaffPermissionMixin, DetailView):
    permission_required = "attendance.view_meeting"
    template_name = "attendance/meeting_detail.html"

    def get_queryset(self):
        return scoped_meetings(self.request.user)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        meeting = self.object
        hc = getattr(meeting, "headcount", None)
        ctx["headcount_form"] = HeadCountForm(instance=hc)
        roster = meeting.group.members.active() if meeting.group_id else Member.objects.active()
        present_ids = set(meeting.records.filter(present=True).values_list("member_id", flat=True))
        ctx["roster"] = [(m, m.pk in present_ids) for m in roster.order_by("last_name", "first_name")]
        ctx["present_count"] = len(present_ids)
        ctx["visitors"] = meeting.visitors.all()
        return ctx


class HeadCountSaveView(StaffPermissionMixin, View):
    permission_required = "attendance.add_headcount"

    def post(self, request, pk):
        meeting = get_object_or_404(scoped_meetings(request.user), pk=pk)
        hc = HeadCount.objects.filter(meeting=meeting).first()
        form = HeadCountForm(request.POST, instance=hc)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.meeting = meeting
            obj.save()
            messages.success(request, f"Headcount saved: {obj.total} people.")
        else:
            messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
        return redirect(meeting)


class MarkAttendanceView(StaffPermissionMixin, View):
    """Saves the ticked members as present and everyone else on the roster as absent."""

    permission_required = "attendance.add_attendancerecord"

    def post(self, request, pk):
        meeting = get_object_or_404(scoped_meetings(request.user), pk=pk)
        roster = meeting.group.members.active() if meeting.group_id else Member.objects.active()
        roster_ids = set(roster.values_list("pk", flat=True))
        present = {int(i) for i in request.POST.getlist("present") if i.isdigit()} & roster_ids
        existing = {r.member_id: r for r in meeting.records.all()}
        to_create, to_update = [], []
        for member_id in roster_ids:
            is_present = member_id in present
            rec = existing.get(member_id)
            if rec is None:
                if is_present:
                    to_create.append(AttendanceRecord(meeting=meeting, member_id=member_id, present=True,
                                                      created_by=request.user, branch_id=meeting.branch_id))
            elif rec.present != is_present:
                rec.present = is_present
                to_update.append(rec)
        AttendanceRecord.objects.bulk_create(to_create)
        AttendanceRecord.objects.bulk_update(to_update, ["present"])
        messages.success(request, f"Attendance saved: {len(present)} present.")
        return redirect(meeting)


class VisitorListView(StaffPermissionMixin, ListView):
    permission_required = "attendance.view_visitor"
    template_name = "attendance/visitor_list.html"
    paginate_by = 30

    def get_queryset(self):
        qs = Visitor.objects.select_related("meeting")
        if s := self.request.GET.get("status"):
            qs = qs.filter(follow_up_status=s)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["statuses"] = Visitor.FollowUp.choices
        return ctx


class VisitorCreateView(StaffPermissionMixin, CreateView):
    permission_required = "attendance.add_visitor"
    model = Visitor
    form_class = VisitorForm
    template_name = "form.html"
    extra_context = {"title": "Record a visitor"}

    def get_initial(self):
        return {"meeting": self.request.GET.get("meeting")}

    def get_success_url(self):
        return self.object.meeting.get_absolute_url() if self.object.meeting_id else reverse_lazy("attendance:visitor_list")


class VisitorUpdateView(StaffPermissionMixin, UpdateView):
    permission_required = "attendance.change_visitor"
    model = Visitor
    form_class = VisitorForm
    template_name = "form.html"
    success_url = reverse_lazy("attendance:visitor_list")
    extra_context = {"title": "Update visitor"}


class AttendanceReportView(StaffPermissionMixin, TemplateView):
    """Weekly totals for Sunday services and members absent for the last N weeks."""

    permission_required = "attendance.view_meeting"
    template_name = "attendance/report.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        if leader_group_scope(self.request.user) is not None:
            raise PermissionDenied
        weeks = int(self.request.GET.get("weeks", 12))
        since = date.today() - timedelta(weeks=weeks)
        services = (
            Meeting.objects.filter(meeting_type=Meeting.MeetingType.SUNDAY, date__gte=since)
            .select_related("headcount")
            .order_by("date")
        )
        by_date = {}
        for m in services:
            row = by_date.setdefault(m.date, {"date": m.date, "men": 0, "women": 0, "children": 0, "visitors": 0, "total": 0})
            hc = getattr(m, "headcount", None)
            if hc:
                for k in ("men", "women", "children", "visitors"):
                    row[k] += getattr(hc, k)
            row["total"] += m.total_attendance
        rows = list(by_date.values())
        ctx["rows"] = rows
        ctx["max_total"] = max([r["total"] for r in rows] or [1]) or 1
        ctx["average"] = round(sum(r["total"] for r in rows) / len(rows)) if rows else 0
        ctx["weeks"] = weeks

        absent_weeks = int(self.request.GET.get("absent_weeks", 3))
        cutoff = date.today() - timedelta(weeks=absent_weeks)
        recent_present = AttendanceRecord.objects.filter(present=True, meeting__date__gte=cutoff).values("member_id")
        marked_before = AttendanceRecord.objects.filter(present=True).values("member_id")
        ctx["absentees"] = (
            Member.objects.active()
            .filter(pk__in=marked_before)
            .exclude(pk__in=recent_present)
            .order_by("last_name")[:200]
        )
        ctx["absent_weeks"] = absent_weeks
        return ctx
