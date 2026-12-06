from datetime import date
from decimal import Decimal

from django.db import models
from django.db.models import Sum
from django.urls import reverse

from apps.core.models import TimeStampedModel
from apps.finance.models import MONEY
from apps.members.models import Member


class Category(TimeStampedModel):
    name = models.CharField(max_length=100, unique=True)
    useful_life_years = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Typical life for depreciation, e.g. 5 for instruments, 8 for vehicles."
    )

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Asset(TimeStampedModel):
    """Church property: chairs, instruments, sound equipment, vehicles, buildings..."""

    class Condition(models.TextChoices):
        GOOD = "good", "Good"
        FAIR = "fair", "Fair"
        POOR = "poor", "Needs repair"

    class Status(models.TextChoices):
        IN_USE = "in_use", "In use"
        REPAIR = "repair", "Being repaired"
        STORED = "stored", "In storage"
        LENT = "lent", "Lent out"
        DISPOSED = "disposed", "Sold or disposed"
        LOST = "lost", "Lost or stolen"

    tag_no = models.CharField("Tag number", max_length=20, unique=True, blank=True, editable=False)
    name = models.CharField(max_length=150)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="assets")
    quantity = models.PositiveIntegerField(default=1, help_text="For sets of identical items, e.g. 200 plastic chairs.")
    location = models.ForeignKey(
        "events.Facility", null=True, blank=True, on_delete=models.SET_NULL, related_name="assets"
    )
    location_note = models.CharField("Where exactly", max_length=150, blank=True)
    serial_number = models.CharField(max_length=100, blank=True)
    supplier = models.CharField(max_length=150, blank=True)
    purchase_date = models.DateField(null=True, blank=True)
    cost = models.DecimalField("Total cost", **MONEY, default=Decimal("0"))
    funded_by = models.CharField(max_length=150, blank=True, help_text="e.g. Building Fund, donated by the Mensah family")
    warranty_until = models.DateField(null=True, blank=True)
    condition = models.CharField(max_length=5, choices=Condition.choices, default=Condition.GOOD)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.IN_USE)
    custodian = models.ForeignKey(
        Member, null=True, blank=True, on_delete=models.SET_NULL, related_name="assets_in_care",
        help_text="Who looks after it or has it.",
    )
    photo = models.ImageField(upload_to="assets/", blank=True)
    notes = models.TextField(blank=True)
    disposed_on = models.DateField(null=True, blank=True)
    disposal_note = models.CharField(max_length=255, blank=True, help_text="How it left and for how much.")

    class Meta:
        ordering = ["tag_no"]

    def __str__(self):
        return f"{self.tag_no} {self.name}"

    def get_absolute_url(self):
        return reverse("assets:asset_detail", args=[self.pk])

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.tag_no:
            self.tag_no = f"AST-{self.pk:05d}"
            Asset.objects.filter(pk=self.pk).update(tag_no=self.tag_no)

    @property
    def is_held(self):
        return self.status not in (self.Status.DISPOSED, self.Status.LOST)

    def book_value(self, on=None):
        """Straight-line depreciation over the category's useful life; cost if no life is set."""
        life = self.category.useful_life_years
        if not life or not self.purchase_date or not self.is_held:
            return self.cost if self.is_held else Decimal("0")
        on = on or date.today()
        months = max((on.year - self.purchase_date.year) * 12 + on.month - self.purchase_date.month, 0)
        remaining = max(Decimal("1") - Decimal(months) / Decimal(life * 12), Decimal("0"))
        return (self.cost * remaining).quantize(Decimal("0.01"))

    @property
    def maintenance_cost(self):
        return self.maintenance.aggregate(s=Sum("cost"))["s"] or Decimal("0")

    @property
    def warranty_active(self):
        return bool(self.warranty_until and self.warranty_until >= date.today())


class Maintenance(TimeStampedModel):
    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="maintenance")
    date = models.DateField(default=date.today)
    description = models.CharField(max_length=255)
    done_by = models.CharField(max_length=150, blank=True)
    cost = models.DecimalField(**MONEY, default=Decimal("0"))
    expense = models.ForeignKey(
        "finance.Expense", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="The payment voucher, if it was paid through the church.",
    )
    next_due = models.DateField("Next service due", null=True, blank=True)

    class Meta:
        ordering = ["-date"]
        verbose_name_plural = "maintenance"

    def __str__(self):
        return f"{self.asset}: {self.description}"
