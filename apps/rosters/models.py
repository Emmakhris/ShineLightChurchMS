from datetime import date

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.urls import reverse

from apps.core.models import TimeStampedModel
from apps.members.models import Group, Member


class Team(TimeStampedModel):
    """A serving team with a rota: ushers, choir, media, Sunday school teachers..."""

    name = models.CharField(max_length=100, unique=True)
    group = models.ForeignKey(
        Group, null=True, blank=True, on_delete=models.SET_NULL, related_name="teams",
        help_text="Members of this church group can be rostered. Leave empty to add members by hand.",
    )
    extra_members = models.ManyToManyField(Member, blank=True, related_name="+", verbose_name="Other members who serve")
    leader = models.ForeignKey(Member, null=True, blank=True, on_delete=models.SET_NULL, related_name="teams_led")
    description = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("rosters:team_detail", args=[self.pk])

    def volunteers(self):
        ids = set(self.extra_members.values_list("pk", flat=True))
        if self.group_id:
            ids |= set(self.group.members.values_list("pk", flat=True))
        return Member.objects.active().filter(pk__in=ids).order_by("first_name", "last_name")


class Position(TimeStampedModel):
    """A job on a team for each service, with how many people it needs: Door (2), Offering (4)..."""

    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="positions")
    name = models.CharField(max_length=100)
    needed = models.PositiveSmallIntegerField(default=1)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["team", "order", "name"]
        unique_together = [("team", "name")]

    def __str__(self):
        return f"{self.team}: {self.name}"


class Service(TimeStampedModel):
    """A date and time people serve at, e.g. Sunday 6 Dec, First Service."""

    date = models.DateField()
    name = models.CharField(max_length=100, default="Sunday Service")
    time = models.TimeField(null=True, blank=True)

    class Meta:
        ordering = ["date", "time", "name"]
        unique_together = [("date", "name")]

    def __str__(self):
        return f"{self.name}, {self.date:%a %d %b %Y}"


class Duty(TimeStampedModel):
    class Status(models.TextChoices):
        ASSIGNED = "assigned", "Assigned"
        CONFIRMED = "confirmed", "Confirmed"
        DECLINED = "declined", "Can't make it"

    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name="duties")
    position = models.ForeignKey(Position, on_delete=models.CASCADE, related_name="duties")
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="duties")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ASSIGNED)
    note = models.CharField(max_length=255, blank=True)
    reminded_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        ordering = ["service", "position"]
        constraints = [
            models.UniqueConstraint(fields=["service", "position", "member"], name="one_duty_per_position"),
        ]
        verbose_name_plural = "duties"

    def __str__(self):
        return f"{self.member} – {self.position.name} – {self.service}"

    def clean(self):
        if self.member_id and self.service_id:
            clash = Duty.objects.filter(service=self.service, member=self.member).exclude(pk=self.pk).exclude(
                status=self.Status.DECLINED).select_related("position").first()
            if clash:
                raise ValidationError(f"{self.member} is already serving as {clash.position} at this service.")
            if Unavailability.objects.covering(self.service.date).filter(member=self.member).exists():
                raise ValidationError(f"{self.member} said they are away on {self.service.date:%d %b}.")


class UnavailabilityQuerySet(models.QuerySet):
    def covering(self, day):
        return self.filter(start__lte=day, end__gte=day)


class Unavailability(TimeStampedModel):
    """Dates a member can't serve (travel, exams...). The auto-fill skips them."""

    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="unavailable")
    start = models.DateField()
    end = models.DateField()
    reason = models.CharField(max_length=150, blank=True)

    objects = UnavailabilityQuerySet.as_manager()

    class Meta:
        ordering = ["start"]
        verbose_name_plural = "unavailability"

    def __str__(self):
        return f"{self.member} away {self.start:%d %b} – {self.end:%d %b}"

    def clean(self):
        if self.start and self.end and self.end < self.start:
            raise ValidationError({"end": "The end date must be on or after the start date."})
