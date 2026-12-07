"""Daily jobs. Schedule once a day, e.g. 7am with cron or Windows Task Scheduler:
    python manage.py run_daily_jobs
"""
from datetime import date

from django.core.management.base import BaseCommand

from apps.core.models import ChurchSettings
from apps.members.models import Member
from apps.messaging.models import Message
from apps.messaging.services import send_sms, sms_targets


class Command(BaseCommand):
    help = "Send birthday greetings and other daily messages."

    def handle(self, *args, **options):
        s = ChurchSettings.load()
        today = date.today()
        if not s.birthday_greetings:
            self.stdout.write("Birthday SMS is switched off in Church settings.")
            return
        already = Message.objects.filter(kind=Message.Kind.BIRTHDAY, created_at__date=today).exists()
        if already:
            self.stdout.write("Birthday greetings were already sent today.")
            return
        members = Member.objects.active().filter(date_of_birth__month=today.month, date_of_birth__day=today.day)
        targets = sms_targets(members)
        if not targets:
            self.stdout.write("No birthdays today.")
            return
        msg = send_sms(targets, s.birthday_message, kind=Message.Kind.BIRTHDAY, audience=f"Birthdays {today:%d %b %Y}")
        self.stdout.write(self.style.SUCCESS(f"Birthday greetings: {msg.sent_count} sent, {msg.failed_count} failed."))
