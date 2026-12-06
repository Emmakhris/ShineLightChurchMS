"""Thank-you SMS receipts when a member's giving is recorded (if switched on in Church settings)."""
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.core.models import ChurchSettings
from apps.core.templatetags.church_tags import money
from apps.finance.models import IncomeEntry


@receiver(post_save, sender=IncomeEntry)
def send_receipt(sender, instance, created, raw=False, **kwargs):
    if raw or not created or not instance.member_id:
        return
    settings = ChurchSettings.load()
    if not settings.send_giving_receipts:
        return
    entry_id = instance.pk

    def _send():
        from .models import Message
        from .services import send_sms, sms_targets

        entry = IncomeEntry.objects.select_related("member", "income_type").get(pk=entry_id)
        targets = sms_targets([entry.member])
        for t in targets:
            t.context = {"type": entry.income_type.name.lower(), "amount": money(entry.amount), "receipt": entry.receipt_no}
        if targets:
            send_sms(targets, settings.receipt_message, kind=Message.Kind.RECEIPT, audience=f"Receipt {entry.receipt_no}")

    transaction.on_commit(_send)
