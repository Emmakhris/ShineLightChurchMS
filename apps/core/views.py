from datetime import date, timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q, Sum
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.generic import ListView, UpdateView

from apps.attendance.models import Meeting, Visitor
from apps.finance.models import Expense, IncomeEntry
from apps.members.models import Member

from .mixins import StaffPermissionMixin
from .models import AuditLog, ChurchSettings


@login_required
def dashboard(request):
    user = request.user
    if user.is_portal_only:
        return redirect("portal:home")
    today = date.today()
    month_start = today.replace(day=1)
    week_start = today - timedelta(days=today.weekday())
    ctx = {"today": today}

    if user.has_perm("members.view_member"):
        members = Member.objects.active()
        ctx["member_total"] = members.count()
        ctx["new_this_month"] = Member.objects.filter(created_at__date__gte=month_start).count()
        children = members.age_group("children")
        ctx["by_group"] = {
            "Men": members.filter(gender="M").exclude(pk__in=children).count(),
            "Women": members.filter(gender="F").exclude(pk__in=children).count(),
            "Youth": members.age_group("youth").count(),
            "Children": children.count(),
        }
        upcoming = []
        for offset in range(7):
            d = today + timedelta(days=offset)
            for m in members.filter(date_of_birth__month=d.month, date_of_birth__day=d.day):
                upcoming.append((d, m))
        ctx["birthdays"] = upcoming[:10]

    if user.has_perm("attendance.view_meeting"):
        last_service = (
            Meeting.objects.filter(meeting_type=Meeting.MeetingType.SUNDAY, date__lte=today)
            .select_related("headcount").order_by("-date").first()
        )
        ctx["last_service"] = last_service
        if last_service:
            same_day = Meeting.objects.filter(meeting_type=Meeting.MeetingType.SUNDAY, date=last_service.date)
            ctx["last_service_total"] = sum(m.total_attendance for m in same_day.select_related("headcount"))
    if user.has_perm("attendance.view_visitor"):
        ctx["new_visitors"] = Visitor.objects.filter(follow_up_status=Visitor.FollowUp.NEW).count()
        ctx["my_followups"] = Visitor.objects.filter(assigned_to=user, next_contact_date__lte=today).exclude(
            follow_up_status__in=[Visitor.FollowUp.JOINED, Visitor.FollowUp.NOT_INTERESTED]
        ).count()
    if user.has_perm("welfare.view_welfareclaim"):
        from apps.welfare.models import WelfareClaim

        ctx["pending_claims"] = WelfareClaim.objects.filter(status=WelfareClaim.Status.PENDING).count()
    if user.has_perm("projects.view_project"):
        from apps.projects.models import Project

        ctx["projects"] = Project.objects.filter(status=Project.Status.ACTIVE)[:3]

    if user.has_perm("finance.view_incomeentry"):
        valid = IncomeEntry.objects.valid()
        ctx["income_week"] = valid.filter(date__gte=week_start).aggregate(s=Sum("amount"))["s"] or Decimal("0")
        ctx["income_month"] = valid.filter(date__gte=month_start).aggregate(s=Sum("amount"))["s"] or Decimal("0")
        ctx["expense_month"] = (
            Expense.objects.filter(status=Expense.Status.PAID, paid_on__gte=month_start).aggregate(s=Sum("amount"))["s"]
            or Decimal("0")
        )
        ctx["income_by_type"] = (
            valid.filter(date__gte=month_start).values("income_type__name").annotate(total=Sum("amount")).order_by("-total")[:6]
        )
    if user.has_perm("finance.view_expense"):
        ctx["pending_expenses"] = Expense.objects.filter(
            status__in=[Expense.Status.PENDING, Expense.Status.PARTLY_APPROVED]
        ).count()
    if user.has_perm("giving.confirm_onlinepayment"):
        from apps.giving.models import OnlinePayment

        ctx["payments_to_check"] = OnlinePayment.objects.filter(status=OnlinePayment.Status.REVIEW).count()
    if user.has_perm("pastoral.view_carerecord"):
        from apps.pastoral.models import CareRecord, PrayerRequest

        ctx["care_due"] = CareRecord.objects.visible_to(user).filter(
            status=CareRecord.Status.OPEN, follow_up_date__lte=today, assigned_to=user
        ).count()
        if user.has_perm("pastoral.view_prayerrequest"):
            ctx["new_prayers"] = PrayerRequest.objects.visible_to(user).filter(status=PrayerRequest.Status.NEW).count()
    if user.has_perm("events.view_event"):
        from apps.events.models import Event

        ctx["events"] = Event.objects.upcoming().select_related("facility")[:5]
    return render(request, "core/dashboard.html", ctx)


class AuditLogView(StaffPermissionMixin, ListView):
    permission_required = "core.view_audit_trail"
    template_name = "core/audit_log.html"
    paginate_by = 50

    def get_queryset(self):
        qs = AuditLog.objects.select_related("user")
        if m := self.request.GET.get("model"):
            qs = qs.filter(model__icontains=m)
        if q := self.request.GET.get("q"):
            qs = qs.filter(Q(object_repr__icontains=q) | Q(user__username__icontains=q))
        return qs


class SettingsView(StaffPermissionMixin, UpdateView):
    permission_required = "core.change_churchsettings"
    model = ChurchSettings
    template_name = "form.html"
    fields = [
        "church_name", "short_name", "logo", "phone", "email", "address", "currency_code", "currency_symbol",
        "financial_year_start_month", "children_max_age", "youth_max_age", "expense_approval_limit",
        "welfare_monthly_due", "welfare_max_arrears_months", "sms_sender_id", "send_giving_receipts",
        "receipt_message", "birthday_greetings", "birthday_message", "roster_reminders", "roster_message", "privacy_notice",
    ]
    success_url = reverse_lazy("core:dashboard")
    extra_context = {"title": "Church settings", "multipart": True}

    def get_object(self, queryset=None):
        return ChurchSettings.load()

    def form_valid(self, form):
        messages.success(self.request, "Settings saved.")
        return super().form_valid(form)
