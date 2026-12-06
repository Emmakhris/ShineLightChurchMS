from decimal import Decimal

from django.conf import settings
from django.db import models


class Branch(models.Model):
    """A church branch. The church starts with one; records are branch-ready."""

    name = models.CharField(max_length=150, unique=True)
    location = models.CharField(max_length=200, blank=True)
    is_head_office = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_head_office", "name"]
        verbose_name_plural = "branches"

    def __str__(self):
        return self.name

    @classmethod
    def default(cls):
        branch = cls.objects.filter(is_head_office=True).first() or cls.objects.first()
        if branch is None:
            branch = cls.objects.create(name="Main Branch", is_head_office=True)
        return branch


def default_branch_id():
    return Branch.default().pk


class TimeStampedModel(models.Model):
    """Common fields for every church record: branch, who created it and when."""

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, default=default_branch_id, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+", editable=False
    )

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.created_by_id is None and self._state.adding:
            from .middleware import get_current_user

            user = get_current_user()
            if user is not None and user.is_authenticated:
                self.created_by = user
        super().save(*args, **kwargs)


class ChurchSettings(models.Model):
    """Single row of church-wide settings that admins can change without code."""

    church_name = models.CharField(max_length=200, default="ShineLight Church")
    short_name = models.CharField(max_length=60, default="ShineLight")
    logo = models.ImageField(upload_to="branding/", blank=True)
    currency_code = models.CharField(max_length=3, default="GHS")
    currency_symbol = models.CharField(max_length=5, default="GH₵")
    financial_year_start_month = models.PositiveSmallIntegerField(default=1)
    children_max_age = models.PositiveSmallIntegerField(
        default=12, help_text="Members up to this age (inclusive) are Children."
    )
    youth_max_age = models.PositiveSmallIntegerField(
        default=35, help_text="Members older than children and up to this age are Youth."
    )
    expense_approval_limit = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("1000.00"),
        help_text="Expenses above this amount also need the head pastor's approval.",
    )
    welfare_monthly_due = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    welfare_max_arrears_months = models.PositiveSmallIntegerField(
        default=3, help_text="Members more months behind than this cannot claim welfare benefits."
    )
    sms_sender_id = models.CharField(
        "SMS sender ID", max_length=11, default="ShineLight", help_text="Up to 11 letters, registered with your SMS provider."
    )
    send_giving_receipts = models.BooleanField(
        "Send SMS receipts", default=False, help_text="Text members a thank-you receipt when their tithe, welfare dues or contribution is recorded."
    )
    birthday_greetings = models.BooleanField(
        "Send birthday SMS", default=False, help_text="Text members on their birthday (runs with the daily jobs)."
    )
    birthday_message = models.TextField(
        default="Happy birthday {first_name}! The {church} family celebrates you today. May God bless you abundantly."
    )
    roster_reminders = models.BooleanField(
        "Send roster reminders", default=False,
        help_text="Text people two days before they serve (runs with the daily jobs).",
    )
    roster_message = models.TextField(
        default="Dear {first_name}, reminder: you are serving as {position} ({team}) at {service} on {date}. "
                "Reply in the member portal if you can't make it. {church}"
    )
    receipt_message = models.TextField(
        default="Dear {first_name}, we have received your {type} of {amount} ({receipt}). Thank you and God bless you. {church}"
    )
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=255, blank=True)
    privacy_notice = models.TextField(
        default=(
            "We collect your personal details to keep church membership, pastoral care, attendance and "
            "giving records. Your data is kept securely, used only by authorised church officers, and never "
            "sold or shared for marketing. You may ask to see or correct your data at any time "
            "(Data Protection Act, 2012, Act 843)."
        )
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "church settings"
        verbose_name_plural = "church settings"

    def __str__(self):
        return self.church_name

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class AuditLog(models.Model):
    """Who created, changed or removed what, and when."""

    ACTIONS = [("create", "Created"), ("update", "Updated"), ("delete", "Deleted"), ("action", "Action")]

    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=10, choices=ACTIONS)
    model = models.CharField(max_length=100)
    object_id = models.CharField(max_length=64)
    object_repr = models.CharField(max_length=255)
    changes = models.JSONField(default=dict, blank=True)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-timestamp"]
        permissions = [("view_audit_trail", "Can view the audit trail")]

    def __str__(self):
        return f"{self.timestamp:%Y-%m-%d %H:%M} {self.user} {self.action} {self.model} {self.object_repr}"
