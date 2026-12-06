from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from apps.core.mixins import StaffPermissionMixin
from apps.finance.models import Occasion

from . import services
from .forms import ContributionForm, PledgeForm, ProjectForm
from .models import Pledge, Project


def _save_contribution(request, form, project=None, pledge=None):
    d = form.cleaned_data
    try:
        entry = services.record_contribution(
            amount=d["amount"], date=d["date"], account=d["account"], payment_method=d["payment_method"],
            project=project, pledge=pledge or d.get("pledge"), member=d.get("member"),
            payer_name=d.get("payer_name") or "", reference=d.get("reference") or "",
        )
        messages.success(request, f"Saved receipt {entry.receipt_no} for {entry.amount:,.2f}.")
    except ValidationError as exc:
        messages.error(request, exc.messages[0])


class ProjectListView(StaffPermissionMixin, ListView):
    permission_required = "projects.view_project"
    template_name = "projects/project_list.html"

    def get_queryset(self):
        return Project.objects.select_related("fund")


class ProjectCreateView(StaffPermissionMixin, CreateView):
    permission_required = "projects.add_project"
    model = Project
    form_class = ProjectForm
    template_name = "form.html"
    extra_context = {"title": "New project"}


class ProjectUpdateView(StaffPermissionMixin, UpdateView):
    permission_required = "projects.change_project"
    model = Project
    form_class = ProjectForm
    template_name = "form.html"
    extra_context = {"title": "Edit project"}


class ProjectDetailView(StaffPermissionMixin, DetailView):
    permission_required = "projects.view_project"
    model = Project
    template_name = "projects/project_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        p = self.object
        pledges = p.pledges.select_related("member").exclude(status=Pledge.Status.CANCELLED)
        ctx["pledges"] = pledges
        ctx["pledge_balance"] = sum((pl.balance for pl in pledges), 0)
        ctx["form"] = ContributionForm(project=p)
        if self.request.user.has_perm("finance.view_giving"):
            ctx["contributions"] = p.contributions.filter(is_reversed=False).select_related("member")[:50]
            ctx["top_givers"] = (
                p.contributions.filter(is_reversed=False, member__isnull=False)
                .values("member__first_name", "member__last_name").annotate(total=Sum("amount")).order_by("-total")[:10]
            )
        ctx["spending"] = p.fund.expenses.filter(status="paid").select_related("category")[:20]
        return ctx


class ContributeView(StaffPermissionMixin, View):
    permission_required = "finance.add_incomeentry"

    def post(self, request, pk):
        project = get_object_or_404(Project, pk=pk)
        form = ContributionForm(request.POST, project=project)
        if form.is_valid():
            _save_contribution(request, form, project=project)
        else:
            messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
        return redirect(project)


class PledgeListView(StaffPermissionMixin, ListView):
    permission_required = "projects.view_pledge"
    template_name = "projects/pledge_list.html"
    paginate_by = 40

    def get_queryset(self):
        qs = Pledge.objects.select_related("member", "project", "occasion")
        g = self.request.GET
        if q := g.get("q", "").strip():
            qs = qs.filter(Q(member__first_name__icontains=q) | Q(member__last_name__icontains=q) | Q(pledger_name__icontains=q))
        if p := g.get("project"):
            qs = qs.filter(project_id=p)
        if o := g.get("occasion"):
            qs = qs.filter(occasion_id=o)
        status = g.get("status", "open")
        if status == "overdue":
            qs = qs.filter(status=Pledge.Status.OPEN, due_date__lt=date.today())
        elif status:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(projects=Project.objects.all(), occasions=Occasion.objects.all(), statuses=Pledge.Status.choices,
                   status=self.request.GET.get("status", "open"))
        return ctx


class PledgeCreateView(StaffPermissionMixin, CreateView):
    permission_required = "projects.add_pledge"
    model = Pledge
    form_class = PledgeForm
    template_name = "form.html"
    extra_context = {"title": "Record a pledge"}

    def get_initial(self):
        return {k: self.request.GET.get(k) for k in ("project", "occasion", "member") if self.request.GET.get(k)}


class PledgeUpdateView(StaffPermissionMixin, UpdateView):
    permission_required = "projects.change_pledge"
    model = Pledge
    form_class = PledgeForm
    template_name = "form.html"
    extra_context = {"title": "Edit pledge"}


class PledgeDetailView(StaffPermissionMixin, DetailView):
    permission_required = "projects.view_pledge"
    model = Pledge
    template_name = "projects/pledge_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["form"] = ContributionForm(project=self.object.project, initial={"amount": self.object.balance})
        ctx["payments"] = self.object.payments.select_related("income_type")
        return ctx


class PledgePayView(StaffPermissionMixin, View):
    permission_required = "finance.add_incomeentry"

    def post(self, request, pk):
        pledge = get_object_or_404(Pledge, pk=pk)
        form = ContributionForm(request.POST, project=pledge.project)
        if form.is_valid():
            _save_contribution(request, form, pledge=pledge)
        else:
            messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
        return redirect(pledge)


class PledgeCancelView(StaffPermissionMixin, View):
    permission_required = "projects.change_pledge"

    def post(self, request, pk):
        pledge = get_object_or_404(Pledge, pk=pk)
        pledge.status = Pledge.Status.CANCELLED
        pledge.save()
        messages.success(request, "Pledge cancelled.")
        return redirect(pledge)
