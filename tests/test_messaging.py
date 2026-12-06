from datetime import date

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.core.models import ChurchSettings
from apps.finance.models import IncomeEntry
from apps.members.models import Group, GroupMembership
from apps.messaging import backends
from apps.messaging.backends import normalise_phone
from apps.messaging.models import Message
from apps.projects.models import Pledge, Project

from . import factories as f
from .factories import D


@override_settings(SMS_BACKEND="locmem", EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class MessagingTests(TestCase):
    def setUp(self):
        f.seed()
        backends.outbox.clear()
        self.admin = f.user("sec", "Church administrator")

    def test_phone_normalising(self):
        self.assertEqual(normalise_phone("024 123 4567"), "233241234567")
        self.assertEqual(normalise_phone("+233 24 123 4567"), "233241234567")
        self.assertEqual(normalise_phone("241234567"), "233241234567")
        self.assertIsNone(normalise_phone("12345"))
        self.assertIsNone(normalise_phone(""))

    def test_send_to_group_personalised_and_respects_opt_out(self):
        choir = Group.objects.get(name="Choir")
        a = f.member("Ama", "One", phone="0241111111")
        b = f.member("Kofi", "Two", phone="0242222222", sms_opt_in=False)
        c = f.member("Esi", "Three", phone="")
        for m in (a, b, c):
            GroupMembership.objects.create(member=m, group=choir)
        self.client.force_login(self.admin)
        self.client.post(reverse("messaging:compose"), {
            "channel": "sms", "audience": "group", "group": choir.pk, "body": "Hello {first_name}, rehearsal at 4pm.", "send": "1",
        })
        self.assertEqual(backends.outbox, [{"sender": "ShineLight", "to": "233241111111", "text": "Hello Ama, rehearsal at 4pm."}])
        msg = Message.objects.get()
        self.assertEqual(msg.sent_count, 1)

    def test_preview_does_not_send(self):
        f.member(phone="0241111111")
        self.client.force_login(self.admin)
        resp = self.client.post(reverse("messaging:compose"), {"channel": "sms", "audience": "all", "body": "Hi", "preview": "1"})
        self.assertContains(resp, "1 will receive it")
        self.assertEqual(backends.outbox, [])

    def test_email(self):
        f.member(email="ama@example.com")
        self.client.force_login(self.admin)
        self.client.post(reverse("messaging:compose"), {
            "channel": "email", "audience": "all", "subject": "Notice", "body": "Dear {first_name}", "send": "1",
        })
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].body, "Dear Ama")

    def test_giving_receipt_sms_when_switched_on(self):
        m = f.member(phone="0241111111")
        IncomeEntry.objects.create(income_type=f.tithe(), fund=f.general(), amount=D("50"), account=f.cash(), member=m)
        self.assertEqual(backends.outbox, [])  # off by default
        ChurchSettings.objects.filter(pk=1).update(send_giving_receipts=True)
        with self.captureOnCommitCallbacks(execute=True):
            e = IncomeEntry.objects.create(income_type=f.tithe(), fund=f.general(), amount=D("120"), account=f.cash(), member=m)
        self.assertEqual(len(backends.outbox), 1)
        self.assertIn("GH₵ 120.00", backends.outbox[0]["text"])
        self.assertIn(e.receipt_no, backends.outbox[0]["text"])

    def test_birthday_job(self):
        today = date.today()
        f.member("Birthday", "Person", phone="0241111111", dob=today.replace(year=1990))
        f.member("Other", "Person", phone="0242222222", dob=date(1990, 1, 1) if today != date(today.year, 1, 1) else date(1990, 2, 2))
        call_command("run_daily_jobs", stdout=open("/dev/null", "w"))
        self.assertEqual(backends.outbox, [])  # switched off
        ChurchSettings.objects.filter(pk=1).update(birthday_greetings=True)
        call_command("run_daily_jobs", stdout=open("/dev/null", "w"))
        call_command("run_daily_jobs", stdout=open("/dev/null", "w"))  # not sent twice
        self.assertEqual(len(backends.outbox), 1)
        self.assertIn("Happy birthday Birthday", backends.outbox[0]["text"])

    def test_pledge_reminders(self):
        project = Project.objects.create(name="Bus", target_amount=D("1000"))
        Pledge.objects.create(project=project, member=f.member(phone="0241111111"), amount=D("200"))
        self.client.force_login(f.user("t", "Treasurer"))
        self.client.post(reverse("messaging:pledge_reminders"), {"body": "Balance {balance} for {purpose}"})
        self.assertEqual(backends.outbox[0]["text"], "Balance GH₵ 200.00 for Bus")
