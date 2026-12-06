"""The member portal: each member sees only their own records."""
from datetime import date

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import TemplateView, UpdateView

from apps.events.models import Event, EventRegistration
from apps.finance.models import IncomeEntry
from apps.pastoral.forms import PortalPrayerForm
from apps.projects.models import Pledge

from .forms import MyDetailsForm


class MemberRequiredMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not request.user.member_id:
            raise PermissionDenied("Your login is not linked to a member record. Ask the church office to link it.")
        return super().dispatch(request, *args, **kwargs)

    @property
    def member(self):
        return self.request.user.member


class HomeView(MemberRequiredMixin, TemplateView):
    template_name = "portal/home.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        m = self.member
        year_start = date.today().replace(month=1, day=1)
        ctx.update(
            member=m,
            given_this_year=m.giving.valid().filter(date__gte=year_start).aggregate(s=Sum("amount"))["s"] or 0,
            recent_giving=m.giving.valid().select_related("income_type")[:5],
            welfare=getattr(m, "welfare", None),
            pledges=Pledge.objects.filter(member=m).exclude(status=Pledge.Status.CANCELLED).select_related("project", "occasion")[:5],
            events=Event.objects.upcoming().filter(is_public=True).select_related("facility")[:5],
            my_events=set(m.event_registrations.values_list("event_id", flat=True)),
            prayers=m.prayer_requests.all()[:3],
        )
        return ctx


class GivingView(MemberRequiredMixin, TemplateView):
    """The member's own giving statement for a year, printable."""

    template_name = "portal/giving.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        try:
            year = int(self.request.GET.get("year", date.today().year))
        except ValueError:
            year = date.today().year
        entries = self.member.giving.valid().filter(date__year=year).select_related("income_type", "occasion")
        years = sorted({d.year for d in self.member.giving.valid().dates("date", "year")} | {date.today().year}, reverse=True)
        ctx.update(
            member=self.member, year=year, years=years, entries=entries,
            total=entries.aggregate(s=Sum("amount"))["s"] or 0,
            by_type=entries.values("income_type__name").annotate(total=Sum("amount")).order_by("-total"),
            today=date.today(),
        )
        return ctx


class ProfileView(MemberRequiredMixin, UpdateView):
    template_name = "portal/profile.html"
    form_class = MyDetailsForm

    def get_object(self, queryset=None):
        return self.member

    def form_valid(self, form):
        member = form.save()
        user = self.request.user
        if user.email != member.email or user.phone != member.phone:
            user.email, user.phone = member.email, member.phone
            user.save(update_fields=["email", "phone"])
        messages.success(self.request, "Your details have been updated.")
        return redirect("portal:profile")


class EventsView(MemberRequiredMixin, TemplateView):
    template_name = "portal/events.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["events"] = Event.objects.upcoming().filter(is_public=True).select_related("facility")[:30]
        ctx["mine"] = set(self.member.event_registrations.values_list("event_id", flat=True))
        return ctx

    def post(self, request):
        event = get_object_or_404(Event.objects.upcoming().filter(is_public=True, registration_required=True),
                                  pk=request.POST.get("event"))
        if request.POST.get("action") == "cancel":
            EventRegistration.objects.filter(event=event, member=self.member).delete()
            messages.success(request, f"You are no longer registered for {event}.")
        elif event.is_full:
            messages.error(request, f"Sorry, {event} is full.")
        else:
            try:
                EventRegistration.objects.create(event=event, member=self.member, phone=self.member.phone,
                                                 guests=min(max(int(request.POST.get("guests") or 0), 0), 10))
                messages.success(request, f"You are registered for {event}.")
            except IntegrityError:
                messages.info(request, f"You were already registered for {event}.")
        return redirect("portal:events")


class PrayerView(MemberRequiredMixin, TemplateView):
    template_name = "portal/prayer.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.setdefault("form", PortalPrayerForm())
        ctx["requests"] = self.member.prayer_requests.all()
        return ctx

    def post(self, request):
        form = PortalPrayerForm(request.POST)
        if form.is_valid():
            pr = form.save(commit=False)
            pr.member = self.member
            pr.from_portal = True
            pr.save()
            messages.success(request, "Thank you. Your prayer request has been sent to the church.")
            return redirect("portal:prayer")
        return self.render_to_response(self.get_context_data(form=form))


class DutiesView(MemberRequiredMixin, TemplateView):
    """The member's serving rota: confirm or decline duties and say when they are away."""

    template_name = "portal/duties.html"

    def get_context_data(self, **kwargs):
        from apps.rosters.forms import UnavailabilityForm

        ctx = super().get_context_data(**kwargs)
        today = date.today()
        ctx["duties"] = self.member.duties.filter(service__date__gte=today).select_related("service", "position__team")
        ctx["away"] = self.member.unavailable.filter(end__gte=today)
        ctx.setdefault("form", UnavailabilityForm())
        return ctx

    def post(self, request):
        from apps.rosters.forms import UnavailabilityForm
        from apps.rosters.models import Duty

        action = request.POST.get("action")
        if action in ("confirm", "decline"):
            duty = get_object_or_404(Duty, pk=request.POST.get("duty"), member=self.member, service__date__gte=date.today())
            duty.status = Duty.Status.CONFIRMED if action == "confirm" else Duty.Status.DECLINED
            duty.note = request.POST.get("note", "")[:255]
            duty.save()
            messages.success(request, "Thank you, the team leader can see your answer.")
        elif action == "remove_away":
            self.member.unavailable.filter(pk=request.POST.get("away")).delete()
        else:
            form = UnavailabilityForm(request.POST)
            if not form.is_valid():
                return self.render_to_response(self.get_context_data(form=form))
            away = form.save(commit=False)
            away.member = self.member
            away.save()
            messages.success(request, "Noted. You won't be rostered on those dates.")
        return redirect("portal:duties")
