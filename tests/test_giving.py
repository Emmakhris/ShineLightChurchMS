"""Online giving: money is recorded only when the provider confirms it, and only once."""
import urllib.error
from datetime import date
from unittest import mock

from django.core.exceptions import PermissionDenied
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.core.models import ChurchSettings
from apps.finance.models import IncomeEntry
from apps.giving import services
from apps.giving.backends import HubtelBackend, Result
from apps.giving.models import OnlinePayment
from apps.projects.models import Pledge, Project
from apps.welfare.models import WelfareMember

from . import factories as f
from .factories import D


@override_settings(PAYMENT_BACKEND="fake")
class FakeCheckoutFlowTests(TestCase):
    def setUp(self):
        f.seed()
        self.member = f.member(phone="0241234567", consent_given=True)
        self.user = f.user("slc-1", member=self.member)

    def give(self, **data):
        payload = {"payer_name": "Ama Mensah", "payer_phone": "0241234567", "payer_email": "", "note": "", "months": 1}
        payload.update(data)
        return self.client.post(reverse("giving:give"), payload)

    def test_member_tithe_end_to_end(self):
        self.client.force_login(self.user)
        resp = self.give(purpose=f"type:{f.tithe().pk}", amount="150")
        payment = OnlinePayment.objects.get()
        self.assertRedirects(resp, reverse("giving:fake_checkout", args=[payment.reference]), fetch_redirect_response=False)
        self.assertEqual(payment.member, self.member)
        self.assertFalse(IncomeEntry.objects.exists())  # nothing recorded before payment

        resp = self.client.post(reverse("giving:fake_checkout", args=[payment.reference]), {"action": "pay"})
        resp = self.client.get(resp.url)
        payment.refresh_from_db()
        self.assertEqual(payment.status, OnlinePayment.Status.PAID)
        entry = payment.income_entry
        self.assertEqual((entry.amount, entry.member, entry.income_type), (D("150"), self.member, f.tithe()))
        self.assertEqual(entry.account.name, "Online giving (Hubtel)")
        self.assertContains(resp, entry.receipt_no)

        # Coming back to the page again does not record it twice.
        self.client.get(reverse("giving:return", args=[payment.reference]))
        self.assertEqual(IncomeEntry.objects.count(), 1)

    def test_visitor_cannot_choose_tithe_but_can_give_offering(self):
        resp = self.client.get(reverse("giving:give"))
        self.assertNotContains(resp, f'value="type:{f.tithe().pk}"')
        self.give(purpose=f"type:{f.tithe().pk}", amount="10")
        self.assertFalse(OnlinePayment.objects.exists())
        self.give(purpose=f"type:{f.offering().pk}", amount="20", payer_name="Kofi Visitor")
        payment = OnlinePayment.objects.get()
        self.assertIsNone(payment.member)
        self.client.post(reverse("giving:fake_checkout", args=[payment.reference]), {"action": "pay"})
        services.refresh(payment)
        self.assertEqual(IncomeEntry.objects.get().payer_name, "Kofi Visitor")

    def test_cancelled_payment_records_nothing(self):
        self.give(purpose=f"type:{f.offering().pk}", amount="20")
        payment = OnlinePayment.objects.get()
        self.client.post(reverse("giving:fake_checkout", args=[payment.reference]), {"action": "cancel"}, follow=True)
        payment.refresh_from_db()
        self.assertEqual(payment.status, OnlinePayment.Status.FAILED)
        self.assertFalse(IncomeEntry.objects.exists())

    def test_contact_needed(self):
        self.give(purpose=f"type:{f.offering().pk}", amount="20", payer_phone="")
        self.assertFalse(OnlinePayment.objects.exists())

    def test_welfare_dues_online(self):
        ChurchSettings.objects.filter(pk=1).update(welfare_monthly_due=D("20"))
        wm = WelfareMember.objects.create(member=self.member, start_month=date.today().replace(day=1))
        self.client.force_login(self.user)
        self.give(purpose="welfare", months=3, amount="")
        payment = OnlinePayment.objects.get()
        self.assertEqual(payment.amount, D("60"))
        self.client.post(reverse("giving:fake_checkout", args=[payment.reference]), {"action": "pay"})
        services.refresh(payment)
        self.assertEqual(wm.months_paid, 3)

    def test_pledge_payment_online(self):
        project = Project.objects.create(name="New Roof", target_amount=D("10000"))
        pledge = Pledge.objects.create(project=project, member=self.member, amount=D("100"))
        self.client.force_login(self.user)
        self.give(purpose=f"pledge:{pledge.pk}", amount="100")
        payment = OnlinePayment.objects.get()
        self.client.post(reverse("giving:fake_checkout", args=[payment.reference]), {"action": "pay"})
        services.refresh(payment)
        pledge.refresh_from_db()
        self.assertEqual(pledge.status, Pledge.Status.FULFILLED)
        self.assertEqual(project.raised, D("100"))

    def test_cannot_pay_someone_elses_pledge(self):
        other = f.member("Kofi", "Boateng", "M")
        pledge = Pledge.objects.create(member=other, amount=D("100"), pledger_name="")
        self.client.force_login(self.user)
        self.give(purpose=f"pledge:{pledge.pk}", amount="100")
        self.assertFalse(OnlinePayment.objects.exists())


@override_settings(PAYMENT_BACKEND="hubtel", HUBTEL_PAY_API_ID="id", HUBTEL_PAY_API_KEY="key",
                   HUBTEL_MERCHANT_ACCOUNT="2020", PAYMENT_TRUST_CALLBACK=False)
class HubtelTests(TestCase):
    def setUp(self):
        f.seed()
        self.payment = OnlinePayment.objects.create(
            provider="hubtel", purpose="giving", income_type=f.offering(), amount=D("50"), payer_name="Esi",
            payer_phone="0201112222", checkout_id="chk-1",
        )

    def callback(self, status="Success", amount=50, checkout="chk-1"):
        body = {"ResponseCode": "0000" if status == "Success" else "2001", "Status": status, "Data": {
            "CheckoutId": checkout, "SalesInvoiceId": "inv-9", "ClientReference": self.payment.reference,
            "Status": status, "Amount": amount, "PaymentDetails": {"Channel": "mtn-gh", "PaymentType": "mobilemoney"}}}
        return self.client.post(reverse("giving:callback"), body, content_type="application/json")

    @mock.patch("apps.giving.backends._request")
    def test_start_sends_checkout_request(self, req):
        req.return_value = (200, {"responseCode": "0000", "data": {"checkoutUrl": "https://pay.hubtel.com/x", "checkoutId": "abc"}})
        p = OnlinePayment(purpose="giving", income_type=f.offering(), amount=D("25"), payer_name="Esi", payer_phone="020")
        rf = self.client.get("/").wsgi_request
        url = services.start(p, rf)
        self.assertEqual(url, "https://pay.hubtel.com/x")
        method, endpoint, auth, payload = req.call_args.args
        self.assertEqual((method, payload["totalAmount"], payload["clientReference"], payload["merchantAccountNumber"]),
                         ("POST", 25.0, p.reference, "2020"))
        self.assertTrue(auth.startswith("Basic "))
        self.assertTrue(payload["callbackUrl"].endswith("/give/callback/"))
        p.refresh_from_db()
        self.assertEqual(p.checkout_id, "abc")

    @mock.patch("apps.giving.backends._request")
    def test_callback_confirmed_by_status_api(self, req):
        req.return_value = (200, {"responseCode": "0000", "data": {"status": "Paid", "amount": 50, "transactionId": "T1",
                                                                   "clientReference": self.payment.reference}})
        self.assertEqual(self.callback().status_code, 200)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, OnlinePayment.Status.PAID)
        self.assertEqual(self.payment.income_entry.reference, "T1")
        self.assertIn("/status?clientReference=", req.call_args.args[1])
        self.callback()  # Hubtel retries: still one receipt
        self.assertEqual(IncomeEntry.objects.count(), 1)

    @mock.patch("apps.giving.backends._request", side_effect=urllib.error.URLError("not whitelisted"))
    def test_unconfirmed_callback_waits_for_treasurer(self, req):
        self.callback()
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, OnlinePayment.Status.REVIEW)
        self.assertFalse(IncomeEntry.objects.exists())
        with self.assertRaises(PermissionDenied):
            services.confirm_manually(self.payment, f.user("u", "Usher"), "T5")
        services.confirm_manually(self.payment, f.user("t", "Treasurer"), "T5")
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.income_entry.amount, D("50"))

    @mock.patch("apps.giving.backends._request")
    def test_underpayment_needs_review(self, req):
        req.return_value = (200, {"responseCode": "0000", "data": {"status": "Paid", "amount": 5}})
        self.callback(amount=5)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, OnlinePayment.Status.REVIEW)
        self.assertFalse(IncomeEntry.objects.exists())

    @mock.patch("apps.giving.backends._request")
    def test_wrong_checkout_id_ignored(self, req):
        self.callback(checkout="forged")
        req.assert_not_called()
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, OnlinePayment.Status.STARTED)

    def test_parse_callback(self):
        r = HubtelBackend().parse_callback({"ResponseCode": "0000", "Data": {"Status": "Success", "Amount": "12.5",
                                                                              "ClientReference": "X"}})
        self.assertEqual((r.reference, r.paid, r.amount), ("X", True, D("12.50")))

    def test_staff_pages(self):
        self.client.force_login(f.user("t", "Treasurer"))
        self.assertContains(self.client.get(reverse("giving:payment_list")), self.payment.reference)
        self.assertEqual(self.client.get(self.payment.get_absolute_url()).status_code, 200)
        self.client.force_login(f.user("u", "Usher"))
        self.assertEqual(self.client.get(reverse("giving:payment_list")).status_code, 403)

    def test_fake_checkout_disabled_with_real_provider(self):
        self.assertEqual(self.client.get(reverse("giving:fake_checkout", args=[self.payment.reference])).status_code, 404)

    def test_trusted_flag_only_records_when_set(self):
        services.apply_result(self.payment, Result(reference=self.payment.reference, paid=True, amount=D("50")), trusted=False)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, OnlinePayment.Status.REVIEW)
