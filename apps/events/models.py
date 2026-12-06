from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone

from apps.core.models import TimeStampedModel
from apps.members.models import Group, Member


class Facility(TimeStampedModel):
    """A room or place that can be booked: main auditorium, youth hall, church bus..."""

    name = models.CharField(max_length=100, unique=True)
    capacity = models.PositiveIntegerField(null=True, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "facilities"

    def __str__(self):
        return self.name


class EventQuerySet(models.QuerySet):
    def upcoming(self):
        return self.filter(end__gte=timezone.now(), status=Event.Status.SCHEDULED).order_by("start")

    def overlapping(self, start, end):
        return self.filter(start__lt=end, end__gt=start, status=Event.Status.SCHEDULED)


class Event(TimeStampedModel):
    class Category(models.TextChoices):
        SERVICE = "service", "Church service"
        MEETING = "meeting", "Meeting"
        PROGRAMME = "programme", "Programme or convention"
        FELLOWSHIP = "fellowship", "Fellowship or group activity"
        OUTREACH = "outreach", "Outreach"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        CANCELLED = "cancelled", "Cancelled"

    title = models.CharField(max_length=150)
    category = models.CharField(max_length=12, choices=Category.choices, default=Category.MEETING)
    description = models.TextField(blank=True)
    start = models.DateTimeField()
    end = models.DateTimeField()
    location = models.CharField(max_length=150, blank=True, help_text="Where, if not one of the church's facilities.")
    facility = models.ForeignKey(
        Facility, null=True, blank=True, on_delete=models.PROTECT, related_name="bookings",
        help_text="Booking a facility stops two events using it at the same time.",
    )
    group = models.ForeignKey(Group, null=True, blank=True, on_delete=models.SET_NULL, related_name="events",
                              help_text="The group organising it, if any.")
    programme = models.ForeignKey("finance.Programme", null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="events", help_text="Link to a programme to track its budget.")
    is_public = models.BooleanField("Show to members", default=True,
                                    help_text="Shown in the member portal's event list.")
    registration_required = models.BooleanField(default=False, help_text="Members sign up in the portal.")
    capacity = models.PositiveIntegerField(null=True, blank=True, help_text="Maximum registrations, if limited.")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SCHEDULED)
    series = models.CharField(max_length=32, blank=True, editable=False, help_text="Shared by repeating events.")

    objects = EventQuerySet.as_manager()

    class Meta:
        ordering = ["start"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("events:event_detail", args=[self.pk])

    @property
    def place(self):
        return str(self.facility or self.location or "")

    @property
    def registered(self):
        return self.registrations.count()

    @property
    def is_full(self):
        return bool(self.capacity) and self.registered >= self.capacity

    def clean(self):
        if self.start and self.end and self.end <= self.start:
            raise ValidationError({"end": "The end must be after the start."})
        if self.facility_id and self.start and self.end and self.status == self.Status.SCHEDULED:
            clash = Event.objects.overlapping(self.start, self.end).filter(facility=self.facility).exclude(pk=self.pk).first()
            if clash:
                raise ValidationError({
                    "facility": f"{self.facility} is already booked for “{clash}” "
                                f"({timezone.localtime(clash.start):%a %d %b %H:%M}–{timezone.localtime(clash.end):%H:%M})."
                })


class EventRegistration(TimeStampedModel):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="registrations")
    member = models.ForeignKey(Member, null=True, blank=True, on_delete=models.CASCADE, related_name="event_registrations")
    name = models.CharField(max_length=150, blank=True, help_text="For guests who are not members.")
    phone = models.CharField(max_length=30, blank=True)
    guests = models.PositiveSmallIntegerField(default=0, help_text="People coming with them.")

    class Meta:
        ordering = ["created_at"]
        constraints = [models.UniqueConstraint(fields=["event", "member"], name="one_registration_per_member")]

    def __str__(self):
        return f"{self.member or self.name} – {self.event}"
