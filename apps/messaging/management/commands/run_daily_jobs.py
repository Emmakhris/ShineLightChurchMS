"""Daily jobs. Schedule once a day, e.g. 7am with cron or Windows Task Scheduler:
    python manage.py run_daily_jobs

Safe to run more than once a day: each message goes out only once.
"""
from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.core.models import ChurchSettings
from apps.members.models import Member
from apps.messaging.backends import normalise_phone
from apps.messaging.models import Message
from apps.messaging.services import Target, send_sms, sms_targets

ROSTER_DAYS_AHEAD = 2


class Command(BaseCommand):
    help = "Send birthday greetings and roster reminders."

    def handle(self, *args, **options):
        s = ChurchSettings.load()
        self.birthdays(s)
        self.roster_reminders(s)

    def birthdays(self, s):
        today = date.today()
        if not s.birthday_greetings:
            self.stdout.write("Birthday SMS is switched off in Church settings.")
            return
        if Message.objects.filter(kind=Message.Kind.BIRTHDAY, created_at__date=today).exists():
            self.stdout.write("Birthday greetings were already sent today.")
            return
        members = Member.objects.active().filter(date_of_birth__month=today.month, date_of_birth__day=today.day)
        targets = sms_targets(members)
        if not targets:
            self.stdout.write("No birthdays today.")
            return
        msg = send_sms(targets, s.birthday_message, kind=Message.Kind.BIRTHDAY, audience=f"Birthdays {today:%d %b %Y}")
        self.stdout.write(self.style.SUCCESS(f"Birthday greetings: {msg.sent_count} sent, {msg.failed_count} failed."))

    def roster_reminders(self, s):
        from apps.rosters.models import Duty

        if not s.roster_reminders:
            self.stdout.write("Roster reminders are switched off in Church settings.")
            return
        day = date.today() + timedelta(days=ROSTER_DAYS_AHEAD)
        duties = Duty.objects.filter(service__date__lte=day, service__date__gte=date.today(), reminded_at=None) \
            .exclude(status=Duty.Status.DECLINED).select_related("member", "position__team", "service")
        targets, sent_ids = [], []
        for d in duties:
            if not (d.member.sms_opt_in and normalise_phone(d.member.phone)):
                continue
            targets.append(Target(name=d.member.full_name, to=normalise_phone(d.member.phone), member=d.member, context={
                "position": d.position.name, "team": d.position.team.name, "service": d.service.name,
                "date": d.service.date.strftime("%a %d %b") + (f" {d.service.time:%H:%M}" if d.service.time else ""),
            }))
            sent_ids.append(d.pk)
        if not targets:
            self.stdout.write("No roster reminders to send.")
            return
        msg = send_sms(targets, s.roster_message, kind=Message.Kind.REMINDER, audience=f"Roster reminders {day:%d %b %Y}")
        Duty.objects.filter(pk__in=sent_ids).update(reminded_at=timezone.now())
        self.stdout.write(self.style.SUCCESS(f"Roster reminders: {msg.sent_count} sent, {msg.failed_count} failed."))
