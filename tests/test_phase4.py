"""Volunteer rosters, children's check-in and the asset register."""
from datetime import date, timedelta
from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.assets.models import Asset, Category
from apps.attendance.models import AttendanceRecord, Meeting
from apps.checkin import services as checkin
from apps.checkin.models import CheckIn, ChildProfile, Session
from apps.core.models import ChurchSettings
from apps.members.models import Group, Household
from apps.messaging import backends
from apps.rosters.models import Duty, Service, Team, Unavailability
from apps.rosters.services import auto_fill

from . import factories as f
from .factories import D


class RosterTests(TestCase):
    def setUp(self):
        f.seed()
        self.team = Team.objects.get(name="Ushers")  # Door 2, Offering 4, Car park 1
        self.people = [f.member(f"Usher{i}", "Test", phone=f"02400000{i:02d}") for i in range(10)]
        self.team.extra_members.set(self.people)
        sunday = date.today() + timedelta(days=(6 - date.today().weekday()) % 7 or 7)
        self.services = [Service.objects.create(date=sunday + timedelta(weeks=w)) for w in range(3)]

    def test_auto_fill_fills_every_place_once_per_service(self):
        filled, unfilled = auto_fill(self.team, self.services)
        self.assertEqual((filled, unfilled), (21, 0))
        for s in self.services:
            members = list(s.duties.values_list("member", flat=True))
            self.assertEqual(len(members), len(set(members)))  # nobody twice in one service

    def test_auto_fill_spreads_the_load(self):
        auto_fill(self.team, self.services)
        counts = sorted(Duty.objects.filter(member__in=self.people).values_list("member").annotate(
            n=__import__("django.db.models", fromlist=["Count"]).Count("id")).values_list("n", flat=True))
        self.assertLessEqual(counts[-1] - counts[0], 1)

    def test_away_members_skipped_and_refused(self):
        away = self.people[0]
        Unavailability.objects.create(member=away, start=self.services[0].date, end=self.services[0].date)
        auto_fill(self.team, self.services[:1])
        self.assertFalse(Duty.objects.filter(member=away).exists())
        duty = Duty(service=self.services[0], position=self.team.positions.first(), member=away)
        with self.assertRaises(ValidationError):
            duty.full_clean()

    def test_not_enough_people(self):
        self.team.extra_members.set(self.people[:3])
        filled, unfilled = auto_fill(self.team, self.services[:1])
        self.assertEqual((filled, unfilled), (3, 4))

    def test_member_confirms_and_declines_in_portal(self):
        auto_fill(self.team, self.services[:1])
        duty = Duty.objects.first()
        self.client.force_login(f.user("u0", member=duty.member))
        self.assertContains(self.client.get(reverse("portal:duties")), duty.position.name)
        self.client.post(reverse("portal:duties"), {"action": "decline", "duty": duty.pk, "note": "Travelling"})
        duty.refresh_from_db()
        self.assertEqual((duty.status, duty.note), (Duty.Status.DECLINED, "Travelling"))
        other = Duty.objects.exclude(member=duty.member).first()
        resp = self.client.post(reverse("portal:duties"), {"action": "confirm", "duty": other.pk})
        self.assertEqual(resp.status_code, 404)  # not their duty

    @override_settings(SMS_BACKEND="locmem")
    def test_reminders_sent_once(self):
        ChurchSettings.objects.filter(pk=1).update(roster_reminders=True)
        soon = Service.objects.create(date=date.today() + timedelta(days=1), name="Midweek")
        Duty.objects.create(service=soon, position=self.team.positions.first(), member=self.people[0])
        backends.outbox.clear()
        call_command("run_daily_jobs", stdout=StringIO())
        call_command("run_daily_jobs", stdout=StringIO())
        self.assertEqual(len(backends.outbox), 1)
        self.assertIn("Door and welcome", backends.outbox[0]["text"])

    def test_roster_page_and_export(self):
        self.client.force_login(f.user("admin", "Church administrator"))
        auto_fill(self.team, self.services)
        url = self.team.get_absolute_url() + f"?from={self.services[0].date}"
        self.assertContains(self.client.get(url), "Door and welcome")
        self.assertIn("spreadsheetml", self.client.get(url + "&export=xlsx")["Content-Type"])


class CheckInTests(TestCase):
    def setUp(self):
        f.seed()
        fam = Household.objects.create(name="Asante Family")
        today = date.today()
        self.kofi = f.member("Kofi", "Asante", "M", dob=today.replace(year=today.year - 6), household=fam)
        self.akos = f.member("Akosua", "Asante", "F", dob=today.replace(year=today.year - 8), household=fam)
        ChildProfile.objects.create(member=self.kofi, allergies="Peanuts")
        self.meeting = Meeting.objects.create(title="First Service")
        self.session = Session.objects.create(name="Children's Church", meeting=self.meeting)
        self.worker = f.user("cm", "Children's ministry")

    def test_family_shares_one_code_and_attendance_marked(self):
        code = checkin.check_in(self.session, [self.kofi, self.akos], dropped_off_by="Mrs Asante")
        self.assertEqual(set(CheckIn.objects.values_list("code", flat=True)), {code})
        self.assertEqual(AttendanceRecord.objects.filter(meeting=self.meeting, present=True).count(), 2)

    def test_release_needs_matching_code(self):
        code = checkin.check_in(self.session, [self.kofi], dropped_off_by="Mrs Asante")
        with self.assertRaises(ValidationError):
            checkin.check_out(self.session, "ZZZZ" if code != "ZZZZ" else "YYYY", [], collected_by="Stranger", user=self.worker)
        self.assertTrue(CheckIn.objects.get().is_in)
        checkin.check_out(self.session, code.lower(), [], collected_by="Mr Asante", user=self.worker)
        c = CheckIn.objects.get()
        self.assertEqual((c.is_in, c.collected_by), (False, "Mr Asante"))

    def test_no_double_check_in(self):
        checkin.check_in(self.session, [self.kofi], dropped_off_by="Mum")
        with self.assertRaises(ValidationError):
            checkin.check_in(self.session, [self.kofi], dropped_off_by="Mum")

    def test_desk_pages(self):
        self.client.force_login(self.worker)
        resp = self.client.get(self.session.get_absolute_url() + "?q=Asante")
        self.assertContains(resp, "Akosua")
        self.assertContains(resp, "Allergy: Peanuts")
        resp = self.client.post(self.session.get_absolute_url(), {
            "action": "checkin", "child": [self.kofi.pk, self.akos.pk], "dropped_off_by": "Mrs Asante"})
        code = CheckIn.objects.first().code
        self.assertRedirects(resp, reverse("checkin:labels", args=[self.session.pk, code]))
        tags = self.client.get(resp.url)
        self.assertContains(tags, "PARENT TAG")
        self.assertContains(tags, "PEANUTS")
        self.client.post(self.session.get_absolute_url(), {"action": "checkout", "code": code, "collected_by": "Mr Asante"})
        self.assertFalse(CheckIn.objects.filter(checked_out_at=None).exists())

    def test_other_roles_blocked(self):
        self.client.force_login(f.user("t", "Treasurer"))
        self.assertEqual(self.client.get(reverse("checkin:session_list")).status_code, 403)


class AssetTests(TestCase):
    def setUp(self):
        f.seed()

    def test_tag_and_straight_line_value(self):
        cat = Category.objects.get(name="Musical instruments")  # 5 years
        today = date.today()
        a = Asset.objects.create(name="Keyboard", category=cat, cost=D("6000"),
                                 purchase_date=today.replace(year=today.year - 2))
        self.assertTrue(a.tag_no.startswith("AST-"))
        self.assertEqual(a.book_value(), D("3600.00"))
        self.assertEqual(a.book_value(today.replace(year=today.year + 10)), D("0.00"))

    def test_disposed_assets_worth_nothing_and_hidden(self):
        a = Asset.objects.create(name="Old bus", category=Category.objects.get(name="Vehicles"), cost=D("50000"),
                                 status=Asset.Status.DISPOSED, disposed_on=date.today())
        self.assertEqual(a.book_value(), D("0"))
        self.client.force_login(f.user("fa", "Facilities and assets"))
        self.assertNotContains(self.client.get(reverse("assets:asset_list")), "Old bus")
        self.assertContains(self.client.get(reverse("assets:asset_list") + "?status=all"), "Old bus")

    def test_add_asset_and_maintenance(self):
        self.client.force_login(f.user("fa", "Facilities and assets"))
        resp = self.client.post(reverse("assets:asset_add"), {
            "name": "Plastic chairs", "category": Category.objects.get(name="Furniture").pk, "quantity": 200,
            "condition": "good", "status": "in_use", "cost": "9000"})
        a = Asset.objects.get()
        self.assertRedirects(resp, a.get_absolute_url())
        self.client.post(reverse("assets:maintenance_add", args=[a.pk]), {
            "date": date.today(), "description": "Replaced 10 broken chairs", "cost": "450"})
        self.assertEqual(a.maintenance_cost, D("450"))
        self.assertIn("spreadsheetml", self.client.get(reverse("assets:asset_list") + "?export=xlsx")["Content-Type"])
