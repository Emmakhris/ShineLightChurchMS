from datetime import date

from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.core.models import ChurchSettings
from apps.finance import services
from apps.finance.models import Expense, Fund, IncomeEntry

from . import factories as f
from .factories import D


class IncomeTests(TestCase):
    def setUp(self):
        f.seed()
        self.treasurer = f.user("treasurer", "Treasurer")
        self.client.force_login(self.treasurer)

    def test_tithe_needs_a_member(self):
        resp = self.client.post(reverse("finance:income_add"), {
            "date": date.today(), "income_type": f.tithe().pk, "amount": "100",
            "payment_method": "cash", "account": f.cash().pk,
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(IncomeEntry.objects.exists())

    def test_tithe_recorded_into_default_fund_with_receipt(self):
        m = f.member()
        resp = self.client.post(reverse("finance:income_add"), {
            "date": date.today(), "income_type": f.tithe().pk, "amount": "250.50", "member": m.pk,
            "payment_method": "momo", "account": f.cash().pk, "reference": "MP123",
        })
        self.assertEqual(resp.status_code, 302)
        e = IncomeEntry.objects.get()
        self.assertEqual(e.fund.code, "TTH")
        self.assertEqual(e.amount, D("250.50"))
        self.assertTrue(e.receipt_no.startswith("RC"))
        self.assertEqual(e.created_by, self.treasurer)

    def test_future_dates_rejected(self):
        resp = self.client.post(reverse("finance:income_add"), {
            "date": date(2100, 1, 1), "income_type": f.offering().pk, "amount": "10",
            "payment_method": "cash", "account": f.cash().pk,
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(IncomeEntry.objects.exists())

    def test_collection_entry_creates_one_entry_per_line(self):
        data = {
            "date": date.today(), "account": f.cash().pk, "payment_method": "cash",
            "counted_by": "Ama", "verified_by": "Kofi",
            "form-TOTAL_FORMS": 3, "form-INITIAL_FORMS": 0, "form-MIN_NUM_FORMS": 0, "form-MAX_NUM_FORMS": 1000,
            "form-0-income_type": f.offering().pk, "form-0-amount": "1520.00",
            "form-1-income_type": "", "form-1-amount": "",
            "form-2-income_type": "", "form-2-amount": "",
        }
        resp = self.client.post(reverse("finance:collection_add"), data)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(IncomeEntry.objects.get().amount, D("1520.00"))

    def test_counter_and_verifier_must_differ(self):
        data = {
            "date": date.today(), "account": f.cash().pk, "payment_method": "cash",
            "counted_by": "Ama", "verified_by": "ama",
            "form-TOTAL_FORMS": 1, "form-INITIAL_FORMS": 0, "form-MIN_NUM_FORMS": 0, "form-MAX_NUM_FORMS": 1000,
            "form-0-income_type": f.offering().pk, "form-0-amount": "100",
        }
        self.client.post(reverse("finance:collection_add"), data)
        self.assertFalse(IncomeEntry.objects.exists())

    def test_reversal_keeps_record_and_drops_from_totals(self):
        e = IncomeEntry.objects.create(income_type=f.offering(), fund=f.general(), amount=D("100"), account=f.cash())
        self.assertEqual(f.general().balance(), D("100"))
        with self.assertRaises(ValidationError):
            services.reverse_income(e, self.treasurer, "")
        services.reverse_income(e, self.treasurer, "Typed wrong amount")
        e.refresh_from_db()
        self.assertTrue(e.is_reversed)
        self.assertEqual(f.general().balance(), D("0"))
        self.assertEqual(IncomeEntry.objects.count(), 1)

    def test_giving_hidden_from_roles_without_permission(self):
        m = f.member("Secret", "Giver")
        IncomeEntry.objects.create(income_type=f.tithe(), fund=f.general(), amount=D("50"), account=f.cash(), member=m)
        clerk = f.user("clerk")
        clerk.user_permissions.add(Permission.objects.get(codename="view_incomeentry"))
        self.client.force_login(clerk)
        resp = self.client.get(reverse("finance:income_list"))
        self.assertNotContains(resp, "Secret Giver")
        self.assertEqual(self.client.get(reverse("finance:giving_statement", args=[m.pk])).status_code, 403)


class ExpenseApprovalTests(TestCase):
    def setUp(self):
        f.seed()
        ChurchSettings.objects.filter(pk=1).update(expense_approval_limit=D("1000"))
        self.treasurer = f.user("treasurer", "Treasurer")
        self.approver = f.user("approver", "Finance approver")
        self.approver2 = f.user("approver2", "Finance approver")
        self.pastor = f.user("pastor", "Head pastor")

    def make(self, amount):
        from apps.core import middleware

        middleware._local.user = self.treasurer
        try:
            return Expense.objects.create(category=f.category(), fund=f.general(), payee="ECG", description="Bill",
                                          amount=D(amount))
        finally:
            middleware._local.user = None

    def test_requester_cannot_approve_own_expense(self):
        e = self.make("200")
        self.treasurer.user_permissions.add(Permission.objects.get(codename="approve_expense"))
        with self.assertRaises(PermissionDenied):
            services.approve_expense(e, self.treasurer)

    def test_small_expense_needs_one_approval(self):
        e = services.approve_expense(self.make("800"), self.approver)
        self.assertEqual(e.status, Expense.Status.APPROVED)

    def test_large_expense_needs_pastor_too(self):
        e = services.approve_expense(self.make("5000"), self.approver)
        self.assertEqual(e.status, Expense.Status.PARTLY_APPROVED)
        with self.assertRaises(PermissionDenied):
            services.approve_expense(e, self.approver2)  # a second finance approver is not enough
        e = services.approve_expense(e, self.pastor)
        self.assertEqual(e.status, Expense.Status.APPROVED)

    def test_large_expense_pastor_first_then_finance(self):
        e = services.approve_expense(self.make("5000"), self.pastor)
        self.assertEqual(e.pastor_approved_by, self.pastor)
        self.assertEqual(e.status, Expense.Status.PARTLY_APPROVED)
        with self.assertRaises(ValidationError):
            services.approve_expense(e, self.pastor)  # same person twice
        e = services.approve_expense(e, self.approver)
        self.assertEqual(e.status, Expense.Status.APPROVED)

    def test_payment_only_after_approval_and_reduces_balance(self):
        IncomeEntry.objects.create(income_type=f.offering(), fund=f.general(), amount=D("3000"), account=f.cash())
        e = self.make("500")
        with self.assertRaises(ValidationError):
            services.pay_expense(e, self.treasurer, f.cash(), date.today())
        services.approve_expense(e, self.approver)
        services.pay_expense(e, self.treasurer, f.cash(), date.today(), "V001")
        self.assertEqual(Fund.objects.get(code="GEN").balance(), D("2500"))
        self.assertEqual(f.cash().balance(), D("2500"))

    def test_reject_needs_reason(self):
        e = self.make("100")
        with self.assertRaises(ValidationError):
            services.reject_expense(e, self.approver, " ")
        services.reject_expense(e, self.approver, "No invoice")
        e.refresh_from_db()
        self.assertEqual(e.status, Expense.Status.REJECTED)

    def test_approve_through_the_page(self):
        e = self.make("100")
        self.client.force_login(self.approver)
        self.client.post(reverse("finance:expense_action", args=[e.pk, "approve"]))
        e.refresh_from_db()
        self.assertEqual(e.status, Expense.Status.APPROVED)
