import calendar
import uuid
from datetime import date, datetime, timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView

from apps.core.mixins import StaffPermissionMixin

from .forms import EventForm, RegistrationForm
from .models import Event, EventRegistration, Facility


def _month(value):
    try:
        return datetime.strptime(value, "%Y-%m").date()
    except (TypeError, ValueError):
        return date.today().replace(day=1)


class CalendarView(StaffPermissionMixin, TemplateView):
    permission_required = "events.view_event"
    template_name = "events/calendar.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        first = _month(self.request.GET.get("month"))
        weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(first.year, first.month)
        tz = timezone.get_current_timezone()
        start = timezone.make_aware(datetime.combine(weeks[0][0], datetime.min.time()), tz)
        end = timezone.make_aware(datetime.combine(weeks[-1][-1] + timedelta(days=1), datetime.min.time()), tz)
        events = Event.objects.filter(start__lt=end, end__gt=start).select_related("facility")
        if self.request.GET.get("facility"):
            events = events.filter(facility_id=self.request.GET["facility"])
        by_day = {}
        for ev in events:
            d, last = timezone.localtime(ev.start).date(), timezone.localtime(ev.end).date()
            while d <= last:
                by_day.setdefault(d, []).append(ev)
                d += timedelta(days=1)
        ctx.update(
            month=first,
            prev=(first - timedelta(days=1)).replace(day=1),
            next=(first + timedelta(days=32)).replace(day=1),
            weeks=[[(d, by_day.get(d, [])) for d in week] for week in weeks],
            today=date.today(),
            upcoming=Event.objects.upcoming().select_related("facility")[:8],
            facilities=Facility.objects.filter(is_active=True),
        )
        return ctx


class EventCreateView(StaffPermissionMixin, CreateView):
    permission_required = "events.add_event"
    form_class = EventForm
    template_name = "form.html"
    extra_context = {"title": "New event"}

    def get_initial(self):
        initial = {}
        if d := self.request.GET.get("date"):
            initial["start"] = f"{d}T09:00"
            initial["end"] = f"{d}T11:00"
        return initial

    @transaction.atomic
    def form_valid(self, form):
        repeat = form.cleaned_data.get("repeat_weeks") or 0
        event = form.save(commit=False)
        if repeat:
            event.series = uuid.uuid4().hex
        event.save()
        skipped = []
        for week in range(1, repeat + 1):
            copy = Event.objects.get(pk=event.pk)
            copy.pk = None
            copy.start += timedelta(weeks=week)
            copy.end += timedelta(weeks=week)
            try:
                copy.full_clean()
            except ValidationError:
                skipped.append(timezone.localtime(copy.start).strftime("%d %b"))
                continue
            copy.save()
        if skipped:
            messages.warning(self.request, f"Not added because the facility is already booked: {', '.join(skipped)}.")
        messages.success(self.request, "Event added." if not repeat else f"Event added for {repeat + 1 - len(skipped)} weeks.")
        return redirect(event)


class EventUpdateView(StaffPermissionMixin, UpdateView):
    permission_required = "events.change_event"
    model = Event
    form_class = EventForm
    template_name = "form.html"
    extra_context = {"title": "Edit event"}


class EventDetailView(StaffPermissionMixin, DetailView):
    permission_required = "events.view_event"
    model = Event
    template_name = "events/event_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["registrations"] = self.object.registrations.select_related("member")
        ctx["reg_form"] = RegistrationForm(event=self.object)
        if self.object.series:
            ctx["series_count"] = Event.objects.filter(series=self.object.series).count()
        return ctx


class EventCancelView(StaffPermissionMixin, View):
    permission_required = "events.change_event"

    def post(self, request, pk):
        event = get_object_or_404(Event, pk=pk)
        if event.status == Event.Status.CANCELLED:
            event.status = Event.Status.SCHEDULED
            try:
                event.full_clean()
            except ValidationError as e:
                messages.error(request, " ".join(e.messages))
                return redirect(event)
            messages.success(request, "Event restored.")
        else:
            event.status = Event.Status.CANCELLED
            messages.success(request, "Event cancelled. Its facility booking is released.")
        event.save()
        return redirect(event)


class RegistrationAddView(StaffPermissionMixin, View):
    permission_required = "events.add_eventregistration"

    def post(self, request, pk):
        event = get_object_or_404(Event, pk=pk)
        form = RegistrationForm(request.POST, event=event)
        if form.is_valid():
            reg = form.save(commit=False)
            reg.event = event
            reg.save()
            messages.success(request, f"{reg.member or reg.name} registered.")
        else:
            messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
        return redirect(event)


class RegistrationRemoveView(StaffPermissionMixin, View):
    permission_required = "events.delete_eventregistration"

    def post(self, request, pk):
        reg = get_object_or_404(EventRegistration, pk=pk)
        reg.delete()
        messages.success(request, "Registration removed.")
        return redirect(reg.event)


class FacilityListView(StaffPermissionMixin, ListView):
    permission_required = "events.view_facility"
    model = Facility
    template_name = "events/facility_list.html"


class FacilityCreateView(StaffPermissionMixin, CreateView):
    permission_required = "events.add_facility"
    model = Facility
    fields = ["name", "capacity", "notes", "is_active"]
    template_name = "form.html"
    success_url = reverse_lazy("events:facility_list")
    extra_context = {"title": "Add facility"}


class FacilityUpdateView(FacilityCreateView, UpdateView):
    permission_required = "events.change_facility"
    extra_context = {"title": "Edit facility"}
