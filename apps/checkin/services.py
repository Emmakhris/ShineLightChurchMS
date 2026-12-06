from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.attendance.models import AttendanceRecord

from .models import CheckIn, Session


@transaction.atomic
def check_in(session, children, *, dropped_off_by, guardian_phone=""):
    """Checks in one family's children together under one code. Returns the code."""
    session = Session.objects.select_for_update().get(pk=session.pk)
    if not session.is_open:
        raise ValidationError("This session is closed.")
    if not children:
        raise ValidationError("Choose at least one child.")
    if not dropped_off_by.strip():
        raise ValidationError("Enter the name of the person dropping off.")
    already = [c.child for c in session.checkins.filter(child__in=children, checked_out_at=None).select_related("child")]
    if already:
        raise ValidationError(f"Already checked in: {', '.join(str(c) for c in already)}.")
    code = session.new_code()
    for child in children:
        CheckIn.objects.update_or_create(
            session=session, child=child,
            defaults={"code": code, "dropped_off_by": dropped_off_by.strip(), "guardian_phone": guardian_phone,
                      "checked_out_at": None, "collected_by": "", "checked_out_by": None},
        )
        if session.meeting_id:
            AttendanceRecord.objects.update_or_create(meeting=session.meeting, member=child, defaults={"present": True})
    return code


@transaction.atomic
def check_out(session, code, checkin_ids, *, collected_by, user):
    """Releases children only to someone holding the matching code."""
    code = (code or "").strip().upper()
    waiting = CheckIn.objects.select_for_update().filter(session=session, code=code, checked_out_at=None)
    if not waiting.exists():
        raise ValidationError("No child is checked in with that code. Check the parent's tag again.")
    if not collected_by.strip():
        raise ValidationError("Enter the name of the person collecting.")
    chosen = waiting.filter(pk__in=checkin_ids) if checkin_ids else waiting
    count = chosen.update(checked_out_at=timezone.now(), collected_by=collected_by.strip()[:150], checked_out_by=user)
    if not count:
        raise ValidationError("Choose the children being collected.")
    return count
