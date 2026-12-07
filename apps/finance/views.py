from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView

from apps.core.exports import excel_response
from apps.core.mixins import StaffPermissionMixin
from apps.members.models import Member

from . import services
from .forms import (
    CollectionHeaderForm, CollectionLineFormSet, ExpenseForm, IncomeEntryForm, PayForm, PeriodForm, ProgrammeForm,
    RejectForm, ReverseForm,
)
from .models import Expense, ExpenseCategory, Fund, IncomeEntry, IncomeType, Occasion, PaymentAccount, Programme


def month_start(d=None):
    d = d or date.today()
    return d.replace(day=1)


def period_from(request):
    form = PeriodForm(request.GET or None)
    if request.GET and form.is_valid():
        return form.cleaned_data["start"], form.cleaned_data["end"], form
    start, end = month_start(), date.today()
    return start, end, PeriodForm(initial={"start": start, "end": end})


# ---------- Income ----------
def filtered_income(request):
    qs = IncomeEntry.objects.select_related("income_type", "fund", "member", "occasion", "account")
    g = request.GET
    if q := g.get("q", "").strip():
        qs = qs.filter(
            Q(receipt_no__icontains=q) | Q(member__first_name__icontains=q) | Q(member__last_name__icontains=q)
            | Q(payer_name__icontains=q) | Q(reference__icontains=q)
        )
    if t := g.get("type"):
        qs = qs.filter(income_type_id=t)
    if f := g.get("fund"):
        qs = qs.filter(fund_id=f)
    if o := g.get("occasion"):
        qs = qs.filter(occasion_id=o)
    if s := g.get("start"):
        qs = qs.filter(date__gte=s)
    if e := g.get("end"):
        qs = qs.filter(date__lte=e)
    if g.get("show") != "reversed":
        qs = qs.valid()
    return qs


class IncomeListView(StaffPermissionMixin, ListView):
    permission_required = "finance.view_incomeentry"
    template_name = "finance/income_list.html"
    paginate_by = 30

    def get_queryset(self):
        return filtered_income(self.request)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            total=self.object_list.filter(is_reversed=False).aggregate(s=Sum("amount"))["s"] or 0,
            types=IncomeType.objects.all(),
            funds=Fund.objects.all(),
            occasions=Occasion.objects.all(),
            can_see_giving=self.request.user.has_perm("finance.view_giving"),
        )
        return ctx


class IncomeExportView(StaffPermissionMixin, View):
    permission_required = "finance.view_incomeentry"

    def get(self, request):
        show_names = request.user.has_perm("finance.view_giving")
        rows = [
            [e.receipt_no, e.date, e.income_type.name, e.fund.name, e.occasion or "",
             e.giver if show_names else ("Member" if e.member_id else e.giver),
             e.get_payment_method_display(), e.account.name, e.reference, float(e.amount),
             "Reversed" if e.is_reversed else ""]
            for e in filtered_income(request)
        ]
        headers = ["Receipt", "Date", "Type", "Fund", "Occasion", "Given by", "Method", "Account", "Reference",
                   "Amount", "Status"]
        return excel_response("income", headers, rows)


class IncomeCreateView(StaffPermissionMixin, CreateView):
    permission_required = "finance.add_incomeentry"
    model = IncomeEntry
    form_class = IncomeEntryForm
    template_name = "finance/income_form.html"

    def get_initial(self):
        initial = super().get_initial()
        for key in ("member", "income_type", "occasion", "meeting", "account", "date", "programme"):
            if key in self.request.GET:
                initial[key] = self.request.GET[key]
        return initial

    def form_valid(self, form):
        form.instance.fund = form.cleaned_data["fund"]
        response = super().form_valid(form)
        messages.success(self.request, f"Saved receipt {self.object.receipt_no} for {self.object.amount}.")
        if "add_another" in self.request.POST:
            e = self.object
            return redirect(
                f"{reverse('finance:income_add')}?income_type={e.income_type_id}&account={e.account_id}"
                f"&date={e.date:%Y-%m-%d}" + (f"&occasion={e.occasion_id}" if e.occasion_id else "")
            )
        return response


class IncomeDetailView(StaffPermissionMixin, DetailView):
    permission_required = "finance.view_incomeentry"
    model = IncomeEntry
    template_name = "finance/income_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["reverse_form"] = ReverseForm()
        ctx["can_see_giving"] = self.request.user.has_perm("finance.view_giving")
        return ctx


class IncomeReverseView(StaffPermissionMixin, View):
    permission_required = "finance.reverse_incomeentry"

    def post(self, request, pk):
        entry = get_object_or_404(IncomeEntry, pk=pk)
        form = ReverseForm(request.POST)
        if form.is_valid():
            try:
                services.reverse_income(entry, request.user, form.cleaned_data["reason"])
                messages.success(request, f"Receipt {entry.receipt_no} reversed.")
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, _msg(exc))
        else:
            messages.error(request, "Give a reason for the reversal.")
        return redirect(entry)


class CollectionEntryView(StaffPermissionMixin, View):
    """Records a service's collections (offering, thanksgiving, etc.) in one go."""

    permission_required = "finance.add_incomeentry"
    template_name = "finance/collection_form.html"

    def get(self, request):
        return render(request, self.template_name, {
            "header": CollectionHeaderForm(initial={"meeting": request.GET.get("meeting")}),
            "formset": CollectionLineFormSet(),
        })

    def post(self, request):
        header = CollectionHeaderForm(request.POST)
        formset = CollectionLineFormSet(request.POST)
        if header.is_valid() and formset.is_valid():
            lines = [f.cleaned_data for f in formset if f.cleaned_data.get("amount")]
            if not lines:
                messages.error(request, "Enter at least one amount.")
            else:
                h = header.cleaned_data
                with transaction.atomic():
                    for line in lines:
                        IncomeEntry.objects.create(
                            date=h["date"], meeting=h["meeting"], occasion=h["occasion"], account=h["account"],
                            payment_method=h["payment_method"], counted_by=h["counted_by"],
                            verified_by=h["verified_by"], income_type=line["income_type"],
                            fund=line["income_type"].default_fund, amount=line["amount"], programme=h["programme"],
                            description=line.get("description", ""),
                        )
                total = sum(line["amount"] for line in lines)
                messages.success(request, f"Saved {len(lines)} collection entries totalling {total:,.2f}.")
                return redirect("finance:income_list")
        return render(request, self.template_name, {"header": header, "formset": formset})


# ---------- Expenses ----------
class ExpenseListView(StaffPermissionMixin, ListView):
    permission_required = "finance.view_expense"
    template_name = "finance/expense_list.html"
    paginate_by = 30

    def get_queryset(self):
        qs = Expense.objects.select_related("category", "fund", "created_by")
        if s := self.request.GET.get("status"):
            qs = qs.filter(status=s)
        if c := self.request.GET.get("category"):
            qs = qs.filter(category_id=c)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["statuses"] = Expense.Status.choices
        ctx["categories"] = ExpenseCategory.objects.all()
        return ctx


class ExpenseCreateView(StaffPermissionMixin, CreateView):
    permission_required = "finance.add_expense"
    model = Expense
    form_class = ExpenseForm
    template_name = "form.html"
    extra_context = {"title": "Request a payment (expense voucher)", "multipart": True}

    def get_initial(self):
        return {"programme": self.request.GET.get("programme")}

    def form_valid(self, form):
        form.instance.needs_pastor_approval = services.required_approvals(form.instance)
        messages.success(self.request, "Expense recorded and sent for approval.")
        return super().form_valid(form)


class ExpenseUpdateView(StaffPermissionMixin, UpdateView):
    permission_required = "finance.change_expense"
    form_class = ExpenseForm
    template_name = "form.html"
    extra_context = {"title": "Edit expense voucher", "multipart": True}

    def get_queryset(self):
        # Only vouchers nobody has approved yet can be edited.
        return Expense.objects.filter(status=Expense.Status.PENDING)

    def form_valid(self, form):
        form.instance.needs_pastor_approval = services.required_approvals(form.instance)
        return super().form_valid(form)


class ExpenseDetailView(StaffPermissionMixin, DetailView):
    permission_required = "finance.view_expense"
    model = Expense
    template_name = "finance/expense_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["reject_form"] = RejectForm()
        ctx["pay_form"] = PayForm()
        e, u = self.object, self.request.user
        ctx["can_approve"] = (
            e.is_open and u.has_perm("finance.approve_expense") and e.created_by_id != u.pk
            and u.pk not in (e.finance_approved_by_id, e.pastor_approved_by_id)
        )
        ctx["can_pay"] = e.status == Expense.Status.APPROVED and u.has_perm("finance.pay_expense")
        ctx["can_cancel"] = e.is_open and (e.created_by_id == u.pk or u.is_superuser)
        return ctx


def _msg(exc):
    return exc.messages[0] if hasattr(exc, "messages") else str(exc)


class ExpenseActionView(StaffPermissionMixin, View):
    permission_required = "finance.view_expense"

    def post(self, request, pk, action):
        expense = get_object_or_404(Expense, pk=pk)
        try:
            if action == "approve":
                services.approve_expense(expense, request.user)
                messages.success(request, "Approval recorded.")
            elif action == "reject":
                form = RejectForm(request.POST)
                services.reject_expense(expense, request.user, form.data.get("reason", ""))
                messages.success(request, "Expense rejected.")
            elif action == "pay":
                form = PayForm(request.POST)
                if not form.is_valid():
                    raise ValidationError("Choose the account the money was paid from and the date.")
                d = form.cleaned_data
                services.pay_expense(expense, request.user, d["account"], d["paid_on"], d["reference"])
                messages.success(request, "Payment recorded.")
            elif action == "cancel":
                services.cancel_expense(expense, request.user)
                messages.success(request, "Expense cancelled.")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, _msg(exc))
        return redirect(expense)


# ---------- Setup lists (funds, types, accounts) ----------
class FundListView(StaffPermissionMixin, ListView):
    permission_required = "finance.view_fund"
    template_name = "finance/fund_list.html"
    model = Fund

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["funds"] = [(f, f.balance()) for f in Fund.objects.all()]
        ctx["accounts"] = [(a, a.balance()) for a in PaymentAccount.objects.all()]
        ctx["income_types"] = IncomeType.objects.select_related("default_fund")
        ctx["occasions"] = Occasion.objects.all()
        ctx["categories"] = ExpenseCategory.objects.all()
        return ctx


def _simple(model, fields, title):
    class Create(StaffPermissionMixin, CreateView):
        permission_required = f"finance.add_{model._meta.model_name}"
        template_name = "form.html"
        success_url = reverse_lazy("finance:setup")
        extra_context = {"title": f"Add {title}"}

    class Update(StaffPermissionMixin, UpdateView):
        permission_required = f"finance.change_{model._meta.model_name}"
        template_name = "form.html"
        success_url = reverse_lazy("finance:setup")
        extra_context = {"title": f"Edit {title}"}

    for cls in (Create, Update):
        cls.model = model
        cls.fields = fields
    return Create.as_view(), Update.as_view()


fund_add, fund_edit = _simple(Fund, ["name", "code", "description", "is_restricted", "opening_balance", "is_active"], "fund")
type_add, type_edit = _simple(IncomeType, ["name", "default_fund", "requires_member", "is_tithe", "is_active"], "income type")
occasion_add, occasion_edit = _simple(Occasion, ["name", "year", "is_active"], "occasion")
account_add, account_edit = _simple(
    PaymentAccount, ["name", "kind", "provider", "account_number", "opening_balance", "is_active"], "account"
)
category_add, category_edit = _simple(ExpenseCategory, ["name", "is_active"], "expense category")


# ---------- Reports ----------
class ReportsHomeView(StaffPermissionMixin, TemplateView):
    permission_required = "finance.view_incomeentry"
    template_name = "finance/reports.html"


class IncomeStatementView(StaffPermissionMixin, TemplateView):
    permission_required = "finance.view_incomeentry"
    template_name = "finance/income_statement.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        start, end, form = period_from(self.request)
        income = (
            IncomeEntry.objects.valid().filter(date__range=(start, end))
            .values("income_type__name").annotate(total=Sum("amount")).order_by("-total")
        )
        expenses = (
            Expense.objects.filter(status=Expense.Status.PAID, paid_on__range=(start, end))
            .values("category__name").annotate(total=Sum("amount")).order_by("-total")
        )
        by_occasion = (
            IncomeEntry.objects.valid().filter(date__range=(start, end), occasion__isnull=False)
            .values("occasion__name", "occasion__year").annotate(total=Sum("amount")).order_by("-total")
        )
        total_in = sum((r["total"] for r in income), Decimal("0"))
        total_out = sum((r["total"] for r in expenses), Decimal("0"))
        ctx.update(form=form, start=start, end=end, income=income, expenses=expenses, by_occasion=by_occasion,
                   total_in=total_in, total_out=total_out, net=total_in - total_out)
        return ctx


class FundBalanceView(StaffPermissionMixin, TemplateView):
    permission_required = "finance.view_fund"
    template_name = "finance/fund_balances.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        as_of = self.request.GET.get("as_of") or date.today().isoformat()
        as_of_date = date.fromisoformat(as_of)
        rows = [(f, f.balance(as_of_date)) for f in Fund.objects.filter(is_active=True)]
        ctx.update(rows=rows, as_of=as_of_date, total=sum((b for _, b in rows), Decimal("0")))
        return ctx


class CashBookView(StaffPermissionMixin, TemplateView):
    """Every receipt and payment through one account, with a running balance."""

    permission_required = "finance.view_incomeentry"
    template_name = "finance/cash_book.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        start, end, form = period_from(self.request)
        accounts = PaymentAccount.objects.all()
        account = accounts.filter(pk=self.request.GET.get("account")).first() or accounts.first()
        lines, balance = [], Decimal("0")
        if account:
            before_in = IncomeEntry.objects.valid().filter(account=account, date__lt=start).aggregate(s=Sum("amount"))["s"] or 0
            before_out = Expense.objects.filter(paid_from=account, status=Expense.Status.PAID, paid_on__lt=start).aggregate(s=Sum("amount"))["s"] or 0
            balance = account.opening_balance + before_in - before_out
            opening = balance
            items = [
                (e.date, e.receipt_no, f"{e.income_type} – {e.giver if self.request.user.has_perm('finance.view_giving') else ''}".rstrip(" –"), e.amount, None)
                for e in IncomeEntry.objects.valid().filter(account=account, date__range=(start, end)).select_related("income_type", "member")
            ] + [
                (x.paid_on, x.voucher_no, f"{x.category} – {x.payee}", None, x.amount)
                for x in Expense.objects.filter(paid_from=account, status=Expense.Status.PAID, paid_on__range=(start, end)).select_related("category")
            ]
            items.sort(key=lambda r: (r[0], r[1]))
            for d, ref, desc, inflow, outflow in items:
                balance += (inflow or 0) - (outflow or 0)
                lines.append({"date": d, "ref": ref, "desc": desc, "in": inflow, "out": outflow, "balance": balance})
            ctx["opening"] = opening
        ctx.update(form=form, start=start, end=end, accounts=accounts, account=account, lines=lines, closing=balance)
        return ctx


class GivingStatementView(StaffPermissionMixin, TemplateView):
    """A member's giving for a period, printable for the member."""

    permission_required = "finance.view_giving"
    template_name = "finance/giving_statement.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        member = get_object_or_404(Member, pk=self.kwargs["member_pk"])
        start = self.request.GET.get("start") or date.today().replace(month=1, day=1).isoformat()
        end = self.request.GET.get("end") or date.today().isoformat()
        entries = IncomeEntry.objects.valid().filter(member=member, date__range=(start, end)).select_related("income_type", "occasion")
        summary = entries.values("income_type__name").annotate(total=Sum("amount")).order_by("income_type__name")
        ctx.update(member=member, entries=entries, summary=summary, start=start, end=end,
                   total=entries.aggregate(s=Sum("amount"))["s"] or 0)
        return ctx


class TitheReportView(StaffPermissionMixin, TemplateView):
    """Tithes by member for a period, with members who have not paid."""

    permission_required = "finance.view_giving"
    template_name = "finance/tithe_report.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        start, end, form = period_from(self.request)
        tithe_types = IncomeType.objects.filter(is_tithe=True)
        rows = (
            IncomeEntry.objects.valid().filter(income_type__in=tithe_types, date__range=(start, end))
            .values("member_id", "member__first_name", "member__last_name", "member__member_no")
            .annotate(total=Sum("amount")).order_by("member__last_name")
        )
        paid_ids = {r["member_id"] for r in rows}
        ctx.update(
            form=form, start=start, end=end, rows=rows,
            total=sum((r["total"] for r in rows), Decimal("0")),
            not_paid=Member.objects.filter(status=Member.Status.MEMBER).exclude(pk__in=paid_ids).count(),
        )
        if self.request.GET.get("export") == "xlsx":
            ctx["export"] = True
        return ctx

    def render_to_response(self, context, **kwargs):
        if context.get("export"):
            return excel_response(
                "tithes", ["Member ID", "Name", "Total"],
                [[r["member__member_no"], f"{r['member__first_name']} {r['member__last_name']}", float(r["total"])]
                 for r in context["rows"]],
            )
        return super().render_to_response(context, **kwargs)


# ---------- Programmes ----------
class ProgrammeListView(StaffPermissionMixin, ListView):
    permission_required = "finance.view_programme"
    template_name = "finance/programme_list.html"
    model = Programme


class ProgrammeCreateView(StaffPermissionMixin, CreateView):
    permission_required = "finance.add_programme"
    model = Programme
    form_class = ProgrammeForm
    template_name = "form.html"
    extra_context = {"title": "New programme"}


class ProgrammeUpdateView(StaffPermissionMixin, UpdateView):
    permission_required = "finance.change_programme"
    model = Programme
    form_class = ProgrammeForm
    template_name = "form.html"
    extra_context = {"title": "Edit programme"}


class ProgrammeDetailView(StaffPermissionMixin, DetailView):
    """Budget against actual for one programme: its income, its spending and the result."""

    permission_required = "finance.view_programme"
    model = Programme
    template_name = "finance/programme_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        p = self.object
        ctx["income_by_type"] = (
            p.income.filter(is_reversed=False).values("income_type__name").annotate(total=Sum("amount")).order_by("-total")
        )
        ctx["expense_by_category"] = (
            p.expenses.filter(status=Expense.Status.PAID).values("category__name").annotate(total=Sum("amount")).order_by("-total")
        )
        ctx["open_expenses"] = p.expenses.exclude(status__in=[Expense.Status.PAID, Expense.Status.REJECTED, Expense.Status.CANCELLED])
        ctx["budget_net"] = p.budget_income - p.budget_expense
        return ctx
