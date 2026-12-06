from datetime import date

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.urls import reverse

from apps.core.models import TimeStampedModel
from apps.members.models import Member

CONFIDENTIAL_PERM = "pastoral.view_confidential"


class CareQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Confidential records: only pastors with the permission, the author and the person assigned."""
        if user.is_superuser or user.has_perm(CONFIDENTIAL_PERM):
            return self
        return self.filter(Q(is_confidential=False) | Q(created_by=user) | Q(assigned_to=user))


class CareRecord(TimeStampedModel):
    """A pastoral contact: counselling, a hospital or home visit, bereavement support..."""

    class Kind(models.TextChoices):
        COUNSELLING = "counselling", "Counselling"
        HOSPITAL = "hospital", "Hospital visit"
        HOME = "home", "Home visit"
        BEREAVEMENT = "bereavement", "Bereavement support"
        MARRIAGE = "marriage", "Marriage or family"
        PRAYER = "prayer", "Prayer and ministry"
        NEW_CONVERT = "new_convert", "New convert care"
        PHONE = "phone", "Phone call"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        OPEN = "open", "Ongoing"
        CLOSED = "closed", "Closed"

    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="care_records")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    date = models.DateField(default=date.today)
    summary = models.CharField(max_length=200, help_text="One line, e.g. “Visited at Korle Bu after surgery”.")
    notes = models.TextField(blank=True)
    is_confidential = models.BooleanField(
        default=True, help_text="Only pastors, the author and the person assigned can read confidential records."
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="care_assignments",
        help_text="Who follows up.",
    )
    follow_up_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=6, choices=Status.choices, default=Status.OPEN)

    objects = CareQuerySet.as_manager()

    class Meta:
        ordering = ["-date", "-pk"]
        permissions = [("view_confidential", "Can read confidential pastoral records and private prayer requests")]

    def __str__(self):
        return f"{self.get_kind_display()}: {self.member}"

    def get_absolute_url(self):
        return reverse("pastoral:care_detail", args=[self.pk])

    @property
    def is_due(self):
        return self.status == self.Status.OPEN and self.follow_up_date and self.follow_up_date <= date.today()


class PrayerQuerySet(models.QuerySet):
    def visible_to(self, user):
        if user.is_superuser or user.has_perm(CONFIDENTIAL_PERM):
            return self
        return self.filter(is_private=False)


class PrayerRequest(TimeStampedModel):
    class Status(models.TextChoices):
        NEW = "new", "New"
        PRAYING = "praying", "Praying"
        ANSWERED = "answered", "Answered"
        CLOSED = "closed", "Closed"

    member = models.ForeignKey(Member, null=True, blank=True, on_delete=models.CASCADE, related_name="prayer_requests")
    name = models.CharField(max_length=150, blank=True, help_text="For people who are not members.")
    phone = models.CharField(max_length=30, blank=True)
    request = models.TextField()
    is_private = models.BooleanField(
        "Pastors only", default=False, help_text="Ticked: only the pastors see it, not the prayer team."
    )
    wants_contact = models.BooleanField("Would like a call or visit", default=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW)
    response = models.TextField("Pastoral response", blank=True, help_text="Shown to the member in their portal.")
    from_portal = models.BooleanField(default=False, editable=False)

    objects = PrayerQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Prayer request from {self.person}"

    def get_absolute_url(self):
        return reverse("pastoral:prayer_detail", args=[self.pk])

    @property
    def person(self):
        return self.member.full_name if self.member_id else (self.name or "Anonymous")
