"""Online giving: start a checkout, then record the money only once the provider confirms it."""
import logging
from datetime import date

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.finance.models import IncomeEntry, PaymentAccount, PaymentMethod

from .backends import get_backend
from .models import OnlinePayment

log = logging.getLogger(__name__)


def online_account():
    """The account online gifts are received into (the provider's settlement wallet)."""
    account, _ = PaymentAccount.objects.get_or_create(
        name=settings.ONLINE_GIVING_ACCOUNT,
        defaults={"kind": PaymentAccount.Kind.MOMO, "provider": settings.PAYMENT_BACKEND.title()},
    )
    return account


def absolute(request, path):
    base = settings.SITE_URL.rstrip("/")
    return f"{base}{path}" if base else request.build_absolute_uri(path)


def start(payment, request):
    """Saves the payment and returns the provider's checkout page to send the payer to."""
    backend = get_backend()
    payment.provider = backend.name
    payment.save()
    urls = {
        "callback": absolute(request, reverse("giving:callback")),
        "return": absolute(request, reverse("giving:return", args=[payment.reference])),
        "cancel": absolute(request, reverse("giving:cancel", args=[payment.reference])),
    }
    checkout_id, checkout_url = backend.start(payment, urls)
    OnlinePayment.objects.filter(pk=payment.pk).update(checkout_id=checkout_id, checkout_url=checkout_url)
    return checkout_url


def _method(channel):
    text = (channel or "").lower()
    return PaymentMethod.CARD if any(w in text for w in ("card", "visa", "master")) else PaymentMethod.MOMO


def _record_income(payment):
    """Creates the receipt through the same rules as income recorded at the church office."""
    common = dict(
        account=online_account(), payment_method=_method(payment.channel),
        reference=(payment.provider_txn or payment.reference)[:100],
    )
    today = date.today()
    if payment.purpose == OnlinePayment.Purpose.WELFARE:
        from apps.welfare.services import pay_dues

        return pay_dues(payment.member.welfare, payment.welfare_months, paid_on=today, **common)
    if payment.purpose in (OnlinePayment.Purpose.PLEDGE, OnlinePayment.Purpose.PROJECT):
        from apps.projects.services import record_contribution

        return record_contribution(
            amount=payment.amount, date=today, project=payment.project, pledge=payment.pledge,
            member=payment.member, payer_name="" if payment.member_id else payment.payer_name, **common,
        )
    return IncomeEntry.objects.create(
        date=today, income_type=payment.income_type, fund=payment.income_type.default_fund, amount=payment.amount,
        member=payment.member, payer_name="" if payment.member_id else payment.payer_name,
        description=f"Online giving {payment.reference}" + (f": {payment.note}" if payment.note else ""), **common,
    )


@transaction.atomic
def apply_result(payment, result, *, trusted):
    """Updates a payment from a provider answer. Only a `trusted` answer (from the status API) records money."""
    payment = OnlinePayment.objects.select_for_update().get(pk=payment.pk)
    if payment.status == OnlinePayment.Status.PAID:
        return payment
    if result.raw:
        payment.raw = result.raw
    payment.provider_txn = result.provider_txn or payment.provider_txn
    payment.channel = (result.channel or payment.channel)[:60]
    if result.amount is not None:
        payment.amount_reported = result.amount
    if result.paid and trusted:
        if result.amount is not None and result.amount < payment.amount:
            payment.status = OnlinePayment.Status.REVIEW
            payment.status_note = f"Provider reports {result.amount}, less than the {payment.amount} expected."
        else:
            payment.paid_at = timezone.now()
            payment.income_entry = _record_income(payment)
            payment.status = OnlinePayment.Status.PAID
            payment.status_note = ""
    elif result.paid:
        payment.status = OnlinePayment.Status.REVIEW
        payment.status_note = "The provider says this was paid, but it could not be confirmed automatically. Check it in the provider's dashboard."
    elif result.failed and payment.status == OnlinePayment.Status.STARTED:
        payment.status = OnlinePayment.Status.FAILED
        payment.status_note = (result.message or "Not paid")[:255]
    payment.save()
    return payment


def refresh(payment):
    """Asks the provider for the payment's status (used on the return page and by staff)."""
    payment = OnlinePayment.objects.get(pk=payment.pk)
    if payment.status == OnlinePayment.Status.PAID:
        return payment
    result = get_backend().check(payment)
    if result is None:
        return payment
    return apply_result(payment, result, trusted=True)


def handle_callback(data):
    """The provider's notification. It is not signed, so it is checked against the status API."""
    backend = get_backend()
    note = backend.parse_callback(data)
    payment = OnlinePayment.objects.filter(reference=note.reference).first()
    if payment is None:
        log.warning("Payment callback for unknown reference %r", note.reference)
        return None
    if payment.checkout_id and note.checkout_id and note.checkout_id != payment.checkout_id:
        log.warning("Payment callback for %s has the wrong checkout id", payment.reference)
        return payment
    confirmed = backend.check(payment)
    if confirmed is not None and (confirmed.paid or confirmed.failed):
        return apply_result(payment, confirmed, trusted=True)
    return apply_result(payment, note, trusted=settings.PAYMENT_TRUST_CALLBACK)


@transaction.atomic
def confirm_manually(payment, user, provider_txn):
    """A treasurer confirms a payment after seeing it in the provider's dashboard."""
    if not user.has_perm("giving.confirm_onlinepayment"):
        raise PermissionDenied("You are not allowed to confirm online payments.")
    payment = OnlinePayment.objects.select_for_update().get(pk=payment.pk)
    if payment.status == OnlinePayment.Status.PAID:
        raise ValidationError("This payment is already recorded.")
    if not provider_txn.strip():
        raise ValidationError("Enter the transaction ID shown in the provider's dashboard.")
    payment.provider_txn = provider_txn.strip()[:100]
    payment.paid_at = timezone.now()
    payment.income_entry = _record_income(payment)
    payment.status = OnlinePayment.Status.PAID
    payment.status_note = f"Confirmed by {user}"
    payment.save()
    return payment


@transaction.atomic
def mark_failed(payment, user, reason):
    if not user.has_perm("giving.confirm_onlinepayment"):
        raise PermissionDenied("You are not allowed to change online payments.")
    payment = OnlinePayment.objects.select_for_update().get(pk=payment.pk)
    if payment.status == OnlinePayment.Status.PAID:
        raise ValidationError("A recorded payment cannot be marked as failed. Reverse its receipt instead.")
    if not reason.strip():
        raise ValidationError("Give a reason.")
    payment.status = OnlinePayment.Status.FAILED
    payment.status_note = f"{reason.strip()} ({user})"[:255]
    payment.save()
    return payment
