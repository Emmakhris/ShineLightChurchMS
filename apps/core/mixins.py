from django.core.exceptions import PermissionDenied
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin


class StaffPermissionMixin(LoginRequiredMixin, PermissionRequiredMixin):
    """Signed-in users with the given permission(s) only.

    Visitors who are not signed in go to the login page; signed-in users without
    the permission see a "not allowed" page.
    """

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            raise PermissionDenied(self.get_permission_denied_message())
        return super().handle_no_permission()


def leader_group_scope(user):
    """Group ids a group leader is limited to, or None if the user sees everything."""
    if user.is_superuser or not user.has_perm("accounts.scope_to_own_groups"):
        return None
    return user.led_group_ids()
