from datetime import date
from decimal import Decimal

from django.db import models
from django.db.models import Sum
from django.urls import reverse

from apps.core.models import TimeStampedModel
from apps.finance.models import MONEY, POSITIVE, Expense, Fund, IncomeEntry, Occasion
from apps.members.models import Member


class Project(TimeStampedModel):
    """Something the church raises money for: a building, a bus, an outreach."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Raising funds"
        COMPLETED = "completed", "Completed"
        PAUSED = "paused", "Paused"
        CANCELLED = "cancelled", "Cancelled"

    name = models.CharField(max_length=150, unique=True)
    description = models.TextField(blank=True)
    target_amount = models.DecimalField(**MONEY, validators=POSITIVE)
    start_date = models.DateField(default=date.today)
    end_date = models.DateField(null=True, blank=True, help_text="Target date to reach the amount.")
    fund = models.ForeignKey(
        Fund, on_delete=models.PROTECT, related_name="projects", blank=True,
        help_text="Leave empty to create a fund for this project automatically.",
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)

    class Meta:
        ordering = ["status", "-start_date"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("projects:project_detail", args=[self.pk])

    def save(self, *args, **kwargs):
        if not self.fund_id:
            code = f"PRJ{(Project.objects.count() + 1):03d}"
            while Fund.objects.filter(code=code).exists():
                code = f"PRJ{int(code[3:]) + 1:03d}"
            self.fund = Fund.objects.create(
                name=self.name[:100], code=code, is_restricted=True, description=f"Project: {self.name}"
            )
        super().save(*args, **kwargs)

    @property
    def raised(self):
        return IncomeEntry.objects.valid().filter(project=self).aggregate(s=Sum("amount"))["s"] or Decimal("0")

    @property
    def spent(self):
        return Expense.objects.filter(fund=self.fund, status=Expense.Status.PAID).aggregate(s=Sum("amount"))["s"] or Decimal("0")

    @property
    def percent(self):
        return min(int(self.raised * 100 / self.target_amount), 100) if self.target_amount else 0

    @property
    def remaining(self):
        return max(self.target_amount - self.raised, Decimal("0"))

    @property
    def pledged(self):
        return self.pledges.exclude(status=Pledge.Status.CANCELLED).aggregate(s=Sum("amount"))["s"] or Decimal("0")


class Pledge(TimeStampedModel):
    """A promise to give: to a project, or for an occasion such as Harvest."""

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        FULFILLED = "fulfilled", "Fulfilled"
        CANCELLED = "cancelled", "Cancelled"

    project = models.ForeignKey(Project, null=True, blank=True, on_delete=models.PROTECT, related_name="pledges")
    occasion = models.ForeignKey(Occasion, null=True, blank=True, on_delete=models.PROTECT, related_name="pledges")
    member = models.ForeignKey(Member, null=True, blank=True, on_delete=models.PROTECT, related_name="pledges")
    pledger_name = models.CharField(max_length=150, blank=True, help_text="For pledgers who are not members.")
    pledger_phone = models.CharField(max_length=30, blank=True)
    amount = models.DecimalField(**MONEY, validators=POSITIVE)
    pledge_date = models.DateField(default=date.today)
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-pledge_date"]

    def __str__(self):
        return f"{self.pledger} – {self.purpose}"

    def get_absolute_url(self):
        return reverse("projects:pledge_detail", args=[self.pk])

    @property
    def pledger(self):
        return self.member.full_name if self.member_id else self.pledger_name

    @property
    def phone(self):
        return self.member.phone if self.member_id else self.pledger_phone

    @property
    def purpose(self):
        return str(self.project or self.occasion or "General pledge")

    @property
    def paid(self):
        return self.payments.filter(is_reversed=False).aggregate(s=Sum("amount"))["s"] or Decimal("0")

    @property
    def balance(self):
        return max(self.amount - self.paid, Decimal("0"))

    @property
    def is_overdue(self):
        return self.status == self.Status.OPEN and self.due_date and self.due_date < date.today() and self.balance > 0

    def refresh_status(self):
        if self.status == self.Status.CANCELLED:
            return
        new = self.Status.FULFILLED if self.paid >= self.amount else self.Status.OPEN
        if new != self.status:
            self.status = new
            self.save(update_fields=["status", "updated_at"])
