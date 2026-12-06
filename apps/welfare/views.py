from datetime import date

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import CreateView, DetailView, ListView

from apps.core.mixins import StaffPermissionMixin
from apps.core.models import ChurchSettings
from apps.finance.models import Expense, IncomeEntry
from apps.members.models import Member

from . import services
from .forms import ClaimForm, DecideForm, EnrolForm, PayClaimForm, PayDuesForm
from .models import WelfareClaim, WelfareMember, month_start


def _msg(exc):
    return exc.messages[0] if hasattr(exc, "messages") else str(exc)


class WelfareListView(StaffPermissionMixin, ListView):
    """Everyone in the welfare scheme, with arrears and standing."""

    permission_required = "welfare.view_welfaremember"
    template_name = "welfare/member_list.html"

    def get_queryset(self):
        qs = WelfareMember.objects.select_related("member").prefetch_related("contributions")
        if q := self.request.GET.get("q", "").strip():
            qs = qs.filter(Q(member__first_name__icontains=q) | Q(member__last_name__icontains=q) | Q(member__member_no__icontains=q))
        rows = list(qs)
        standing = self.request.GET.get("standing")
        if standing == "good":
            rows = [r for r in rows if r.in_good_standing]
        elif standing == "behind":
            rows = [r for r in rows if not r.in_good_standing]
        return rows

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        year_start = date.today().replace(month=1, day=1)
        fund = services.welfare_fund()
        ctx.update(
            settings=ChurchSettings.load(),
            fund_balance=fund.balance(),
            collected_year=IncomeEntry.objects.valid().filter(fund=fund, date__gte=year_start).aggregate(s=Sum("amount"))["s"] or 0,
            paid_out_year=Expense.objects.filter(fund=fund, status=Expense.Status.PAID, paid_on__gte=year_start).aggregate(s=Sum("amount"))["s"] or 0,
            enrolled=WelfareMember.objects.filter(is_active=True).count(),
            not_enrolled=Member.objects.filter(status=Member.Status.MEMBER, welfare__isnull=True).count(),
            pending_claims=WelfareClaim.objects.filter(status=WelfareClaim.Status.PENDING).count(),
        )
        return ctx


class EnrolView(StaffPermissionMixin, CreateView):
    permission_required = "welfare.add_welfaremember"
    model = WelfareMember
    form_class = EnrolForm
    template_name = "form.html"
    extra_context = {"title": "Enrol a member in welfare"}

    def form_valid(self, form):
        messages.success(self.request, f"{form.instance.member} enrolled in welfare.")
        return super().form_valid(form)


class EnrolAllView(StaffPermissionMixin, View):
    """Enrols every full member who is not yet in the scheme, from this month."""

    permission_required = "welfare.add_welfaremember"

    def post(self, request):
        members = Member.objects.filter(status=Member.Status.MEMBER, welfare__isnull=True)
        count = 0
        for m in members:
            WelfareMember.objects.create(member=m, start_month=month_start(date.today()))
            count += 1
        messages.success(request, f"Enrolled {count} member{'s' if count != 1 else ''} from {date.today():%B %Y}.")
        return redirect("welfare:member_list")


class WelfareMemberDetailView(StaffPermissionMixin, DetailView):
    permission_required = "welfare.view_welfaremember"
    model = WelfareMember
    template_name = "welfare/member_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        wm = self.object
        ctx["pay_form"] = PayDuesForm()
        ctx["contributions"] = wm.contributions.filter(is_reversed=False).select_related("income_entry")[:36]
        ctx["claims"] = wm.claims.all()
        ctx["settings"] = ChurchSettings.load()
        return ctx


class PayDuesView(StaffPermissionMixin, View):
    permission_required = "welfare.add_welfarecontribution"

    def post(self, request, pk):
        wm = get_object_or_404(WelfareMember, pk=pk)
        form = PayDuesForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            try:
                entry = services.pay_dues(wm, d["months"], paid_on=d["paid_on"], account=d["account"],
                                          payment_method=d["payment_method"], reference=d["reference"])
                messages.success(request, f"Saved receipt {entry.receipt_no}: {entry.description}.")
            except ValidationError as exc:
                messages.error(request, _msg(exc))
        else:
            messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
        return redirect(wm)


class ToggleActiveView(StaffPermissionMixin, View):
    permission_required = "welfare.change_welfaremember"

    def post(self, request, pk):
        wm = get_object_or_404(WelfareMember, pk=pk)
        wm.is_active = not wm.is_active
        wm.save()
        messages.success(request, "Welfare membership " + ("re-activated." if wm.is_active else "stopped."))
        return redirect(wm)


class ClaimListView(StaffPermissionMixin, ListView):
    permission_required = "welfare.view_welfareclaim"
    template_name = "welfare/claim_list.html"
    paginate_by = 30

    def get_queryset(self):
        qs = WelfareClaim.objects.select_related("welfare_member__member")
        if s := self.request.GET.get("status"):
            qs = qs.filter(status=s)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["statuses"] = WelfareClaim.Status.choices
        return ctx


class ClaimCreateView(StaffPermissionMixin, CreateView):
    permission_required = "welfare.add_welfareclaim"
    model = WelfareClaim
    form_class = ClaimForm
    template_name = "form.html"
    extra_context = {"title": "Record a welfare claim"}

    def get_initial(self):
        return {"welfare_member": self.request.GET.get("member")}

    def form_valid(self, form):
        messages.success(self.request, "Claim recorded and sent for approval.")
        return super().form_valid(form)


class ClaimDetailView(StaffPermissionMixin, DetailView):
    permission_required = "welfare.view_welfareclaim"
    model = WelfareClaim
    template_name = "welfare/claim_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        c, u = self.object, self.request.user
        ctx["decide_form"] = DecideForm(initial={"amount": c.amount_requested})
        ctx["pay_form"] = PayClaimForm()
        ctx["can_decide"] = (
            c.status == WelfareClaim.Status.PENDING and u.has_perm("welfare.approve_welfareclaim") and c.created_by_id != u.pk
        )
        ctx["can_pay"] = c.status == WelfareClaim.Status.APPROVED and u.has_perm("finance.pay_expense")
        return ctx


class ClaimActionView(StaffPermissionMixin, View):
    permission_required = "welfare.view_welfareclaim"

    def post(self, request, pk, action):
        claim = get_object_or_404(WelfareClaim, pk=pk)
        try:
            if action in ("approve", "reject"):
                form = DecideForm(request.POST)
                form.is_valid()
                d = form.cleaned_data
                services.decide_claim(claim, request.user, action == "approve", d.get("amount"), d.get("note") or "")
                messages.success(request, "Claim approved." if action == "approve" else "Claim rejected.")
            elif action == "pay":
                form = PayClaimForm(request.POST)
                if not form.is_valid():
                    raise ValidationError("Choose the account it was paid from and the date.")
                d = form.cleaned_data
                services.pay_claim(claim, request.user, d["account"], d["paid_on"], d["reference"])
                messages.success(request, "Claim paid from the Welfare Fund.")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, _msg(exc))
        return redirect(claim)
