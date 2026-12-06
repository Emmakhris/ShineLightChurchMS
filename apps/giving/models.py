import secrets
from decimal import Decimal

from django.db import models
from django.urls import reverse
from django.utils import timezone

from apps.core.models import TimeStampedModel
from apps.finance.models import MONEY, POSITIVE, IncomeEntry, IncomeType
from apps.members.models import Member


def new_reference():
    """Our own unique reference, sent to the provider as clientReference."""
    return f"SLG{timezone.now():%y%m%d}{secrets.token_hex(4).upper()}"


class OnlinePayment(TimeStampedModel):
    """One attempt to give online. Becomes an income entry only once the provider confirms payment."""

    class Purpose(models.TextChoices):
        GIVING = "giving", "Tithe or offering"
        WELFARE = "welfare", "Welfare dues"
        PLEDGE = "pledge", "Pledge payment"
        PROJECT = "project", "Project contribution"

    class Status(models.TextChoices):
        STARTED = "started", "Started, not yet paid"
        PAID = "paid", "Paid and recorded"
        REVIEW = "review", "Needs checking"
        FAILED = "failed", "Failed or cancelled"

    reference = models.CharField(max_length=32, unique=True, default=new_reference, editable=False)
    provider = models.CharField(max_length=20)
    purpose = models.CharField(max_length=10, choices=Purpose.choices)
    income_type = models.ForeignKey(IncomeType, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    welfare_months = models.PositiveSmallIntegerField(null=True, blank=True)
    pledge = models.ForeignKey("projects.Pledge", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    project = models.ForeignKey("projects.Project", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    amount = models.DecimalField(**MONEY, validators=POSITIVE)
    member = models.ForeignKey(Member, null=True, blank=True, on_delete=models.PROTECT, related_name="online_payments")
    payer_name = models.CharField(max_length=150)
    payer_phone = models.CharField(max_length=30, blank=True)
    payer_email = models.EmailField(blank=True)
    note = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.STARTED)
    status_note = models.CharField(max_length=255, blank=True)
    checkout_id = models.CharField(max_length=100, blank=True, editable=False)
    checkout_url = models.URLField(max_length=500, blank=True, editable=False)
    provider_txn = models.CharField("Provider transaction ID", max_length=100, blank=True)
    amount_reported = models.DecimalField(**MONEY, null=True, blank=True)
    channel = models.CharField(max_length=60, blank=True, help_text="e.g. MTN MoMo, Visa")
    paid_at = models.DateTimeField(null=True, blank=True)
    income_entry = models.OneToOneField(
        IncomeEntry, null=True, blank=True, on_delete=models.PROTECT, related_name="online_payment"
    )
    raw = models.JSONField(default=dict, blank=True, help_text="Last message from the provider, for checking.")

    class Meta:
        ordering = ["-created_at"]
        permissions = [("confirm_onlinepayment", "Can confirm or reject online payments that need checking")]

    def __str__(self):
        return f"{self.reference} {self.amount}"

    def get_absolute_url(self):
        return reverse("giving:payment_detail", args=[self.pk])

    @property
    def description(self):
        if self.purpose == self.Purpose.WELFARE:
            return f"Welfare dues, {self.welfare_months} month{'s' if (self.welfare_months or 0) > 1 else ''}"
        if self.purpose == self.Purpose.PLEDGE:
            return f"Pledge payment: {self.pledge.purpose}"
        if self.purpose == self.Purpose.PROJECT:
            return f"Contribution: {self.project}"
        return str(self.income_type)

    @property
    def is_open(self):
        return self.status in (self.Status.STARTED, self.Status.REVIEW)


ZERO = Decimal("0")
