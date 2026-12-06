"""Transfers between accounts, bank reconciliation and yearly budgets."""
from datetime import date, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.finance import services
from apps.finance.models import Budget, Expense, IncomeEntry, PaymentAccount, Reconciliation, Transfer

from . import factories as f
from .factories import D


def bank():
    return PaymentAccount.objects.get(name="Church Bank Account")


class TransferTests(TestCase):
    def setUp(self):
        f.seed()
        self.treasurer = f.user("tr", "Treasurer")
        IncomeEntry.objects.create(income_type=f.offering(), amount=D("500"), account=f.cash())

    def test_transfer_moves_balance_between_accounts_not_funds(self):
        fund_before = f.general().balance()
        t = services.create_transfer(user=self.treasurer, from_account=f.cash(), to_account=bank(),
                                     amount=D("300"), date=date.today(), reference="Slip 12")
        self.assertTrue(t.transfer_no.startswith("TR"))
        self.assertEqual(f.cash().balance(), D("200"))
        self.assertEqual(bank().balance(), D("300"))
        self.assertEqual(f.general().balance(), fund_before)

    def test_cannot_take_more_cash_than_the_box_holds(self):
        with self.assertRaises(ValidationError):
            services.create_transfer(user=self.treasurer, from_account=f.cash(), to_account=bank(),
                                     amount=D("501"), date=date.today())

    def test_same_account_refused(self):
        with self.assertRaises(ValidationError):
            services.create_transfer(user=self.treasurer, from_account=bank(), to_account=bank(),
                                     amount=D("1"), date=date.today())

    def test_reversal_restores_balances_and_needs_reason(self):
        t = services.create_transfer(user=self.treasurer, from_account=f.cash(), to_account=bank(),
                                     amount=D("100"), date=date.today())
        with self.assertRaises(ValidationError):
            services.reverse_transfer(t, self.treasurer, " ")
        services.reverse_transfer(t, self.treasurer, "Wrong account")
        self.assertEqual(f.cash().balance(), D("500"))
        self.assertEqual(bank().balance(), D("0"))

    def test_usher_cannot_transfer(self):
        with self.assertRaises(PermissionDenied):
            services.create_transfer(user=f.user("u", "Usher"), from_account=f.cash(), to_account=bank(),
                                     amount=D("1"), date=date.today())

    def test_cash_book_shows_transfer(self):
        services.create_transfer(user=self.treasurer, from_account=f.cash(), to_account=bank(),
                                 amount=D("100"), date=date.today())
        self.client.force_login(self.treasurer)
        resp = self.client.get(reverse("finance:cash_book") + f"?account={bank().pk}&start={date.today()}&end={date.today()}")
        self.assertContains(resp, "Transfer from Cash Box")


class ReconciliationTests(TestCase):
    def setUp(self):
        f.seed()
        self.treasurer = f.user("tr", "Treasurer")
        self.approver = f.user("ap", "Finance approver")
        today = date.today()
        self.inc1 = IncomeEntry.objects.create(income_type=f.offering(), amount=D("1000"), account=bank(), date=today - timedelta(days=5))
        self.inc2 = IncomeEntry.objects.create(income_type=f.offering(), amount=D("250"), account=bank(), date=today)
        self.exp = Expense.objects.create(category=f.category(), fund=f.general(), payee="ECG", description="Bill",
                                          amount=D("200"), status=Expense.Status.PAID, paid_from=bank(), paid_on=today)

    def test_items_listed_until_matched(self):
        keys = {i["key"] for i in services.uncleared_items(bank(), date.today())}
        self.assertEqual(keys, {f"i{self.inc1.pk}", f"i{self.inc2.pk}", f"e{self.exp.pk}"})

    def test_balanced_reconciliation_clears_items(self):
        rec = services.reconcile(user=self.treasurer, account=bank(), statement_date=date.today(),
                                 statement_balance=D("800"), keys=[f"i{self.inc1.pk}", f"e{self.exp.pk}"])
        self.assertEqual(rec.difference, D("0"))
        self.assertEqual(rec.outstanding, D("250"))  # the deposit not yet on the statement
        self.inc1.refresh_from_db()
        self.assertEqual(self.inc1.cleared_on, date.today())
        keys = {i["key"] for i in services.uncleared_items(bank(), date.today())}
        self.assertEqual(keys, {f"i{self.inc2.pk}"})
        self.assertEqual(bank().cleared_balance(), D("800"))

    def test_difference_needs_explanation(self):
        with self.assertRaises(ValidationError):
            services.reconcile(user=self.treasurer, account=bank(), statement_date=date.today(),
                               statement_balance=D("790"), keys=[f"i{self.inc1.pk}", f"e{self.exp.pk}"])
        rec = services.reconcile(user=self.treasurer, account=bank(), statement_date=date.today(),
                                 statement_balance=D("790"), keys=[f"i{self.inc1.pk}", f"e{self.exp.pk}"],
                                 notes="Bank charges of 10 not yet recorded")
        self.assertEqual(rec.difference, D("-10"))

    def test_stale_item_refused(self):
        with self.assertRaises(ValidationError):
            services.reconcile(user=self.treasurer, account=bank(), statement_date=date.today(),
                               statement_balance=D("0"), keys=["i999999"])

    def test_only_permitted_users(self):
        with self.assertRaises(PermissionDenied):
            services.reconcile(user=self.approver, account=bank(), statement_date=date.today(),
                               statement_balance=D("0"), keys=[])

    def test_reconcile_page(self):
        self.client.force_login(self.treasurer)
        url = reverse("finance:reconcile") + f"?account={bank().pk}&statement_date={date.today()}&statement_balance=800"
        self.assertContains(self.client.get(url), self.inc1.receipt_no)
        resp = self.client.post(reverse("finance:reconcile"), {
            "account": bank().pk, "statement_date": date.today(), "statement_balance": "800",
            "item": [f"i{self.inc1.pk}", f"e{self.exp.pk}"],
        })
        self.assertRedirects(resp, reverse("finance:reconciliation_list"))
        self.assertEqual(Reconciliation.objects.count(), 1)


class BudgetTests(TestCase):
    def setUp(self):
        f.seed()
        self.treasurer = f.user("tr", "Treasurer")
        self.pastor = f.user("hp", "Head pastor")
        self.year = date.today().year

    def make_budget(self):
        self.client.force_login(self.treasurer)
        self.client.post(reverse("finance:budget_add"), {"year": self.year})
        return Budget.objects.get(year=self.year)

    def test_budget_created_with_lines_from_last_year(self):
        last_year = date(self.year - 1, 6, 1)
        IncomeEntry.objects.create(income_type=f.tithe(), amount=D("1200"), account=f.cash(), date=last_year, member=f.member())
        budget = self.make_budget()
        tithe_line = budget.lines.get(income_type=f.tithe())
        self.assertEqual(tithe_line.amount, D("1200"))
        self.assertTrue(budget.lines.filter(kind="expense").exists())

    def test_budget_vs_actual(self):
        budget = self.make_budget()
        line = budget.lines.get(income_type=f.offering())
        self.client.post(reverse("finance:budget_edit", args=[budget.pk]), {f"line-{line.pk}": "1,000", "notes": "Plan"})
        line.refresh_from_db()
        self.assertEqual(line.amount, D("1000"))
        IncomeEntry.objects.create(income_type=f.offering(), amount=D("400"), account=f.cash())
        Expense.objects.create(category=f.category(), fund=f.general(), payee="X", description="Y", amount=D("50"),
                               status=Expense.Status.PAID, paid_from=f.cash(), paid_on=date.today())
        data = services.budget_vs_actual(budget)
        row = next(r for r in data["income"] if r["name"] == "Sunday Offering")
        self.assertEqual((row["actual"], row["variance"], row["percent"]), (D("400"), D("-600"), 40))
        self.assertEqual(data["expense_actual"], D("50"))
        self.assertContains(self.client.get(budget.get_absolute_url()), "Sunday Offering")

    def test_unbudgeted_spending_is_shown(self):
        budget = Budget.objects.create(year=self.year)
        Expense.objects.create(category=f.category(), fund=f.general(), payee="X", description="Y", amount=D("75"),
                               status=Expense.Status.PAID, paid_from=f.cash(), paid_on=date.today())
        rows = services.budget_vs_actual(budget)["expense"]
        self.assertEqual(len(rows), 1)
        self.assertIn("not budgeted", rows[0]["name"])

    def test_approval_by_someone_else_then_locked(self):
        budget = self.make_budget()
        with self.assertRaises(PermissionDenied):
            services.approve_budget(budget, self.treasurer)
        services.approve_budget(budget, self.pastor)
        budget.refresh_from_db()
        self.assertEqual(budget.status, Budget.Status.APPROVED)
        self.assertEqual(self.client.get(reverse("finance:budget_edit", args=[budget.pk])).status_code, 403)
