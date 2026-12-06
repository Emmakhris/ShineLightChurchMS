"""Business rules for money: approval of expenses, payment and reversal of income."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.core.audit import log
from apps.core.models import ChurchSettings

from .models import Budget, Expense, IncomeEntry, PaymentAccount, Reconciliation, Transfer


def required_approvals(expense):
    limit = ChurchSettings.load().expense_approval_limit
    return expense.amount > limit


@transaction.atomic
def approve_expense(expense, user):
    """Records one approval.

    Up to the limit: one approval from a finance approver.
    Above the limit: a finance approval and a head pastor approval, from two different people.
    Nobody may approve an expense they requested.
    """
    expense = Expense.objects.select_for_update().get(pk=expense.pk)
    if not expense.is_open:
        raise ValidationError("This expense is no longer awaiting approval.")
    if expense.created_by_id == user.pk:
        raise PermissionDenied("You cannot approve an expense you requested.")
    if not user.has_perm("finance.approve_expense"):
        raise PermissionDenied("You are not allowed to approve expenses.")

    large = required_approvals(expense)
    expense.needs_pastor_approval = large
    now = timezone.now()
    if user.pk in (expense.finance_approved_by_id, expense.pastor_approved_by_id):
        raise ValidationError("You have already approved this expense; a second person must approve it.")

    if large and expense.pastor_approved_by_id is None and user.has_perm("finance.approve_large_expense"):
        expense.pastor_approved_by, expense.pastor_approved_at = user, now
    elif expense.finance_approved_by_id is None:
        expense.finance_approved_by, expense.finance_approved_at = user, now
    else:
        raise PermissionDenied("This expense is above the limit and needs the head pastor's approval.")

    done = expense.finance_approved_by_id and (not large or expense.pastor_approved_by_id)
    expense.status = Expense.Status.APPROVED if done else Expense.Status.PARTLY_APPROVED
    expense.save()
    return expense


@transaction.atomic
def reject_expense(expense, user, reason):
    expense = Expense.objects.select_for_update().get(pk=expense.pk)
    if not expense.is_open:
        raise ValidationError("Only expenses awaiting approval can be rejected.")
    if not user.has_perm("finance.approve_expense"):
        raise PermissionDenied("You are not allowed to reject expenses.")
    if not reason.strip():
        raise ValidationError("Give a reason for rejecting.")
    expense.status = Expense.Status.REJECTED
    expense.rejected_by = user
    expense.rejection_reason = reason.strip()[:255]
    expense.save()
    return expense


@transaction.atomic
def pay_expense(expense, user, account, paid_on, reference=""):
    expense = Expense.objects.select_for_update().get(pk=expense.pk)
    if expense.status != Expense.Status.APPROVED:
        raise ValidationError("Only approved expenses can be paid.")
    if not user.has_perm("finance.pay_expense"):
        raise PermissionDenied("You are not allowed to record payments.")
    expense.status = Expense.Status.PAID
    expense.paid_from = account
    expense.paid_on = paid_on
    expense.paid_by = user
    expense.payment_reference = reference
    expense.save()
    return expense


@transaction.atomic
def cancel_expense(expense, user):
    expense = Expense.objects.select_for_update().get(pk=expense.pk)
    if not expense.is_open:
        raise ValidationError("Only expenses awaiting approval can be cancelled.")
    if expense.created_by_id != user.pk and not user.is_superuser:
        raise PermissionDenied("Only the person who requested it can cancel this expense.")
    expense.status = Expense.Status.CANCELLED
    expense.save()
    return expense


@transaction.atomic
def reverse_income(entry, user, reason):
    entry = IncomeEntry.objects.select_for_update().get(pk=entry.pk)
    if entry.is_reversed:
        raise ValidationError("This entry has already been reversed.")
    if not user.has_perm("finance.reverse_incomeentry"):
        raise PermissionDenied("You are not allowed to reverse income.")
    if not reason.strip():
        raise ValidationError("Give a reason for the reversal.")
    entry.is_reversed = True
    entry.reversed_at = timezone.now()
    entry.reversed_by = user
    entry.reversal_reason = reason.strip()[:255]
    entry.save()
    # Welfare months paid by this receipt become unpaid again.
    if hasattr(entry, "welfare_months"):
        entry.welfare_months.update(is_reversed=True)
    # A reversed pledge payment re-opens the pledge.
    if entry.pledge_id:
        entry.pledge.refresh_status()
    log("action", entry, note=f"Reversed: {entry.reversal_reason}")
    return entry


# ---------- Transfers between accounts ----------
@transaction.atomic
def create_transfer(*, user, from_account, to_account, amount, date, reference="", description=""):
    if not user.has_perm("finance.add_transfer"):
        raise PermissionDenied("You are not allowed to record transfers.")
    if from_account == to_account:
        raise ValidationError("Choose two different accounts.")
    if amount <= 0:
        raise ValidationError("The amount must be more than zero.")
    from_account = PaymentAccount.objects.select_for_update().get(pk=from_account.pk)
    if from_account.kind == PaymentAccount.Kind.CASH and from_account.balance(as_of=date) < amount:
        raise ValidationError(
            f"{from_account} only has {from_account.balance(as_of=date)} on {date:%d %b %Y}; "
            "record the missing receipts first."
        )
    return Transfer.objects.create(
        from_account=from_account, to_account=to_account, amount=amount, date=date,
        reference=reference, description=description,
    )


@transaction.atomic
def reverse_transfer(transfer, user, reason):
    transfer = Transfer.objects.select_for_update().get(pk=transfer.pk)
    if transfer.is_reversed:
        raise ValidationError("This transfer has already been reversed.")
    if not user.has_perm("finance.change_transfer"):
        raise PermissionDenied("You are not allowed to reverse transfers.")
    if not reason.strip():
        raise ValidationError("Give a reason for the reversal.")
    if transfer.from_cleared_on or transfer.to_cleared_on:
        raise ValidationError("This transfer is already matched to a statement and cannot be reversed.")
    transfer.is_reversed = True
    transfer.reversal_reason = reason.strip()[:255]
    transfer.save()
    log("action", transfer, note=f"Reversed: {transfer.reversal_reason}")
    return transfer


# ---------- Bank and MoMo reconciliation ----------
def uncleared_items(account, up_to):
    """Book items for an account, up to a date, not yet matched to a statement.

    Each item is a dict with a key such as "i12" (income), "e5" (expense), "ti3"/"to3" (transfer in/out).
    """
    items = []
    for e in IncomeEntry.objects.valid().filter(account=account, cleared_on=None, date__lte=up_to).select_related("income_type"):
        items.append({"key": f"i{e.pk}", "date": e.date, "ref": e.receipt_no, "desc": str(e.income_type),
                      "detail": e.reference, "in": e.amount, "out": None})
    for x in Expense.objects.filter(paid_from=account, status=Expense.Status.PAID, cleared_on=None, paid_on__lte=up_to).select_related("category"):
        items.append({"key": f"e{x.pk}", "date": x.paid_on, "ref": x.voucher_no, "desc": f"{x.category} – {x.payee}",
                      "detail": x.payment_reference, "in": None, "out": x.amount})
    for t in Transfer.objects.valid().filter(to_account=account, to_cleared_on=None, date__lte=up_to).select_related("from_account"):
        items.append({"key": f"ti{t.pk}", "date": t.date, "ref": t.transfer_no, "desc": f"Transfer from {t.from_account}",
                      "detail": t.reference, "in": t.amount, "out": None})
    for t in Transfer.objects.valid().filter(from_account=account, from_cleared_on=None, date__lte=up_to).select_related("to_account"):
        items.append({"key": f"to{t.pk}", "date": t.date, "ref": t.transfer_no, "desc": f"Transfer to {t.to_account}",
                      "detail": t.reference, "in": None, "out": t.amount})
    items.sort(key=lambda r: (r["date"], r["ref"]))
    return items


@transaction.atomic
def reconcile(*, user, account, statement_date, statement_balance, keys, notes=""):
    """Marks the chosen items as on the statement and saves the reconciliation.

    A difference between the statement and the cleared balance must be explained in the notes.
    """
    if not user.has_perm("finance.add_reconciliation"):
        raise PermissionDenied("You are not allowed to reconcile accounts.")
    account = PaymentAccount.objects.select_for_update().get(pk=account.pk)
    available = {item["key"]: item for item in uncleared_items(account, statement_date)}
    chosen = [available[k] for k in keys if k in available]
    if len(chosen) != len(set(keys)):
        raise ValidationError("Some items were changed by someone else. Reload the page and try again.")
    cleared = account.cleared_balance() + sum((i["in"] or 0) - (i["out"] or 0) for i in chosen)
    if cleared != statement_balance and not notes.strip():
        raise ValidationError(
            f"The ticked items give {cleared}, but the statement shows {statement_balance}. "
            "Find the difference, or explain it in the notes."
        )
    ids = {"i": [], "e": [], "ti": [], "to": []}
    for k in keys:
        prefix = k[:2] if k[:2] in ("ti", "to") else k[0]
        ids[prefix].append(int(k[len(prefix):]))
    IncomeEntry.objects.filter(pk__in=ids["i"]).update(cleared_on=statement_date)
    Expense.objects.filter(pk__in=ids["e"]).update(cleared_on=statement_date)
    Transfer.objects.filter(pk__in=ids["ti"]).update(to_cleared_on=statement_date)
    Transfer.objects.filter(pk__in=ids["to"]).update(from_cleared_on=statement_date)
    return Reconciliation.objects.create(
        account=account, statement_date=statement_date, statement_balance=statement_balance,
        cleared_balance=cleared, book_balance=account.balance(as_of=statement_date),
        items_cleared=len(chosen), notes=notes.strip(),
    )


# ---------- Budgets ----------
@transaction.atomic
def approve_budget(budget, user):
    budget = Budget.objects.select_for_update().get(pk=budget.pk)
    if not user.has_perm("finance.approve_budget"):
        raise PermissionDenied("You are not allowed to approve budgets.")
    if budget.created_by_id == user.pk:
        raise PermissionDenied("Someone other than the person who prepared the budget must approve it.")
    if budget.status == Budget.Status.APPROVED:
        raise ValidationError("This budget is already approved.")
    budget.status = Budget.Status.APPROVED
    budget.approved_by = user
    budget.approved_at = timezone.now()
    budget.save()
    return budget


def budget_vs_actual(budget):
    """Rows of (name, budget, actual, variance, percent) for income and expenditure."""
    from django.db.models import Sum

    start, end = budget.period
    income = dict(
        IncomeEntry.objects.valid().filter(date__range=(start, end)).values_list("income_type").annotate(s=Sum("amount"))
    )
    spent = dict(
        Expense.objects.filter(status=Expense.Status.PAID, paid_on__range=(start, end))
        .values_list("category").annotate(s=Sum("amount"))
    )
    result = {}
    for kind, actuals, attr in (("income", income, "income_type"), ("expense", spent, "category")):
        rows, seen = [], set()
        for line in budget.lines.filter(kind=kind).select_related(attr):
            key = getattr(line, f"{attr}_id")
            seen.add(key)
            rows.append(_row(str(getattr(line, attr)), line.amount, actuals.get(key) or 0, kind))
        # Money that came in or went out with no budget line is shown too, so nothing is hidden.
        from .models import ExpenseCategory, IncomeType

        model = IncomeType if kind == "income" else ExpenseCategory
        for obj in model.objects.filter(pk__in=[k for k in actuals if k not in seen]):
            rows.append(_row(f"{obj} (not budgeted)", 0, actuals[obj.pk], kind))
        result[kind] = rows
        result[f"{kind}_budget"] = sum(r["budget"] for r in rows)
        result[f"{kind}_actual"] = sum(r["actual"] for r in rows)
    return result


def _row(name, budgeted, actual, kind):
    from decimal import Decimal

    budgeted, actual = Decimal(budgeted), Decimal(actual)
    # Positive variance is good news: more income, or less spending, than planned.
    variance = actual - budgeted if kind == "income" else budgeted - actual
    percent = int(actual * 100 / budgeted) if budgeted else None
    return {"name": name, "budget": budgeted, "actual": actual, "variance": variance, "percent": percent}
