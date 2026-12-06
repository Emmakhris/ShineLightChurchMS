from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import AuditLog
from apps.events.models import Event, Facility
from apps.pastoral.models import CareRecord, PrayerRequest

from . import factories as f


class EventTests(TestCase):
    def setUp(self):
        f.seed()
        self.admin = f.user("admin", "Church administrator")
        self.client.force_login(self.admin)
        self.hall = Facility.objects.get(name="Main Auditorium")
        self.start = (timezone.localtime() + timedelta(days=7)).replace(hour=9, minute=0, second=0, microsecond=0)

    def post_event(self, **kw):
        data = {"title": "Choir rehearsal", "category": "meeting", "start": self.start.strftime("%Y-%m-%dT%H:%M"),
                "end": (self.start + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"), "facility": self.hall.pk,
                "is_public": "on", "repeat_weeks": 0}
        data.update(kw)
        return self.client.post(reverse("events:event_add"), data)

    def test_weekly_repeat(self):
        self.post_event(repeat_weeks=3)
        events = Event.objects.order_by("start")
        self.assertEqual(events.count(), 4)
        self.assertEqual(events[3].start - events[0].start, timedelta(weeks=3))
        self.assertEqual(len({e.series for e in events}), 1)

    def test_facility_clash_refused(self):
        self.post_event()
        resp = self.post_event(title="Wedding", start=(self.start + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "already booked")
        self.assertEqual(Event.objects.count(), 1)

    def test_cancelled_event_frees_facility(self):
        self.post_event()
        ev = Event.objects.get()
        self.client.post(reverse("events:event_cancel", args=[ev.pk]))
        self.post_event(title="Wedding")
        self.assertEqual(Event.objects.count(), 2)

    def test_calendar_shows_event(self):
        self.post_event()
        resp = self.client.get(reverse("events:calendar") + f"?month={self.start:%Y-%m}")
        self.assertContains(resp, "Choir rehearsal")


class PastoralTests(TestCase):
    def setUp(self):
        f.seed()
        self.pastor = f.user("pastor", "Head pastor")
        self.team = f.user("team", "Pastoral team")
        self.other_team = f.user("team2", "Pastoral team")
        self.member = f.member()

    def test_confidential_records_hidden_from_rest_of_team(self):
        secret = CareRecord.objects.create(member=self.member, kind="counselling", summary="Marriage counselling",
                                           notes="Sensitive", is_confidential=True, assigned_to=self.team)
        open_rec = CareRecord.objects.create(member=self.member, kind="hospital", summary="Hospital visit",
                                             is_confidential=False)
        self.assertEqual(set(CareRecord.objects.visible_to(self.pastor)), {secret, open_rec})
        self.assertEqual(set(CareRecord.objects.visible_to(self.team)), {secret, open_rec})  # assigned
        self.assertEqual(set(CareRecord.objects.visible_to(self.other_team)), {open_rec})
        self.client.force_login(self.other_team)
        self.assertEqual(self.client.get(secret.get_absolute_url()).status_code, 404)
        self.assertNotContains(self.client.get(reverse("pastoral:care_list")), "Marriage counselling")

    def test_other_roles_blocked(self):
        self.client.force_login(f.user("t", "Treasurer"))
        self.assertEqual(self.client.get(reverse("pastoral:care_list")).status_code, 403)

    def test_audit_trail_does_not_store_confidential_text(self):
        rec = CareRecord.objects.create(member=self.member, kind="counselling", summary="Debt problems",
                                        notes="Owes money to X")
        log = AuditLog.objects.get(model="pastoral.CareRecord", object_id=str(rec.pk))
        self.assertNotIn("Owes money", str(log.changes))
        self.assertNotIn("Debt problems", str(log.changes))

    def test_private_prayer_requests_for_pastors_only(self):
        PrayerRequest.objects.create(member=self.member, request="Private matter", is_private=True)
        PrayerRequest.objects.create(member=self.member, request="Pray for my exams")
        self.client.force_login(self.team)
        resp = self.client.get(reverse("pastoral:prayer_list"))
        self.assertContains(resp, "Pray for my exams")
        self.assertNotContains(resp, "Private matter")
        self.client.force_login(self.pastor)
        self.assertContains(self.client.get(reverse("pastoral:prayer_list")), "Private matter")

    def test_record_care_page(self):
        self.client.force_login(self.team)
        resp = self.client.post(reverse("pastoral:care_add"), {
            "member": self.member.pk, "kind": "home", "date": "2026-12-01", "summary": "Home visit",
            "status": "open", "is_confidential": "on"})
        rec = CareRecord.objects.get()
        self.assertRedirects(resp, rec.get_absolute_url())
