"""Sending SMS and email to members, one personalised message each, with a record of every send."""
import logging
from dataclasses import dataclass

from django.conf import settings
from django.core.mail import EmailMessage, get_connection

from apps.core.models import ChurchSettings

from .backends import get_backend, normalise_phone
from .models import Message, MessageRecipient

log = logging.getLogger(__name__)
SMS_BATCH = 500


@dataclass
class Target:
    name: str
    to: str
    member: object = None
    context: dict = None


class SafeDict(dict):
    def __missing__(self, key):
        return "{" + key + "}"


def render(template, target):
    church = ChurchSettings.load()
    first = target.member.first_name if target.member is not None else target.name.split(" ")[0]
    ctx = SafeDict(first_name=first, name=target.name, church=church.short_name)
    ctx.update(target.context or {})
    return template.format_map(ctx)


def sms_targets(members):
    """Members who agreed to SMS and have a usable phone number."""
    out = []
    for m in members:
        number = normalise_phone(m.phone)
        if m.sms_opt_in and number:
            out.append(Target(name=m.full_name, to=number, member=m))
    return out


def email_targets(members):
    return [Target(name=m.full_name, to=m.email, member=m) for m in members if m.email]


def send_sms(targets, body, *, kind=Message.Kind.MANUAL, audience="", user=None):
    church = ChurchSettings.load()
    message = Message.objects.create(channel=Message.Channel.SMS, kind=kind, body=body, audience=audience[:200])
    # Group identical texts so each provider call can carry many numbers.
    by_text = {}
    for t in targets:
        by_text.setdefault(render(body, t), []).append(t)
    backend = get_backend()
    rows = []
    for text, group in by_text.items():
        for i in range(0, len(group), SMS_BATCH):
            chunk = group[i:i + SMS_BATCH]
            results = {n: (ok, ref) for n, ok, ref in backend.send(church.sms_sender_id, [t.to for t in chunk], text)}
            for t in chunk:
                ok, ref = results.get(t.to, (False, "No result from provider"))
                rows.append(MessageRecipient(
                    message=message, member=t.member, name=t.name, to=t.to, text=text,
                    status=MessageRecipient.Status.SENT if ok else MessageRecipient.Status.FAILED,
                    provider_ref=ref if ok else "", error="" if ok else ref,
                ))
    MessageRecipient.objects.bulk_create(rows)
    return _finish(message, rows)


def send_email(targets, subject, body, *, kind=Message.Kind.MANUAL, audience="", user=None):
    message = Message.objects.create(channel=Message.Channel.EMAIL, kind=kind, subject=subject, body=body,
                                     audience=audience[:200])
    rows = []
    with get_connection() as conn:
        for t in targets:
            text = render(body, t)
            try:
                EmailMessage(render(subject, t), text, settings.DEFAULT_FROM_EMAIL, [t.to], connection=conn).send()
                rows.append(MessageRecipient(message=message, member=t.member, name=t.name, to=t.to, text=text,
                                             status=MessageRecipient.Status.SENT))
            except Exception as exc:  # noqa: BLE001  any mail error is recorded, not raised
                rows.append(MessageRecipient(message=message, member=t.member, name=t.name, to=t.to, text=text,
                                             status=MessageRecipient.Status.FAILED, error=str(exc)[:255]))
    MessageRecipient.objects.bulk_create(rows)
    return _finish(message, rows)


def _finish(message, rows):
    message.sent_count = sum(r.status == MessageRecipient.Status.SENT for r in rows)
    message.failed_count = len(rows) - message.sent_count
    if message.failed_count and message.sent_count:
        message.status = Message.Status.PARTLY
    elif message.failed_count:
        message.status = Message.Status.FAILED
    message.save()
    return message
