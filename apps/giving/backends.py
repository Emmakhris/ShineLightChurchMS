"""Online payment providers. Choose one with PAYMENT_BACKEND in .env: hubtel, or fake for testing.

A backend has:
    start(payment, urls) -> (checkout_id, checkout_url)      raises PaymentError
    check(payment)      -> Result or None (None when it cannot ask the provider)
    parse_callback(data) -> Result
"""
import base64
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.urls import reverse

log = logging.getLogger(__name__)


class PaymentError(Exception):
    pass


@dataclass
class Result:
    reference: str
    paid: bool
    failed: bool = False
    amount: Decimal = None
    provider_txn: str = ""
    checkout_id: str = ""
    channel: str = ""
    message: str = ""
    raw: dict = field(default_factory=dict)


def _money(value):
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _request(method, url, auth, payload=None, timeout=20):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    req.add_header("Authorization", auth)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        try:
            return exc.code, json.loads(body)
        except ValueError:
            return exc.code, {"message": body[:300]}


class HubtelBackend:
    """Hubtel Online Checkout: the payer chooses MoMo (MTN, Telecel, AirtelTigo) or card on Hubtel's page.

    Hubtel's callback is not signed, so a payment is only recorded after the status API confirms it.
    The status API only answers requests from server IP addresses whitelisted with Hubtel.
    """

    name = "hubtel"

    def __init__(self):
        self.api_id = settings.HUBTEL_PAY_API_ID
        self.api_key = settings.HUBTEL_PAY_API_KEY
        self.merchant = settings.HUBTEL_MERCHANT_ACCOUNT

    @property
    def auth(self):
        token = base64.b64encode(f"{self.api_id}:{self.api_key}".encode()).decode()
        return f"Basic {token}"

    def start(self, payment, urls):
        if not (self.api_id and self.api_key and self.merchant):
            raise PaymentError("Online giving is not set up yet (Hubtel keys are missing).")
        payload = {
            "totalAmount": float(payment.amount),
            "description": payment.description[:100],
            "callbackUrl": urls["callback"],
            "returnUrl": urls["return"],
            "cancellationUrl": urls["cancel"],
            "merchantAccountNumber": self.merchant,
            "clientReference": payment.reference,
            "payeeName": payment.payer_name[:100],
            "payeeMobileNumber": payment.payer_phone,
            "payeeEmail": payment.payer_email,
        }
        try:
            status, data = _request("POST", settings.HUBTEL_CHECKOUT_URL, self.auth, payload)
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            log.warning("Hubtel checkout failed: %s", exc)
            raise PaymentError("Could not reach Hubtel. Please try again in a moment.") from exc
        info = data.get("data") or {}
        if status >= 300 or str(data.get("responseCode")) != "0000" or not info.get("checkoutUrl"):
            log.warning("Hubtel checkout refused: %s %s", status, data)
            raise PaymentError(f"Hubtel could not start the payment ({data.get('message') or status}).")
        return info.get("checkoutId", ""), info["checkoutUrl"]

    def check(self, payment):
        if not (self.api_id and self.api_key and self.merchant):
            return None
        url = settings.HUBTEL_STATUS_URL.format(merchant=self.merchant) + "?" + urllib.parse.urlencode(
            {"clientReference": payment.reference}
        )
        try:
            status, data = _request("GET", url, self.auth)
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            log.warning("Hubtel status check failed: %s", exc)
            return None
        if status >= 300 or str(data.get("responseCode")) != "0000":
            log.warning("Hubtel status check refused: %s %s", status, data)
            return None
        info = data.get("data") or {}
        state = str(info.get("status", "")).lower()
        return Result(
            reference=info.get("clientReference") or payment.reference,
            paid=state == "paid",
            failed=state in ("failed", "cancelled", "refunded"),
            amount=_money(info.get("amount")),
            provider_txn=str(info.get("transactionId") or info.get("externalTransactionId") or ""),
            channel=str(info.get("paymentMethod") or ""),
            message=str(data.get("message") or ""),
            raw=data,
        )

    def parse_callback(self, data):
        info = data.get("Data") or data.get("data") or {}
        ok = str(data.get("ResponseCode") or data.get("responseCode")) == "0000" and \
            str(info.get("Status") or info.get("status")).lower() in ("success", "paid")
        details = info.get("PaymentDetails") or {}
        return Result(
            reference=str(info.get("ClientReference") or info.get("clientReference") or ""),
            paid=ok,
            failed=not ok,
            amount=_money(info.get("Amount") or info.get("amount")),
            provider_txn=str(info.get("SalesInvoiceId") or info.get("TransactionId") or ""),
            checkout_id=str(info.get("CheckoutId") or ""),
            channel=" ".join(filter(None, [details.get("Channel"), details.get("PaymentType")])),
            message=str(info.get("Description") or ""),
            raw=data,
        )


class FakeBackend:
    """For trying the system out: a local page stands in for the provider's checkout.

    The fake page writes {"fake": "paid"} or {"fake": "cancelled"} into the payment's raw data.
    """

    name = "fake"

    def start(self, payment, urls):
        return f"fake-{payment.reference}", reverse("giving:fake_checkout", args=[payment.reference])

    def check(self, payment):
        state = (payment.raw or {}).get("fake")
        return Result(reference=payment.reference, paid=state == "paid", failed=state == "cancelled",
                      amount=payment.amount if state == "paid" else None,
                      provider_txn=f"FAKE-{payment.pk}" if state == "paid" else "", channel="Test MoMo")

    def parse_callback(self, data):
        return Result(reference=data.get("reference", ""), paid=data.get("status") == "paid",
                      failed=data.get("status") == "cancelled", amount=_money(data.get("amount")))


BACKENDS = {"hubtel": HubtelBackend, "fake": FakeBackend}


def get_backend():
    return BACKENDS.get(settings.PAYMENT_BACKEND, FakeBackend)()
