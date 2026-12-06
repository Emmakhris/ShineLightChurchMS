from datetime import date, timedelta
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

    def balance(self, as_of=None):
        """Book balance: opening + receipts + transfers in - payments - transfers out."""
        income = IncomeEntry.objects.valid().filter(account=self)
        spent = Expense.objects.filter(paid_from=self, status=Expense.Status.PAID)
        t_in = Transfer.objects.valid().filter(to_account=self)
        t_out = Transfer.objects.valid().filter(from_account=self)
        if as_of:
            income, spent = income.filter(date__lte=as_of), spent.filter(paid_on__lte=as_of)
            t_in, t_out = t_in.filter(date__lte=as_of), t_out.filter(date__lte=as_of)
        return self.opening_balance + _sum(income) + _sum(t_in) - _sum(spent) - _sum(t_out)

    def cleared_balance(self):
        """Balance of items already ticked off against a bank or MoMo statement."""
        income = IncomeEntry.objects.valid().filter(account=self, cleared_on__isnull=False)
        spent = Expense.objects.filter(paid_from=self, status=Expense.Status.PAID, cleared_on__isnull=False)
        t_in = Transfer.objects.valid().filter(to_account=self, to_cleared_on__isnull=False)
        t_out = Transfer.objects.valid().filter(from_account=self, from_cleared_on__isnull=False)
        return self.opening_balance + _sum(income) + _sum(t_in) - _sum(spent) - _sum(t_out)


def _sum(qs):
    return qs.aggregate(s=Sum("amount"))["s"] or Decimal("0")


class IncomeType(TimeStampedModel):
    """Tithe, Sunday offering, thanksgiving, special offering, etc. Admins can add more."""

    name = models.CharField(max_length=100, unique=True)
    default_fund = models.ForeignKey(Fund, on_delete=models.PROTECT, related_name="+")
    requires_member = models.BooleanField(
        default=False, help_text="Tick for income always given by a named member, such as tithes."
    )
    is_tithe = models.BooleanField(default=False, help_text="Counted in the tithe report.")
    allow_online = models.BooleanField(
        "Can be given online", default=False, help_text="Shown on the online giving page."
    )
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
    cleared_on = models.DateField(
        null=True, blank=True, editable=False, help_text="Date of the bank or MoMo statement it was matched to."
    )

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
    cleared_on = models.DateField(null=True, blank=True, editable=False)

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


class TransferQuerySet(models.QuerySet):
    def valid(self):
        return self.filter(is_reversed=False)


class Transfer(TimeStampedModel):
    """Money moved between the church's own accounts, e.g. banking the Sunday cash."""

    transfer_no = models.CharField(max_length=20, unique=True, blank=True, editable=False)
    date = models.DateField(default=date.today)
    from_account = models.ForeignKey(PaymentAccount, on_delete=models.PROTECT, related_name="transfers_out")
    to_account = models.ForeignKey(PaymentAccount, on_delete=models.PROTECT, related_name="transfers_in")
    amount = models.DecimalField(**MONEY, validators=POSITIVE)
    reference = models.CharField(max_length=100, blank=True, help_text="Deposit slip or transaction ID.")
    description = models.CharField(max_length=255, blank=True)
    from_cleared_on = models.DateField(null=True, blank=True, editable=False)
    to_cleared_on = models.DateField(null=True, blank=True, editable=False)
    is_reversed = models.BooleanField(default=False)
    reversal_reason = models.CharField(max_length=255, blank=True)

    objects = TransferQuerySet.as_manager()

    class Meta:
        ordering = ["-date", "-pk"]

    def __str__(self):
        return f"{self.transfer_no} {self.from_account} → {self.to_account} {self.amount}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.transfer_no:
            self.transfer_no = f"TR{self.date:%y}-{self.pk:06d}"
            Transfer.objects.filter(pk=self.pk).update(transfer_no=self.transfer_no)


class Reconciliation(TimeStampedModel):
    """A bank or MoMo statement checked against the books."""

    account = models.ForeignKey(PaymentAccount, on_delete=models.PROTECT, related_name="reconciliations")
    statement_date = models.DateField()
    statement_balance = models.DecimalField(**MONEY)
    cleared_balance = models.DecimalField(**MONEY, help_text="Balance of the items ticked as on the statement.")
    book_balance = models.DecimalField(**MONEY, help_text="Balance in the books on the statement date.")
    items_cleared = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-statement_date", "-pk"]

    def __str__(self):
        return f"{self.account} at {self.statement_date:%d %b %Y}"

    @property
    def difference(self):
        return self.statement_balance - self.cleared_balance

    @property
    def outstanding(self):
        """Items in the books not yet on the statement (cheques not presented, deposits in transit)."""
        return self.book_balance - self.cleared_balance


def financial_year(year, start_month=None):
    """(start, end) dates of the financial year that starts in `year`."""
    from apps.core.models import ChurchSettings

    start_month = start_month or ChurchSettings.load().financial_year_start_month
    return date(year, start_month, 1), date(year + 1, start_month, 1) - timedelta(days=1)


class Budget(TimeStampedModel):
    """The yearly budget: expected income per type and planned spending per category."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"

    year = models.PositiveIntegerField(unique=True, help_text="The year the financial year starts in.")
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-year"]
        permissions = [("approve_budget", "Can approve the yearly budget")]

    def __str__(self):
        start, end = self.period
        return f"Budget {start.year}" if start.year == end.year else f"Budget {start.year}/{end.year % 100:02d}"

    def get_absolute_url(self):
        return reverse("finance:budget_detail", args=[self.pk])

    @property
    def period(self):
        return financial_year(self.year)

    def total(self, kind):
        return self.lines.filter(kind=kind).aggregate(s=Sum("amount"))["s"] or Decimal("0")


class BudgetLine(TimeStampedModel):
    class Kind(models.TextChoices):
        INCOME = "income", "Income"
        EXPENSE = "expense", "Expenditure"

    budget = models.ForeignKey(Budget, on_delete=models.CASCADE, related_name="lines")
    kind = models.CharField(max_length=7, choices=Kind.choices)
    income_type = models.ForeignKey(IncomeType, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    category = models.ForeignKey(
        ExpenseCategory, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
        verbose_name="Expense category",
    )
    amount = models.DecimalField(**MONEY, default=Decimal("0"))

    class Meta:
        ordering = ["kind", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["budget", "income_type"], name="budget_unique_income_type"),
            models.UniqueConstraint(fields=["budget", "category"], name="budget_unique_category"),
        ]

    def __str__(self):
        return str(self.income_type or self.category)
