"""Giving members a login for the member portal."""
import secrets
import string

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from .models import User

# No 0/O or 1/l/I, so a password read out over the phone is not mistyped.
ALPHABET = "".join(c for c in string.ascii_letters + string.digits if c not in "0O1lI")


def temporary_password(length=10):
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


@transaction.atomic
def give_portal_access(member, by_user):
    """Creates (or resets) the member's portal login. Returns (user, temporary password)."""
    if not by_user.has_perm("accounts.invite_portal_user"):
        raise PermissionDenied("You are not allowed to give portal access.")
    if not member.consent_given:
        raise ValidationError("Record the member's consent before giving them a login (Data Protection Act).")
    password = temporary_password()
    user = getattr(member, "user_account", None)
    if user is None:
        username = member.member_no.lower()
        if User.objects.filter(username=username).exists():
            raise ValidationError(f"The username {username} is already taken.")
        user = User(username=username, member=member)
    elif not user.is_portal_only:
        raise ValidationError("This member already has a staff login. Reset it under Users and roles.")
    user.first_name, user.last_name = member.first_name, member.last_name
    user.email, user.phone = member.email, member.phone
    user.is_active = True
    user.must_change_password = True
    user.set_password(password)
    user.save()
    return user, password


def revoke_portal_access(member, by_user):
    if not by_user.has_perm("accounts.invite_portal_user"):
        raise PermissionDenied("You are not allowed to change portal access.")
    user = getattr(member, "user_account", None)
    if user is None or not user.is_portal_only:
        raise ValidationError("This member has no portal login.")
    user.is_active = False
    user.save(update_fields=["is_active"])
    return user
