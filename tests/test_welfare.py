from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.core.models import ChurchSettings
from apps.finance.models import Expense, IncomeEntry
from apps.finance.services import reverse_income
from apps.welfare import services
from apps.welfare.models import WelfareClaim, WelfareMember, add_months

from . import factories as f
from .factories import D


def months_ago(n):
    return add_months(date.today().replace(day=1), -n)


class WelfareDuesTests(TestCase):
    def setUp(self):
        f.seed()
        ChurchSettings.objects.filter(pk=1).update(welfare_monthly_due=D("20"), welfare_max_arrears_months=3)
        self.wm = WelfareMember.objects.create(member=f.member(), start_month=months_ago(5))  # 6 months due

    def pay(self, months):
        return services.pay_dues(self.wm, months, paid_on=date.today(), account=f.cash(), payment_method="cash")

    def test_arrears_and_standing(self):
        self.assertEqual(self.wm.months_due, 6)
        self.assertEqual(self.wm.arrears_months, 6)
        self.assertFalse(self.wm.in_good_standing)
        self.pay(3)
        self.assertEqual(self.wm.arrears_months, 3)
        self.assertTrue(self.wm.in_good_standing)
        self.assertEqual(self.wm.paid_up_to, months_ago(3))

    def test_payment_creates_one_receipt_in_welfare_fund(self):
        entry = self.pay(2)
        self.assertEqual(entry.amount, D("40"))
        self.assertEqual(entry.fund.code, "WEL")
        self.assertEqual(entry.welfare_months.count(), 2)
        self.assertEqual(f.cash().balance(), D("40"))

    def test_months_continue_from_last_paid(self):
        self.pay(2)
        self.pay(1)
        periods = sorted(self.wm.contributions.values_list("period", flat=True))
        self.assertEqual(periods, [months_ago(5), months_ago(4), months_ago(3)])

    def test_reversing_receipt_unpays_months(self):
        entry = self.pay(2)
        reverse_income(entry, f.user("t", "Treasurer"), "Wrong member")
        self.assertEqual(self.wm.months_paid, 0)
        self.pay(1)  # the same month can be paid again
        self.assertEqual(self.wm.paid_up_to, months_ago(5))

    def test_due_must_be_set(self):
        ChurchSettings.objects.filter(pk=1).update(welfare_monthly_due=0)
        with self.assertRaises(ValidationError):
            self.pay(1)

    def test_pay_through_page(self):
        self.client.force_login(f.user("w", "Welfare officer"))
        self.client.post(reverse("welfare:pay", args=[self.wm.pk]), {
            "months": 2, "paid_on": date.today(), "account": f.cash().pk, "payment_method": "momo", "reference": "X1",
        })
        self.assertEqual(self.wm.months_paid, 2)


class WelfareClaimTests(TestCase):
    def setUp(self):
        f.seed()
        ChurchSettings.objects.filter(pk=1).update(welfare_monthly_due=D("50"))
        self.officer = f.user("officer", "Welfare officer")
        self.officer2 = f.user("officer2", "Welfare officer")
        self.treasurer = f.user("treasurer", "Treasurer")
        self.wm = WelfareMember.objects.create(member=f.member(), start_month=months_ago(1))
        services.pay_dues(self.wm, 10, paid_on=date.today(), account=f.cash(), payment_method="cash")  # GH 500 in fund

    def claim(self, amount="300"):
        from apps.core import middleware

        middleware._local.user = self.officer
        try:
            return WelfareClaim.objects.create(welfare_member=self.wm, claim_type="hospital", description="Admitted",
                                               amount_requested=D(amount))
        finally:
            middleware._local.user = None

    def test_member_behind_cannot_claim(self):
        late = WelfareMember.objects.create(member=f.member("Late", "Payer"), start_month=months_ago(8))
        with self.assertRaises(ValidationError):
            services.check_can_claim(late)
        services.check_can_claim(self.wm)

    def test_recorder_cannot_decide_own_claim(self):
        with self.assertRaises(PermissionDenied):
            services.decide_claim(self.claim(), self.officer, approve=True)

    def test_approve_and_pay_from_welfare_fund(self):
        c = services.decide_claim(self.claim(), self.officer2, approve=True, amount="250")
        self.assertEqual(c.amount_approved, D("250"))
        c = services.pay_claim(c, self.treasurer, f.cash())
        self.assertEqual(c.status, WelfareClaim.Status.PAID)
        self.assertEqual(c.expense.status, Expense.Status.PAID)
        self.assertEqual(services.welfare_fund().balance(), D("250"))

    def test_cannot_pay_more_than_fund_holds(self):
        c = services.decide_claim(self.claim("900"), self.officer2, approve=True)
        with self.assertRaises(ValidationError):
            services.pay_claim(c, self.treasurer, f.cash())

    def test_reject_needs_reason(self):
        with self.assertRaises(ValidationError):
            services.decide_claim(self.claim(), self.officer2, approve=False, note="")

    def test_claim_form_blocks_members_behind(self):
        late = WelfareMember.objects.create(member=f.member("Late", "Payer"), start_month=months_ago(8))
        self.client.force_login(self.officer)
        self.client.post(reverse("welfare:claim_add"), {
            "welfare_member": late.pk, "claim_type": "bereavement", "event_date": date.today(),
            "amount_requested": "100", "description": "x",
        })
        self.assertFalse(WelfareClaim.objects.filter(welfare_member=late).exists())

    def test_enrol_all(self):
        f.member("New", "Member", status="member")
        self.client.force_login(self.officer)
        self.client.post(reverse("welfare:enrol_all"))
        self.assertEqual(WelfareMember.objects.count(), 2)
