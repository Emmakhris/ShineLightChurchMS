"""Writes an AuditLog row whenever a tracked church record is created, changed or deleted."""
import hashlib
from decimal import Decimal

from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .middleware import get_current_user

TRACKED_APPS = {
    "members", "attendance", "finance", "accounts", "core", "welfare", "projects", "giving", "events", "pastoral", "rosters", "checkin", "assets",
}
SKIP_MODELS = {"AuditLog", "Session"}
SKIP_FIELDS = {"updated_at", "created_at", "password", "last_login"}
# Confidential text: the audit trail records that it changed, never what it says.
MASKED_FIELDS = {
    "pastoral.CareRecord": {"summary", "notes"},
    "pastoral.PrayerRequest": {"request", "response"},
    "giving.OnlinePayment": {"raw"},
}


def _tracked(sender):
    return sender._meta.app_label in TRACKED_APPS and sender.__name__ not in SKIP_MODELS


def _value(v):
    if isinstance(v, Decimal):
        return str(v)
    if v is None or isinstance(v, (int, float, bool, str)):
        return v
    return str(v)


def _snapshot(instance):
    data = {}
    masked = MASKED_FIELDS.get(f"{instance._meta.app_label}.{instance.__class__.__name__}", set())
    for field in instance._meta.concrete_fields:
        if field.name in SKIP_FIELDS:
            continue
        value = getattr(instance, field.attname)
        if field.name in masked:
            digest = hashlib.sha256(str(value).encode()).hexdigest()[:8]
            data[field.name] = f"(confidential, {digest})" if value else ""
        else:
            data[field.name] = _value(value)
    return data


def _user():
    user = get_current_user()
    return user if user is not None and user.is_authenticated else None


def log(action, instance, changes=None, note=""):
    from .models import AuditLog

    AuditLog.objects.create(
        user=_user(),
        action=action,
        model=f"{instance._meta.app_label}.{instance.__class__.__name__}",
        object_id=str(instance.pk),
        object_repr=str(instance)[:255],
        changes=changes or {},
        note=note[:255],
    )


@receiver(pre_save)
def _remember_old(sender, instance, **kwargs):
    if not _tracked(sender) or instance.pk is None:
        return
    try:
        old = sender.objects.get(pk=instance.pk)
    except sender.DoesNotExist:
        return
    instance._audit_old = _snapshot(old)


@receiver(post_save)
def _log_save(sender, instance, created, raw=False, **kwargs):
    if raw or not _tracked(sender):
        return
    new = _snapshot(instance)
    if created:
        log("create", instance, new)
        return
    old = getattr(instance, "_audit_old", {})
    diff = {k: [old.get(k), v] for k, v in new.items() if old.get(k) != v}
    if diff:
        log("update", instance, diff)


@receiver(post_delete)
def _log_delete(sender, instance, **kwargs):
    if _tracked(sender):
        log("delete", instance, _snapshot(instance))
