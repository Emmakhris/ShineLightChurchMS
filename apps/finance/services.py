"""Business rules for money: approval of expenses, payment and reversal of income."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.core.audit import log
from apps.core.models import ChurchSettings

from .models import Expense, IncomeEntry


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
