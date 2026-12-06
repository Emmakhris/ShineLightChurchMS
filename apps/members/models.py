from datetime import date

from django.db import models
from django.db.models import Q
from django.urls import reverse

from apps.core.models import ChurchSettings, TimeStampedModel


class Household(TimeStampedModel):
    name = models.CharField(max_length=150, help_text="e.g. The Mensah Family")
    address = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=30, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("members:household_detail", args=[self.pk])


class MemberQuerySet(models.QuerySet):
    def active(self):
        return self.exclude(status__in=[Member.Status.DECEASED, Member.Status.TRANSFERRED, Member.Status.INACTIVE])

    def age_group(self, key, today=None):
        """Filter by Children / Youth / Adults using the ages in church settings."""
        today = today or date.today()
        s = ChurchSettings.load()

        def born_after(years):  # people younger than or equal to `years`
            return _years_ago(today, years + 1)

        children_cut = born_after(s.children_max_age)
        youth_cut = born_after(s.youth_max_age)
        if key == "children":
            return self.filter(date_of_birth__gt=children_cut)
        if key == "youth":
            return self.filter(date_of_birth__gt=youth_cut, date_of_birth__lte=children_cut)
        if key == "adults":
            return self.filter(date_of_birth__lte=youth_cut)
        if key == "unknown":
            return self.filter(date_of_birth__isnull=True)
        return self


def _years_ago(today, years):
    try:
        return today.replace(year=today.year - years)
    except ValueError:  # 29 February
        return today.replace(year=today.year - years, day=28)


class Member(TimeStampedModel):
    class Gender(models.TextChoices):
        MALE = "M", "Male"
        FEMALE = "F", "Female"

    class Status(models.TextChoices):
        VISITOR = "visitor", "Visitor"
        NEW_CONVERT = "new_convert", "New convert"
        MEMBER = "member", "Member"
        INACTIVE = "inactive", "Inactive"
        TRANSFERRED = "transferred", "Transferred"
        DECEASED = "deceased", "Deceased"

    class MaritalStatus(models.TextChoices):
        SINGLE = "single", "Single"
        MARRIED = "married", "Married"
        WIDOWED = "widowed", "Widowed"
        DIVORCED = "divorced", "Divorced"
        SEPARATED = "separated", "Separated"

    class HouseholdRole(models.TextChoices):
        HEAD = "head", "Head"
        SPOUSE = "spouse", "Spouse"
        CHILD = "child", "Child"
        RELATIVE = "relative", "Relative"
        OTHER = "other", "Other"

    member_no = models.CharField("Member ID", max_length=20, unique=True, blank=True, editable=False)
    title = models.CharField(max_length=20, blank=True, help_text="e.g. Mr, Mrs, Dr, Elder")
    first_name = models.CharField(max_length=80)
    middle_name = models.CharField(max_length=80, blank=True)
    last_name = models.CharField(max_length=80)
    gender = models.CharField(max_length=1, choices=Gender.choices)
    date_of_birth = models.DateField(null=True, blank=True)
    photo = models.ImageField(upload_to="members/", blank=True)
    phone = models.CharField(max_length=30, blank=True)
    alt_phone = models.CharField("Other phone", max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField("Residential address", max_length=255, blank=True)
    digital_address = models.CharField("GhanaPost GPS address", max_length=20, blank=True)
    hometown = models.CharField(max_length=100, blank=True)
    occupation = models.CharField(max_length=100, blank=True)
    marital_status = models.CharField(max_length=10, choices=MaritalStatus.choices, blank=True)
    household = models.ForeignKey(Household, null=True, blank=True, on_delete=models.SET_NULL, related_name="members")
    household_role = models.CharField(max_length=10, choices=HouseholdRole.choices, blank=True)
    emergency_contact_name = models.CharField(max_length=120, blank=True)
    emergency_contact_phone = models.CharField(max_length=30, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.MEMBER)
    date_joined = models.DateField(null=True, blank=True)
    baptism_date = models.DateField(null=True, blank=True)
    confirmation_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    consent_given = models.BooleanField(
        "Consents to the church keeping these details", default=False
    )
    consent_date = models.DateField(null=True, blank=True)
    sms_opt_in = models.BooleanField("Agrees to receive SMS from the church", default=True)

    objects = MemberQuerySet.as_manager()

    class Meta:
        ordering = ["last_name", "first_name"]
        permissions = [("export_member", "Can export member lists")]
        indexes = [models.Index(fields=["last_name", "first_name"]), models.Index(fields=["phone"])]

    def __str__(self):
        return self.full_name

    def get_absolute_url(self):
        return reverse("members:member_detail", args=[self.pk])

    @property
    def full_name(self):
        return " ".join(p for p in [self.first_name, self.middle_name, self.last_name] if p)

    @property
    def age(self):
        if not self.date_of_birth:
            return None
        today = date.today()
        dob = self.date_of_birth
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    @property
    def age_group(self):
        age = self.age
        if age is None:
            return "Unknown"
        s = ChurchSettings.load()
        if age <= s.children_max_age:
            return "Children"
        if age <= s.youth_max_age:
            return "Youth"
        return "Adult"

    @property
    def fellowship(self):
        """Men / Women for adults and youth, Children for children."""
        if self.age_group == "Children":
            return "Children"
        return "Men" if self.gender == self.Gender.MALE else "Women"

    def save(self, *args, **kwargs):
        if self.consent_given and not self.consent_date:
            self.consent_date = date.today()
        super().save(*args, **kwargs)
        if not self.member_no:
            self.member_no = f"SLC-{self.pk:05d}"
            Member.objects.filter(pk=self.pk).update(member_no=self.member_no)


class Group(TimeStampedModel):
    class GroupType(models.TextChoices):
        FELLOWSHIP = "fellowship", "Fellowship"
        MINISTRY = "ministry", "Ministry"
        DEPARTMENT = "department", "Department"
        CELL = "cell", "Cell / home group"
        COMMITTEE = "committee", "Committee"
        OTHER = "other", "Other"

    name = models.CharField(max_length=120, unique=True)
    group_type = models.CharField(max_length=12, choices=GroupType.choices, default=GroupType.MINISTRY)
    description = models.TextField(blank=True)
    meeting_day = models.CharField(max_length=60, blank=True, help_text="e.g. Saturdays 4pm")
    is_active = models.BooleanField(default=True)
    members = models.ManyToManyField(Member, through="GroupMembership", related_name="church_groups", blank=True)

    class Meta:
        ordering = ["group_type", "name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("members:group_detail", args=[self.pk])


class GroupMembership(TimeStampedModel):
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="group_memberships")
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="memberships")
    joined_on = models.DateField(default=date.today)

    class Meta:
        unique_together = [("member", "group")]
        ordering = ["group__name"]

    def __str__(self):
        return f"{self.member} in {self.group}"


class Position(TimeStampedModel):
    class Scope(models.TextChoices):
        CHURCH = "church", "Church-wide"
        GROUP = "group", "Within a group"

    name = models.CharField(max_length=100)
    scope = models.CharField(max_length=10, choices=Scope.choices, default=Scope.CHURCH)
    rank = models.PositiveSmallIntegerField(default=100, help_text="Lower numbers are listed first.")

    class Meta:
        ordering = ["scope", "rank", "name"]
        unique_together = [("name", "scope")]

    def __str__(self):
        return self.name


class LeadershipQuerySet(models.QuerySet):
    def current(self, on=None):
        on = on or date.today()
        return self.filter(start_date__lte=on).filter(Q(end_date__isnull=True) | Q(end_date__gte=on))


class LeadershipAssignment(TimeStampedModel):
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="leadership_assignments")
    position = models.ForeignKey(Position, on_delete=models.PROTECT, related_name="assignments")
    group = models.ForeignKey(
        Group, null=True, blank=True, on_delete=models.CASCADE, related_name="leaders",
        help_text="Leave empty for a church-wide position.",
    )
    start_date = models.DateField(default=date.today)
    end_date = models.DateField(null=True, blank=True)

    objects = LeadershipQuerySet.as_manager()

    class Meta:
        ordering = ["position__rank", "-start_date"]

    def __str__(self):
        where = f" ({self.group})" if self.group_id else ""
        return f"{self.member} – {self.position}{where}"

    @property
    def is_current(self):
        today = date.today()
        return self.start_date <= today and (self.end_date is None or self.end_date >= today)
