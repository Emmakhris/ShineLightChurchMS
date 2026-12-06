from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from apps.finance.models import IncomeEntry, Occasion
from apps.finance.services import reverse_income
from apps.projects.models import Pledge, Project
from apps.projects.services import record_contribution

from . import factories as f
from .factories import D


class ProjectTests(TestCase):
    def setUp(self):
        f.seed()
        self.project = Project.objects.create(name="Church Bus", target_amount=D("10000"))
        self.m = f.member()

    def give(self, amount, **kw):
        return record_contribution(amount=D(amount), date=date.today(), account=f.cash(), payment_method="cash",
                                   project=kw.pop("project", self.project), **kw)

    def test_project_gets_its_own_restricted_fund(self):
        self.assertTrue(self.project.fund.code.startswith("PRJ"))
        self.assertTrue(self.project.fund.is_restricted)

    def test_progress(self):
        self.give("2500", member=self.m)
        self.give("500", payer_name="Visitor")
        self.assertEqual(self.project.raised, D("3000"))
        self.assertEqual(self.project.percent, 30)
        self.assertEqual(self.project.remaining, D("7000"))
        self.assertEqual(self.project.fund.balance(), D("3000"))

    def test_pledge_fulfilled_then_reopened_by_reversal(self):
        pledge = Pledge.objects.create(project=self.project, member=self.m, amount=D("1000"))
        self.give("600", pledge=pledge)
        pledge.refresh_from_db()
        self.assertEqual(pledge.balance, D("400"))
        self.assertEqual(pledge.status, Pledge.Status.OPEN)
        entry = self.give("400", pledge=pledge)
        pledge.refresh_from_db()
        self.assertEqual(pledge.status, Pledge.Status.FULFILLED)
        reverse_income(entry, f.user("t", "Treasurer"), "Bounced")
        pledge.refresh_from_db()
        self.assertEqual(pledge.status, Pledge.Status.OPEN)

    def test_occasion_pledge_payment(self):
        harvest = Occasion.objects.get(name="Harvest")
        pledge = Pledge.objects.create(occasion=harvest, member=self.m, amount=D("300"))
        entry = record_contribution(amount=D("300"), date=date.today(), account=f.cash(), payment_method="momo", pledge=pledge)
        self.assertEqual(entry.occasion, harvest)
        self.assertIsNone(entry.project)
        pledge.refresh_from_db()
        self.assertEqual(pledge.status, Pledge.Status.FULFILLED)

    def test_overdue(self):
        p = Pledge.objects.create(project=self.project, member=self.m, amount=D("100"), due_date=date.today() - timedelta(days=1))
        self.assertTrue(p.is_overdue)

    def test_contribute_through_page(self):
        self.client.force_login(f.user("t", "Treasurer"))
        self.client.post(reverse("projects:contribute", args=[self.project.pk]), {
            "date": date.today(), "amount": "150", "member": self.m.pk, "account": f.cash().pk, "payment_method": "cash",
        })
        self.assertEqual(IncomeEntry.objects.get().project, self.project)

    def test_pledge_needs_a_pledger(self):
        self.client.force_login(f.user("t", "Treasurer"))
        self.client.post(reverse("projects:pledge_add"), {"project": self.project.pk, "amount": "100", "pledge_date": date.today()})
        self.assertFalse(Pledge.objects.exists())
