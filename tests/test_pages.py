"""Every page opens for the super admin, and roles see only their areas."""
from django.test import TestCase
from django.urls import reverse

from apps.attendance.models import Meeting, Visitor
from apps.finance.models import Expense, IncomeEntry
from apps.members.models import Group, Household, LeadershipAssignment, Position

from . import factories as f
from .factories import D


class PageSmokeTests(TestCase):
    def setUp(self):
        f.seed()
        self.admin = f.user("root", superuser=True)
        m = f.member()
        self.admin.member = m
        self.admin.save()
        self.client.force_login(self.admin)
        self.m = m
        h = Household.objects.create(name="Mensah Family")
        g = Group.objects.first()
        meeting = Meeting.objects.create(title="First Service")
        Visitor.objects.create(name="Visitor One", meeting=meeting)
        la = LeadershipAssignment.objects.create(member=m, position=Position.objects.get(name="Elder"))
        inc = IncomeEntry.objects.create(income_type=f.tithe(), fund=f.general(), amount=D("10"), account=f.cash(), member=m)
        exp = Expense.objects.create(category=f.category(), fund=f.general(), payee="X", description="Y", amount=D("5"))
        from datetime import timedelta

        from django.utils import timezone

        from apps.events.models import Event
        from apps.finance.models import Budget
        from apps.pastoral.models import CareRecord, PrayerRequest

        ev = Event.objects.create(title="Harvest", start=timezone.now(), end=timezone.now() + timedelta(hours=3))
        budget = Budget.objects.create(year=2026)
        care = CareRecord.objects.create(member=m, kind="home", summary="Visit")
        prayer = PrayerRequest.objects.create(member=m, request="Healing")
        self.urls = [
            ("events:event_detail", [ev.pk]), ("events:event_edit", [ev.pk]), ("finance:budget_detail", [budget.pk]),
            ("finance:budget_edit", [budget.pk]), ("pastoral:care_detail", [care.pk]), ("pastoral:care_edit", [care.pk]),
            ("pastoral:prayer_detail", [prayer.pk]),
            ("core:dashboard", []), ("core:audit_log", []), ("core:settings", []),
            ("accounts:user_list", []), ("accounts:user_add", []), ("accounts:user_edit", [self.admin.pk]),
            ("members:member_list", []), ("members:member_add", []), ("members:member_detail", [m.pk]),
            ("members:member_edit", [m.pk]), ("members:household_list", []), ("members:household_detail", [h.pk]),
            ("members:household_add", []), ("members:group_list", []), ("members:group_detail", [g.pk]),
            ("members:group_add", []), ("members:leadership_list", []), ("members:leadership_add", []),
            ("members:leadership_edit", [la.pk]), ("members:position_add", []),
            ("attendance:meeting_list", []), ("attendance:meeting_add", []), ("attendance:meeting_detail", [meeting.pk]),
            ("attendance:visitor_list", []), ("attendance:visitor_add", []), ("attendance:report", []),
            ("finance:income_list", []), ("finance:income_add", []), ("finance:collection_add", []),
            ("finance:income_detail", [inc.pk]), ("finance:expense_list", []), ("finance:expense_add", []),
            ("finance:expense_detail", [exp.pk]), ("finance:expense_edit", [exp.pk]), ("finance:setup", []),
            ("finance:fund_add", []), ("finance:type_add", []), ("finance:occasion_add", []), ("finance:account_add", []),
            ("finance:category_add", []), ("finance:reports", []), ("finance:income_statement", []),
            ("finance:fund_balances", []), ("finance:cash_book", []), ("finance:tithe_report", []),
            ("finance:giving_statement", [m.pk]), ("finance:income_export", []), ("members:member_export", []),
            ("password_change", []),
            ("finance:transfer_list", []), ("finance:transfer_add", []), ("finance:reconciliation_list", []),
            ("finance:reconcile", []), ("finance:budget_list", []), ("finance:budget_add", []),
            ("giving:give", []), ("giving:payment_list", []),
            ("events:calendar", []), ("events:event_add", []), ("events:facility_list", []), ("events:facility_add", []),
            ("pastoral:care_list", []), ("pastoral:care_add", []), ("pastoral:prayer_list", []), ("pastoral:prayer_add", []),
            ("rosters:team_list", []), ("rosters:team_add", []), ("checkin:session_list", []),
            ("checkin:child_profile", [m.pk]), ("assets:asset_list", []), ("assets:asset_add", []),
            ("assets:category_add", []), ("portal:duties", []),
            ("portal:home", []), ("portal:giving", []), ("portal:profile", []), ("portal:events", []), ("portal:prayer", []),
        ]

    def test_all_pages_open(self):
        for name, args in self.urls:
            with self.subTest(name):
                self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200)

    def test_tithe_export(self):
        resp = self.client.get(reverse("finance:tithe_report") + "?start=2000-01-01&end=2100-01-01&export=xlsx")
        self.assertIn("spreadsheetml", resp["Content-Type"])

    def test_usher_blocked_from_finance(self):
        self.client.force_login(f.user("usher", "Usher"))
        self.assertEqual(self.client.get(reverse("finance:income_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:user_list")).status_code, 403)
        resp = self.client.get(reverse("core:dashboard"))
        self.assertNotContains(resp, "Income this month")

    def test_login_page(self):
        self.client.logout()
        self.assertContains(self.client.get(reverse("login")), "Sign in")
