from datetime import date

from django.db import models
from django.urls import reverse

from apps.core.models import TimeStampedModel
from apps.members.models import Group, Member


class Meeting(TimeStampedModel):
    """A service or meeting on a given day: Sunday service, midweek, group meeting, event."""

    class MeetingType(models.TextChoices):
        SUNDAY = "sunday", "Sunday service"
        MIDWEEK = "midweek", "Midweek service"
        PRAYER = "prayer", "Prayer meeting"
        GROUP = "group", "Group meeting"
        SPECIAL = "special", "Special service / event"
        OTHER = "other", "Other"

    title = models.CharField(max_length=150, help_text="e.g. First Service, Youth Meeting")
    meeting_type = models.CharField(max_length=10, choices=MeetingType.choices, default=MeetingType.SUNDAY)
    group = models.ForeignKey(
        Group, null=True, blank=True, on_delete=models.SET_NULL, related_name="meetings",
        help_text="For a group meeting, the group whose members are marked.",
    )
    date = models.DateField(default=date.today)
    start_time = models.TimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-date", "-start_time"]

    def __str__(self):
        return f"{self.title} – {self.date:%d %b %Y}"

    def get_absolute_url(self):
        return reverse("attendance:meeting_detail", args=[self.pk])

    @property
    def present_count(self):
        return self.records.filter(present=True).count()

    @property
    def total_attendance(self):
        """Headcount total if recorded, otherwise the number of members marked present."""
        hc = getattr(self, "headcount", None)
        if hc is not None and hc.total:
            return hc.total
        return self.present_count


class HeadCount(TimeStampedModel):
    meeting = models.OneToOneField(Meeting, on_delete=models.CASCADE, related_name="headcount")
    men = models.PositiveIntegerField(default=0)
    women = models.PositiveIntegerField(default=0)
    children = models.PositiveIntegerField(default=0)
    visitors = models.PositiveIntegerField(default=0, help_text="Already included in the numbers above.")

    def __str__(self):
        return f"Headcount for {self.meeting}"

    @property
    def total(self):
        return self.men + self.women + self.children


class AttendanceRecord(TimeStampedModel):
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="records")
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="attendance_records")
    present = models.BooleanField(default=True)

    class Meta:
        unique_together = [("meeting", "member")]

    def __str__(self):
        return f"{self.member} at {self.meeting}: {'present' if self.present else 'absent'}"


class Visitor(TimeStampedModel):
    class FollowUp(models.TextChoices):
        NEW = "new", "Not contacted"
        CONTACTED = "contacted", "Contacted"
        JOINED = "joined", "Joined the church"
        NOT_INTERESTED = "not_interested", "Not interested"

    meeting = models.ForeignKey(Meeting, null=True, blank=True, on_delete=models.SET_NULL, related_name="visitors")
    name = models.CharField(max_length=150)
    gender = models.CharField(max_length=1, choices=Member.Gender.choices, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=255, blank=True)
    invited_by = models.CharField(max_length=150, blank=True)
    prayer_request = models.TextField(blank=True)
    follow_up_status = models.CharField(max_length=15, choices=FollowUp.choices, default=FollowUp.NEW)
    became_member = models.ForeignKey(Member, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name
