from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.generic import ListView, UpdateView

from apps.attendance.models import Meeting
from apps.core.mixins import StaffPermissionMixin
from apps.members.forms import DateInput
from apps.members.models import Member

from . import services
from .models import CheckIn, ChildProfile, Session


class SessionForm(forms.ModelForm):
    class Meta:
        model = Session
        fields = ["name", "date", "meeting"]
        widgets = {"date": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["meeting"].queryset = Meeting.objects.order_by("-date")[:30]
        self.fields["meeting"].required = False


class SessionListView(StaffPermissionMixin, ListView):
    permission_required = "checkin.view_checkin"
    template_name = "checkin/session_list.html"
    paginate_by = 20
    model = Session

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["form"] = SessionForm()
        return ctx

    def post(self, request):
        if not request.user.has_perm("checkin.add_session"):
            messages.error(request, "You are not allowed to start a session.")
            return redirect("checkin:session_list")
        form = SessionForm(request.POST)
        if form.is_valid():
            return redirect(form.save())
        messages.error(request, "Check the session details.")
        return redirect("checkin:session_list")


def _children(query):
    """Children matching a name, plus their brothers and sisters in the same household."""
    kids = Member.objects.active().age_group("children")
    found = kids.filter(Q(first_name__icontains=query) | Q(last_name__icontains=query) | Q(member_no__iexact=query)
                        | Q(household__name__icontains=query))[:20]
    households = {m.household_id for m in found if m.household_id}
    families, seen = [], set()
    for m in found:
        if m.pk in seen:
            continue
        group = list(kids.filter(household_id=m.household_id)) if m.household_id else [m]
        seen.update(c.pk for c in group)
        families.append((m.household, group))
    return families, households


class SessionDeskView(StaffPermissionMixin, View):
    """The check-in desk: find a family, check children in, print tags, check out with the code."""

    permission_required = "checkin.view_checkin"
    template_name = "checkin/desk.html"

    def get(self, request, pk):
        session = get_object_or_404(Session, pk=pk)
        q = request.GET.get("q", "").strip()
        families = _children(q)[0] if q else []
        checkins = session.checkins.select_related("child", "child__child_profile", "child__household")
        code = request.GET.get("code", "").strip().upper()
        return render(request, self.template_name, {
            "session": session, "q": q, "families": families,
            "inside": [c for c in checkins if c.is_in], "out": [c for c in checkins if not c.is_in],
            "code": code, "to_collect": [c for c in checkins if c.is_in and c.code == code] if code else None,
            "in_ids": {c.child_id for c in checkins if c.is_in},
        })

    def post(self, request, pk):
        session = get_object_or_404(Session, pk=pk)
        action = request.POST.get("action")
        try:
            if action == "checkin":
                if not request.user.has_perm("checkin.add_checkin"):
                    raise ValidationError("You are not allowed to check children in.")
                children = list(Member.objects.filter(pk__in=request.POST.getlist("child")))
                code = services.check_in(session, children, dropped_off_by=request.POST.get("dropped_off_by", ""),
                                         guardian_phone=request.POST.get("guardian_phone", ""))
                messages.success(request, f"Checked in with code {code}. Print the tags.")
                return redirect("checkin:labels", session.pk, code)
            if action == "checkout":
                if not request.user.has_perm("checkin.change_checkin"):
                    raise ValidationError("You are not allowed to check children out.")
                n = services.check_out(session, request.POST.get("code"), request.POST.getlist("checkin"),
                                       collected_by=request.POST.get("collected_by", ""), user=request.user)
                messages.success(request, f"{n} child{'ren' if n != 1 else ''} collected.")
            if action in ("close", "reopen") and request.user.has_perm("checkin.change_session"):
                session.is_open = action == "reopen"
                session.save(update_fields=["is_open", "updated_at"])
        except ValidationError as e:
            messages.error(request, " ".join(e.messages))
            if action == "checkout":
                return redirect(f"{session.get_absolute_url()}?code={request.POST.get('code', '')}")
        return redirect(session)


class LabelsView(StaffPermissionMixin, View):
    """Printable tags: one for each child, one for the parent, with the same code."""

    permission_required = "checkin.view_checkin"

    def get(self, request, pk, code):
        session = get_object_or_404(Session, pk=pk)
        checkins = session.checkins.filter(code=code, checked_out_at=None).select_related("child", "child__child_profile")
        return render(request, "checkin/labels.html", {"session": session, "code": code, "checkins": checkins})


class ChildProfileView(StaffPermissionMixin, UpdateView):
    permission_required = "checkin.change_childprofile"
    model = ChildProfile
    fields = ["allergies", "medical_notes", "authorised_pickups", "photo_consent"]
    template_name = "form.html"

    def get_object(self, queryset=None):
        member = get_object_or_404(Member, pk=self.kwargs["member_pk"])
        return ChildProfile.objects.get_or_create(member=member)[0]

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["title"] = f"Check-in details for {self.object.member}"
        return ctx

    def get_success_url(self):
        return self.object.member.get_absolute_url()
