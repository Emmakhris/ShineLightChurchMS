from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """A person who can sign in: staff, leaders and (later) members."""

    phone = models.CharField(max_length=30, blank=True)
    branch = models.ForeignKey("core.Branch", null=True, blank=True, on_delete=models.SET_NULL)
    member = models.OneToOneField(
        "members.Member", null=True, blank=True, on_delete=models.SET_NULL, related_name="user_account"
    )
    must_change_password = models.BooleanField(
        default=False, help_text="Asks the user to choose a new password at their next sign-in."
    )

    class Meta:
        ordering = ["first_name", "last_name", "username"]
        permissions = [
            ("scope_to_own_groups", "Limited to the groups the user leads"),
            ("invite_portal_user", "Can give members access to the member portal"),
        ]

    def __str__(self):
        return self.get_full_name() or self.username

    @property
    def role_names(self):
        if self.is_superuser:
            return ["Super admin"]
        return [g.name for g in self.groups.all()]

    def led_group_ids(self):
        """Ids of church groups this user currently leads (for group-leader scoping)."""
        if not self.member_id:
            return []
        return list(
            self.member.leadership_assignments.current().exclude(group=None).values_list("group_id", flat=True)
        )

    @property
    def is_portal_only(self):
        """A member who signs in to the member portal and has no staff role."""
        return bool(self.member_id) and not self.is_superuser and not self.groups.exists()
