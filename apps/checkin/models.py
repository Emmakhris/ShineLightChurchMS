import secrets
from datetime import date

from django.conf import settings
from django.db import models
from django.urls import reverse

from apps.attendance.models import Meeting
from apps.core.models import TimeStampedModel
from apps.members.models import Member

# No look-alike characters (0/O, 1/I/L), so codes are easy to read off a tag.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


class ChildProfile(TimeStampedModel):
    """Safety details shown at the check-in desk and printed on the child's label."""

    member = models.OneToOneField(Member, on_delete=models.CASCADE, related_name="child_profile")
    allergies = models.CharField(max_length=255, blank=True, help_text="Printed on the label, e.g. peanuts.")
    medical_notes = models.TextField(blank=True, help_text="Asthma, medicines, special needs.")
    authorised_pickups = models.TextField(
        blank=True, help_text="Who may collect the child besides the parents, with phone numbers."
    )
    photo_consent = models.BooleanField("Parents allow photos of this child", default=False)

    def __str__(self):
        return f"Check-in details for {self.member}"


class Session(TimeStampedModel):
    """One children's church session, e.g. Sunday First Service."""

    name = models.CharField(max_length=100, default="Children's Church")
    date = models.DateField(default=date.today)
    meeting = models.ForeignKey(
        Meeting, null=True, blank=True, on_delete=models.SET_NULL, related_name="checkin_sessions",
        help_text="Link to a service to mark checked-in children present in its attendance.",
    )
    is_open = models.BooleanField(default=True)

    class Meta:
        ordering = ["-date", "-pk"]

    def __str__(self):
        return f"{self.name}, {self.date:%a %d %b %Y}"

    def get_absolute_url(self):
        return reverse("checkin:session", args=[self.pk])

    def new_code(self):
        taken = set(self.checkins.filter(checked_out_at=None).values_list("code", flat=True))
        while True:
            code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(4))
            if code not in taken:
                return code


class CheckIn(TimeStampedModel):
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="checkins")
    child = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="checkins")
    code = models.CharField(max_length=6, help_text="Matches the tag the parent keeps.")
    dropped_off_by = models.CharField(max_length=150)
    guardian_phone = models.CharField(max_length=30, blank=True)
    checked_in_at = models.DateTimeField(auto_now_add=True)
    checked_out_at = models.DateTimeField(null=True, blank=True)
    collected_by = models.CharField(max_length=150, blank=True)
    checked_out_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["child__first_name", "child__last_name"]
        constraints = [models.UniqueConstraint(fields=["session", "child"], name="one_checkin_per_session")]

    def __str__(self):
        return f"{self.child} ({self.code})"

    @property
    def is_in(self):
        return self.checked_out_at is None

    @property
    def profile(self):
        return getattr(self.child, "child_profile", None)
