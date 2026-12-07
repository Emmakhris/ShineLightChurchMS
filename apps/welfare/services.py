"""Welfare rules: paying dues month by month, and approving and paying claims."""
from datetime import date
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.core.models import ChurchSettings
from apps.finance.models import Expense, ExpenseCategory, Fund, IncomeEntry, IncomeType

from .models import WelfareClaim, WelfareContribution, add_months


def welfare_fund():
    return Fund.objects.get(code="WEL")


def welfare_income_type():
    return IncomeType.objects.get(name="Welfare Dues")


@transaction.atomic
def pay_dues(welfare_member, months, *, paid_on, account, payment_method, reference="", user=None):
    """Records a payment covering `months` months, starting from the next unpaid month."""
    due = ChurchSettings.load().welfare_monthly_due
    if due <= 0:
        raise ValidationError("Set the monthly welfare due in Church settings first.")
    if months < 1:
        raise ValidationError("Pay for at least one month.")
    if not welfare_member.is_active:
        raise ValidationError("This member's welfare membership is not active.")
    entry = IncomeEntry.objects.create(
        date=paid_on,
        income_type=welfare_income_type(),
        fund=welfare_fund(),
        amount=due * months,
        member=welfare_member.member,
        account=account,
        payment_method=payment_method,
        reference=reference,
        description=f"Welfare dues, {months} month{'s' if months > 1 else ''}",
    )
    period = welfare_member.next_unpaid_month()
    covered = []
    for _ in range(months):
        WelfareContribution.objects.create(welfare_member=welfare_member, period=period, amount=due, income_entry=entry)
        covered.append(period)
        period = add_months(period, 1)
    entry.description = f"Welfare dues {covered[0]:%b %Y}" + (f" to {covered[-1]:%b %Y}" if len(covered) > 1 else "")
    entry.save(update_fields=["description"])
    return entry


def check_can_claim(welfare_member):
    s = ChurchSettings.load()
    if not welfare_member.is_active:
        raise ValidationError("This member's welfare membership is not active.")
    if welfare_member.arrears_months > s.welfare_max_arrears_months:
        raise ValidationError(
            f"{welfare_member.member} is {welfare_member.arrears_months} months behind on dues. "
            f"Members may be at most {s.welfare_max_arrears_months} months behind to claim."
        )


@transaction.atomic
def decide_claim(claim, user, approve, amount=None, note=""):
    claim = WelfareClaim.objects.select_for_update().get(pk=claim.pk)
    if claim.status != WelfareClaim.Status.PENDING:
        raise ValidationError("This claim has already been decided.")
    if not user.has_perm("welfare.approve_welfareclaim"):
        raise PermissionDenied("You are not allowed to decide welfare claims.")
    if claim.created_by_id == user.pk:
        raise PermissionDenied("You cannot decide a claim you recorded.")
    if approve:
        amount = Decimal(amount if amount not in (None, "") else claim.amount_requested)
        if amount <= 0:
            raise ValidationError("The approved amount must be more than zero.")
        claim.amount_approved = amount
        claim.status = WelfareClaim.Status.APPROVED
    else:
        if not note.strip():
            raise ValidationError("Give a reason for rejecting the claim.")
        claim.status = WelfareClaim.Status.REJECTED
    claim.decided_by = user
    claim.decided_at = timezone.now()
    claim.decision_note = note.strip()[:255]
    claim.save()
    return claim


@transaction.atomic
def pay_claim(claim, user, account, paid_on=None, reference=""):
    """Pays an approved claim from the Welfare Fund and records it as a paid expense."""
    claim = WelfareClaim.objects.select_for_update().get(pk=claim.pk)
    if claim.status != WelfareClaim.Status.APPROVED:
        raise ValidationError("Only approved claims can be paid.")
    if not user.has_perm("finance.pay_expense"):
        raise PermissionDenied("You are not allowed to record payments.")
    fund = welfare_fund()
    if fund.balance() < claim.amount_approved:
        raise ValidationError(f"The Welfare Fund has only {fund.balance():,.2f}, which is not enough for this claim.")
    category, _ = ExpenseCategory.objects.get_or_create(name="Welfare benefit")
    paid_on = paid_on or date.today()
    expense = Expense(
        category=category,
        fund=fund,
        payee=claim.welfare_member.member.full_name,
        description=f"Welfare benefit: {claim.get_claim_type_display()}",
        amount=claim.amount_approved,
        status=Expense.Status.PAID,
        finance_approved_by=claim.decided_by,
        finance_approved_at=claim.decided_at,
        paid_from=account,
        paid_on=paid_on,
        paid_by=user,
        payment_reference=reference,
    )
    expense.save()
    claim.expense = expense
    claim.status = WelfareClaim.Status.PAID
    claim.save()
    return claim
