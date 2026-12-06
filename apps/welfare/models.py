from datetime import date

from django.conf import settings
from django.db import models
from django.db.models import Sum
from django.urls import reverse

from apps.core.models import ChurchSettings, TimeStampedModel
from apps.finance.models import MONEY, POSITIVE, Expense, IncomeEntry
from apps.members.models import Member


def month_start(d):
    return d.replace(day=1)


def add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


def months_between(start, end):
    """Number of months from start to end, both counted (Jan to Mar = 3)."""
    return (end.year - start.year) * 12 + end.month - start.month + 1


class WelfareMember(TimeStampedModel):
    """A member enrolled in the welfare scheme from a given month."""

    member = models.OneToOneField(Member, on_delete=models.CASCADE, related_name="welfare")
    start_month = models.DateField(blank=True, help_text="Dues are counted from this month.")
    is_active = models.BooleanField(default=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["member__last_name", "member__first_name"]

    def __str__(self):
        return f"{self.member} (welfare)"

    def get_absolute_url(self):
        return reverse("welfare:member_detail", args=[self.pk])

    def save(self, *args, **kwargs):
        self.start_month = month_start(self.start_month or date.today())
        super().save(*args, **kwargs)

    @property
    def months_paid(self):
        return self.contributions.filter(is_reversed=False).count()

    @property
    def months_due(self):
        today = date.today()
        if self.start_month > today:
            return 0
        return months_between(self.start_month, today)

    @property
    def arrears_months(self):
        return max(self.months_due - self.months_paid, 0)

    @property
    def arrears_amount(self):
        return self.arrears_months * ChurchSettings.load().welfare_monthly_due

    @property
    def paid_up_to(self):
        last = self.contributions.filter(is_reversed=False).order_by("-period").first()
        return last.period if last else None

    @property
    def in_good_standing(self):
        return self.is_active and self.arrears_months <= ChurchSettings.load().welfare_max_arrears_months

    def next_unpaid_month(self):
        last = self.paid_up_to
        return add_months(last, 1) if last else self.start_month

    @property
    def total_paid(self):
        return self.contributions.filter(is_reversed=False).aggregate(s=Sum("amount"))["s"] or 0


class WelfareContribution(TimeStampedModel):
    """One month of welfare dues, linked to the receipt that paid it."""

    welfare_member = models.ForeignKey(WelfareMember, on_delete=models.CASCADE, related_name="contributions")
    period = models.DateField(help_text="First day of the month this payment covers.")
    amount = models.DecimalField(**MONEY)
    income_entry = models.ForeignKey(IncomeEntry, on_delete=models.PROTECT, related_name="welfare_months")
    is_reversed = models.BooleanField(default=False)

    class Meta:
        ordering = ["-period"]
        constraints = [
            models.UniqueConstraint(
                fields=["welfare_member", "period"], condition=models.Q(is_reversed=False), name="one_payment_per_month"
            )
        ]

    def __str__(self):
        return f"{self.welfare_member.member} {self.period:%b %Y}"


class WelfareClaim(TimeStampedModel):
    """A request for a welfare benefit, approved by the welfare committee, then paid from the Welfare Fund."""

    class ClaimType(models.TextChoices):
        BEREAVEMENT = "bereavement", "Bereavement"
        HOSPITAL = "hospital", "Hospitalisation / illness"
        CHILDBIRTH = "childbirth", "Childbirth"
        MARRIAGE = "marriage", "Marriage"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting approval"
        APPROVED = "approved", "Approved, not yet paid"
        PAID = "paid", "Paid"
        REJECTED = "rejected", "Rejected"

    welfare_member = models.ForeignKey(WelfareMember, on_delete=models.PROTECT, related_name="claims")
    claim_type = models.CharField(max_length=12, choices=ClaimType.choices)
    event_date = models.DateField(default=date.today)
    description = models.TextField()
    amount_requested = models.DecimalField(**MONEY, validators=POSITIVE)
    amount_approved = models.DecimalField(**MONEY, null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=255, blank=True)
    expense = models.OneToOneField(Expense, null=True, blank=True, on_delete=models.PROTECT, related_name="welfare_claim")

    class Meta:
        ordering = ["-created_at"]
        permissions = [("approve_welfareclaim", "Can approve or reject welfare claims")]

    def __str__(self):
        return f"{self.get_claim_type_display()} – {self.welfare_member.member}"

    def get_absolute_url(self):
        return reverse("welfare:claim_detail", args=[self.pk])
