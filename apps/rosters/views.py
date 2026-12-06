from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from apps.core.exports import excel_response
from apps.core.mixins import StaffPermissionMixin
from apps.members.models import Member

from . import services
from .forms import PositionForm, ServicesForm, TeamForm
from .models import Duty, Position, Service, Team, Unavailability


def _weeks(request, default=6):
    try:
        return max(1, min(int(request.GET.get("weeks", default)), 26))
    except ValueError:
        return default


def _start(request):
    try:
        return date.fromisoformat(request.GET.get("from", ""))
    except ValueError:
        return date.today()


class TeamListView(StaffPermissionMixin, ListView):
    permission_required = "rosters.view_team"
    template_name = "rosters/team_list.html"

    def get_queryset(self):
        return Team.objects.filter(is_active=True).select_related("group", "leader").prefetch_related("positions")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["services"] = Service.objects.filter(date__gte=date.today())[:8]
        ctx["services_form"] = ServicesForm()
        ctx["away"] = Unavailability.objects.filter(end__gte=date.today()).select_related("member")[:20]
        return ctx


class TeamCreateView(StaffPermissionMixin, CreateView):
    permission_required = "rosters.add_team"
    model = Team
    form_class = TeamForm
    template_name = "form.html"
    extra_context = {"title": "New serving team"}


class TeamUpdateView(StaffPermissionMixin, UpdateView):
    permission_required = "rosters.change_team"
    model = Team
    form_class = TeamForm
    template_name = "form.html"
    extra_context = {"title": "Edit team"}


class TeamDetailView(StaffPermissionMixin, DetailView):
    """The roster grid: positions down the side, services across the top."""

    permission_required = "rosters.view_team"
    model = Team
    template_name = "rosters/team_detail.html"

    def roster(self):
        start, weeks = _start(self.request), _weeks(self.request)
        svcs = list(Service.objects.filter(date__gte=start, date__lt=start + timedelta(weeks=weeks)))
        duties = Duty.objects.filter(service__in=svcs, position__team=self.object).select_related("member", "position")
        cells = {}
        for d in duties:
            cells.setdefault((d.position_id, d.service_id), []).append(d)
        rows = [(p, [(s, cells.get((p.pk, s.pk), [])) for s in svcs]) for p in self.object.positions.all()]
        return start, weeks, svcs, rows

    def get(self, request, *args, **kwargs):
        self.object = self.get_object()
        if request.GET.get("export") == "xlsx":
            _, _, svcs, rows = self.roster()
            return excel_response(
                f"Roster {self.object.name}", ["Position"] + [str(s) for s in svcs],
                [[p.name] + [", ".join(d.member.full_name for d in ds if d.status != Duty.Status.DECLINED) for _, ds in cells]
                 for p, cells in rows],
            )
        return self.render_to_response(self.get_context_data(object=self.object))

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        start, weeks, svcs, rows = self.roster()
        ctx.update(
            start=start, weeks=weeks, services=svcs, rows=rows, position_form=PositionForm(),
            volunteers=self.object.volunteers(), prev=start - timedelta(weeks=weeks), next=start + timedelta(weeks=weeks),
            away=Unavailability.objects.filter(end__gte=start, start__lt=start + timedelta(weeks=weeks),
                                               member__in=self.object.volunteers()).select_related("member"),
        )
        return ctx


class PositionAddView(StaffPermissionMixin, View):
    permission_required = "rosters.change_team"

    def post(self, request, pk):
        team = get_object_or_404(Team, pk=pk)
        if request.POST.get("delete"):
            Position.objects.filter(team=team, pk=request.POST["delete"]).delete()
            return redirect(team)
        form = PositionForm(request.POST)
        if form.is_valid():
            pos = form.save(commit=False)
            pos.team = team
            pos.save()
        else:
            messages.error(request, "Give the position a name and how many people it needs.")
        return redirect(team)


class ServicesAddView(StaffPermissionMixin, View):
    permission_required = "rosters.add_service"

    def post(self, request):
        form = ServicesForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Check the service details.")
        else:
            d = form.cleaned_data
            made = 0
            for week in range(d["weeks"]):
                _, created = Service.objects.get_or_create(
                    date=d["first_date"] + timedelta(weeks=week), name=d["name"], defaults={"time": d["time"]})
                made += created
            messages.success(request, f"{made} service{'s' if made != 1 else ''} added.")
        return redirect(request.POST.get("next") or "rosters:team_list")


class AutoFillView(StaffPermissionMixin, View):
    permission_required = "rosters.add_duty"

    def post(self, request, pk):
        team = get_object_or_404(Team, pk=pk)
        start = date.fromisoformat(request.POST["from"])
        weeks = int(request.POST.get("weeks", 6))
        svcs = list(Service.objects.filter(date__gte=start, date__lt=start + timedelta(weeks=weeks)))
        filled, unfilled = services.auto_fill(team, svcs)
        msg = f"{filled} place{'s' if filled != 1 else ''} filled."
        if unfilled:
            messages.warning(request, f"{msg} {unfilled} could not be filled: not enough people free.")
        else:
            messages.success(request, msg)
        return redirect(f"{team.get_absolute_url()}?from={start}&weeks={weeks}")


class DutyAddView(StaffPermissionMixin, View):
    permission_required = "rosters.add_duty"

    def post(self, request):
        position = get_object_or_404(Position, pk=request.POST.get("position"))
        duty = Duty(service=get_object_or_404(Service, pk=request.POST.get("service")), position=position,
                    member=get_object_or_404(Member, pk=request.POST.get("member")))
        try:
            duty.full_clean()
            duty.save()
        except ValidationError as e:
            messages.error(request, " ".join(e.messages))
        return redirect(request.POST.get("next") or position.team.get_absolute_url())


class DutyRemoveView(StaffPermissionMixin, View):
    permission_required = "rosters.delete_duty"

    def post(self, request, pk):
        duty = get_object_or_404(Duty, pk=pk)
        team = duty.position.team
        duty.delete()
        return redirect(request.POST.get("next") or team.get_absolute_url())
