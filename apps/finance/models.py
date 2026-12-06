from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum
from django.urls import reverse

from apps.attendance.models import Meeting
from apps.core.models import TimeStampedModel
from apps.members.models import Member

MONEY = dict(max_digits=14, decimal_places=2)
POSITIVE = [MinValueValidator(Decimal("0.01"))]


class Fund(TimeStampedModel):
    """A pot of money kept for one purpose, e.g. General, Tithes, Building, Welfare."""

    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=20, unique=True)
    description = models.TextField(blank=True)
    is_restricted = models.BooleanField(
        default=False, help_text="Restricted funds may only be spent on their stated purpose."
    )
    opening_balance = models.DecimalField(**MONEY, default=Decimal("0"))
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def balance(self, as_of=None):
        income = IncomeEntry.objects.valid().filter(fund=self)
        spent = Expense.objects.filter(fund=self, status=Expense.Status.PAID)
        if as_of:
            income = income.filter(date__lte=as_of)
            spent = spent.filter(paid_on__lte=as_of)
        total_in = income.aggregate(s=Sum("amount"))["s"] or Decimal("0")
        total_out = spent.aggregate(s=Sum("amount"))["s"] or Decimal("0")
        return self.opening_balance + total_in - total_out


class PaymentAccount(TimeStampedModel):
    """Where money is held: cash box, bank account or mobile money wallet."""

    class Kind(models.TextChoices):
        CASH = "cash", "Cash"
        BANK = "bank", "Bank account"
        MOMO = "momo", "Mobile money"

    name = models.CharField(max_length=100, unique=True)
    kind = models.CharField(max_length=5, choices=Kind.choices, default=Kind.CASH)
    account_number = models.CharField(max_length=50, blank=True)
    provider = models.CharField(max_length=100, blank=True, help_text="Bank or network name, e.g. GCB, MTN MoMo")
    opening_balance = models.DecimalField(**MONEY, default=Decimal("0"))
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["kind", "name"]

    def __str__(self):
        return self.name

    def balance(self):
        total_in = IncomeEntry.objects.valid().filter(account=self).aggregate(s=Sum("amount"))["s"] or Decimal("0")
        total_out = (
            Expense.objects.filter(paid_from=self, status=Expense.Status.PAID).aggregate(s=Sum("amount"))["s"]
            or Decimal("0")
        )
        return self.opening_balance + total_in - total_out


class IncomeType(TimeStampedModel):
    """Tithe, Sunday offering, thanksgiving, special offering, etc. Admins can add more."""

    name = models.CharField(max_length=100, unique=True)
    default_fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="+")
    requires_member = models.BooleanField(
        default=False, help_text="Tick for income always given by a named member, such as tithes."
    )
    is_tithe = models.BooleanField(default=False, help_text="Counted in the tithe report.")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Occasion(TimeStampedModel):
    """A special occasion an offering is for: Harvest, Thanksgiving, Pastor's appreciation..."""

    name = models.CharField(max_length=100, unique=True)
    year = models.PositiveIntegerField(null=True, blank=True, help_text="Optional, e.g. Harvest 2026")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-is_active", "name"]

    def __str__(self):
        return f"{self.name} {self.year}" if self.year else self.name


class Programme(TimeStampedModel):
    """A church programme or event with its own budget: convention, harvest, retreat..."""

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        RUNNING = "running", "Running"
        CLOSED = "closed", "Closed"

    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    budget_income = models.DecimalField("Budgeted income", **MONEY, default=Decimal("0"))
    budget_expense = models.DecimalField("Budgeted expenditure", **MONEY, default=Decimal("0"))
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PLANNED)

    class Meta:
        ordering = ["-start_date"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("finance:programme_detail", args=[self.pk])

    @property
    def actual_income(self):
        return IncomeEntry.objects.valid().filter(programme=self).aggregate(s=Sum("amount"))["s"] or Decimal("0")

    @property
    def actual_expense(self):
        return (
            Expense.objects.filter(programme=self, status=Expense.Status.PAID).aggregate(s=Sum("amount"))["s"]
            or Decimal("0")
        )

    @property
    def net(self):
        return self.actual_income - self.actual_expense


class PaymentMethod(models.TextChoices):
    CASH = "cash", "Cash"
    MOMO = "momo", "Mobile money"
    BANK = "bank", "Bank transfer / deposit"
    CHEQUE = "cheque", "Cheque"
    CARD = "card", "Card"


class IncomeQuerySet(models.QuerySet):
    def valid(self):
        return self.filter(is_reversed=False)


class IncomeEntry(TimeStampedModel):
    """One receipt of money. Never deleted: mistakes are reversed with a reason."""

    receipt_no = models.CharField(max_length=20, unique=True, blank=True, editable=False)
    date = models.DateField(default=date.today)
    income_type = models.ForeignKey(IncomeType, on_delete=models.PROTECT, related_name="entries")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="income")
    amount = models.DecimalField(**MONEY, validators=POSITIVE)
    member = models.ForeignKey(Member, null=True, blank=True, on_delete=models.PROTECT, related_name="giving")
    payer_name = models.CharField(max_length=150, blank=True, help_text="For givers who are not members.")
    occasion = models.ForeignKey(Occasion, null=True, blank=True, on_delete=models.PROTECT, related_name="income")
    meeting = models.ForeignKey(
        Meeting, null=True, blank=True, on_delete=models.SET_NULL, related_name="income", verbose_name="Service"
    )
    programme = models.ForeignKey(
        Programme, null=True, blank=True, on_delete=models.PROTECT, related_name="income"
    )
    project = models.ForeignKey(
        "projects.Project", null=True, blank=True, on_delete=models.PROTECT, related_name="contributions"
    )
    pledge = models.ForeignKey(
        "projects.Pledge", null=True, blank=True, on_delete=models.PROTECT, related_name="payments"
    )
    payment_method = models.CharField(max_length=6, choices=PaymentMethod.choices, default=PaymentMethod.CASH)
    account = models.ForeignKey(
        PaymentAccount, on_delete=models.PROTECT, related_name="income", verbose_name="Received into"
    )
    reference = models.CharField(max_length=100, blank=True, help_text="MoMo transaction ID, cheque or slip no.")
    description = models.CharField(max_length=255, blank=True)
    counted_by = models.CharField(max_length=150, blank=True)
    verified_by = models.CharField(max_length=150, blank=True)
    is_reversed = models.BooleanField(default=False)
    reversed_at = models.DateTimeField(null=True, blank=True)
    reversed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reversal_reason = models.CharField(max_length=255, blank=True)

    objects = IncomeQuerySet.as_manager()

    class Meta:
        ordering = ["-date", "-pk"]
        verbose_name_plural = "income entries"
        permissions = [
            ("reverse_incomeentry", "Can reverse an income entry"),
            ("view_giving", "Can see what individual members give"),
        ]

    def __str__(self):
        return f"{self.receipt_no} {self.income_type} {self.amount}"

    def get_absolute_url(self):
        return reverse("finance:income_detail", args=[self.pk])

    @property
    def giver(self):
        if self.member_id:
            return self.member.full_name
        return self.payer_name or "Anonymous / collection"

    def save(self, *args, **kwargs):
        if not self.fund_id and self.income_type_id:
            self.fund = self.income_type.default_fund
        super().save(*args, **kwargs)
        if not self.receipt_no:
            self.receipt_no = f"RC{self.date:%y}-{self.pk:06d}"
            IncomeEntry.objects.filter(pk=self.pk).update(receipt_no=self.receipt_no)


class ExpenseCategory(TimeStampedModel):
    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "expense categories"

    def __str__(self):
        return self.name


class Expense(TimeStampedModel):
    """A payment voucher: requested, approved (twice above the limit), then paid."""

    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting approval"
        PARTLY_APPROVED = "partly", "Awaiting second approval"
        APPROVED = "approved", "Approved, not yet paid"
        PAID = "paid", "Paid"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    voucher_no = models.CharField(max_length=20, unique=True, blank=True, editable=False)
    date = models.DateField("Date requested", default=date.today)
    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT, related_name="expenses")
    fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="expenses", help_text="Fund to pay from.")
    payee = models.CharField(max_length=150)
    description = models.CharField(max_length=255)
    amount = models.DecimalField(**MONEY, validators=POSITIVE)
    programme = models.ForeignKey(
        Programme, null=True, blank=True, on_delete=models.PROTECT, related_name="expenses"
    )
    attachment = models.FileField(upload_to="expenses/%Y/", blank=True, help_text="Invoice or receipt")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    finance_approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    finance_approved_at = models.DateTimeField(null=True, blank=True)
    pastor_approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    pastor_approved_at = models.DateTimeField(null=True, blank=True)
    needs_pastor_approval = models.BooleanField(default=False, editable=False)
    rejected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    rejection_reason = models.CharField(max_length=255, blank=True)
    paid_from = models.ForeignKey(
        PaymentAccount, null=True, blank=True, on_delete=models.PROTECT, related_name="expenses"
    )
    paid_on = models.DateField(null=True, blank=True)
    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    payment_reference = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ["-date", "-pk"]
        permissions = [
            ("approve_expense", "Can approve expenses"),
            ("approve_large_expense", "Can give the second approval for expenses above the limit"),
            ("pay_expense", "Can mark approved expenses as paid"),
        ]

    def __str__(self):
        return f"{self.voucher_no} {self.payee} {self.amount}"

    def get_absolute_url(self):
        return reverse("finance:expense_detail", args=[self.pk])

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.voucher_no:
            self.voucher_no = f"PV{self.date:%y}-{self.pk:06d}"
            Expense.objects.filter(pk=self.pk).update(voucher_no=self.voucher_no)

    @property
    def is_open(self):
        return self.status in (self.Status.PENDING, self.Status.PARTLY_APPROVED)
