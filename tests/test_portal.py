"""Member portal: members get a login, see only their own records and can update contact details."""
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts import services
from apps.events.models import Event, EventRegistration
from apps.finance.models import IncomeEntry
from apps.messaging import backends
from apps.messaging.models import Message
from apps.pastoral.models import PrayerRequest

from . import factories as f
from .factories import D


class PortalAccessTests(TestCase):
    def setUp(self):
        f.seed()
        self.admin = f.user("admin", "Church administrator")
        self.member = f.member(phone="0241234567", consent_given=True)

    def test_give_access_creates_login_that_must_change_password(self):
        user, password = services.give_portal_access(self.member, self.admin)
        self.assertEqual(user.username, self.member.member_no.lower())
        self.assertTrue(user.is_portal_only and user.must_change_password)
        self.assertTrue(self.client.login(username=user.username, password=password))
        self.assertRedirects(self.client.get(reverse("portal:home")), reverse("password_change"))
        self.client.post(reverse("password_change"), {
            "old_password": password, "new_password1": "Brand-new-pass-77", "new_password2": "Brand-new-pass-77"})
        user.refresh_from_db()
        self.assertFalse(user.must_change_password)
        self.assertEqual(self.client.get(reverse("portal:home")).status_code, 200)

    def test_consent_required(self):
        self.member.consent_given = False
        self.member.save()
        with self.assertRaises(ValidationError):
            services.give_portal_access(self.member, self.admin)

    def test_staff_login_not_overwritten(self):
        f.user("staff", "Treasurer", member=self.member)
        with self.assertRaises(ValidationError):
            services.give_portal_access(self.member, self.admin)

    @override_settings(SMS_BACKEND="locmem")
    def test_login_sent_by_sms_but_password_not_logged(self):
        backends.outbox.clear()
        self.client.force_login(self.admin)
        resp = self.client.post(reverse("accounts:portal_access", args=[self.member.pk]), {"action": "give", "send_sms": "1"})
        password = resp.context["password"]
        self.assertIn(password, backends.outbox[-1]["text"])
        self.assertFalse(Message.objects.filter(body__contains=password).exists())

    def test_revoke(self):
        user, _ = services.give_portal_access(self.member, self.admin)
        services.revoke_portal_access(self.member, self.admin)
        user.refresh_from_db()
        self.assertFalse(user.is_active)


class PortalPagesTests(TestCase):
    def setUp(self):
        f.seed()
        self.member = f.member(phone="0241234567", consent_given=True)
        self.other = f.member("Kofi", "Boateng", "M")
        self.user = f.user("slc-1", member=self.member)
        self.client.force_login(self.user)
        IncomeEntry.objects.create(income_type=f.tithe(), amount=D("120"), account=f.cash(), member=self.member)
        IncomeEntry.objects.create(income_type=f.tithe(), amount=D("999"), account=f.cash(), member=self.other)

    def test_dashboard_sends_members_to_portal(self):
        self.assertRedirects(self.client.get(reverse("core:dashboard")), reverse("portal:home"))

    def test_sees_only_own_giving(self):
        for name in ("portal:home", "portal:giving"):
            resp = self.client.get(reverse(name))
            self.assertContains(resp, "120.00")
            self.assertNotContains(resp, "999.00")

    def test_staff_pages_blocked(self):
        for name in ("members:member_list", "finance:income_list", "pastoral:care_list", "events:calendar"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)

    def test_update_contact_details_only(self):
        resp = self.client.post(reverse("portal:profile"), {
            "phone": "0559998888", "email": "ama@example.com", "sms_opt_in": "on", "first_name": "Hacked"})
        self.assertRedirects(resp, reverse("portal:profile"))
        self.member.refresh_from_db()
        self.assertEqual((self.member.phone, self.member.first_name), ("0559998888", "Ama"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "ama@example.com")

    def test_prayer_request(self):
        self.client.post(reverse("portal:prayer"), {"request": "Pray for my exams", "is_private": "on"})
        pr = PrayerRequest.objects.get()
        self.assertEqual((pr.member, pr.from_portal, pr.is_private), (self.member, True, True))
        self.assertContains(self.client.get(reverse("portal:prayer")), "Pray for my exams")

    def test_event_registration_and_capacity(self):
        start = timezone.now() + timedelta(days=3)
        ev = Event.objects.create(title="Youth Retreat", start=start, end=start + timedelta(hours=5),
                                  registration_required=True, capacity=1)
        self.client.post(reverse("portal:events"), {"event": ev.pk, "guests": 2})
        self.assertEqual(EventRegistration.objects.get().guests, 2)
        other_user = f.user("slc-2", member=self.other)
        self.client.force_login(other_user)
        self.client.post(reverse("portal:events"), {"event": ev.pk})
        self.assertEqual(ev.registrations.count(), 1)  # full
        self.client.force_login(self.user)
        self.client.post(reverse("portal:events"), {"event": ev.pk, "action": "cancel"})
        self.assertEqual(ev.registrations.count(), 0)

    def test_login_without_member_record(self):
        self.client.force_login(f.user("nomember"))
        self.assertEqual(self.client.get(reverse("portal:home")).status_code, 403)
