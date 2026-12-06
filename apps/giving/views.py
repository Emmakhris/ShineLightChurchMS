import json

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import DetailView, ListView

from apps.core.mixins import StaffPermissionMixin

from . import services
from .backends import PaymentError, Result, get_backend
from .forms import GiveForm
from .models import OnlinePayment


def _member(request):
    return request.user.member if request.user.is_authenticated and request.user.member_id else None


class GiveView(View):
    """Open to everyone: members (signed in) and visitors. Card and MoMo details are entered on the provider's page."""

    template_name = "giving/give.html"

    def get(self, request):
        initial = {}
        if purpose := request.GET.get("for"):
            initial["purpose"] = purpose
        return render(request, self.template_name, {"form": GiveForm(member=_member(request), initial=initial)})

    def post(self, request):
        form = GiveForm(request.POST, member=_member(request))
        if form.is_valid():
            payment = form.build_payment()
            try:
                return redirect(services.start(payment, request))
            except PaymentError as e:
                form.add_error(None, str(e))
        return render(request, self.template_name, {"form": form})


class ReturnView(View):
    """Where the provider sends the payer back. The unguessable reference is the key to this page."""

    def get(self, request, reference):
        payment = get_object_or_404(OnlinePayment, reference=reference)
        payment = services.refresh(payment)
        return render(request, "giving/result.html", {"payment": payment})


class CancelView(View):
    def get(self, request, reference):
        payment = get_object_or_404(OnlinePayment, reference=reference)
        payment = services.apply_result(payment, Result(reference=reference, paid=False, failed=True,
                                                         message="Cancelled by the payer"), trusted=False)
        return render(request, "giving/result.html", {"payment": payment})


@method_decorator(csrf_exempt, name="dispatch")
class CallbackView(View):
    """The provider's server-to-server notification."""

    def post(self, request):
        try:
            data = json.loads(request.body.decode() or "{}")
        except ValueError:
            return JsonResponse({"ok": False, "error": "bad json"}, status=400)
        services.handle_callback(data)
        return JsonResponse({"ok": True})


class FakeCheckoutView(View):
    """Stands in for the provider's checkout when PAYMENT_BACKEND is "fake"."""

    def dispatch(self, request, *args, **kwargs):
        if get_backend().name != "fake":
            raise Http404
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, reference):
        payment = get_object_or_404(OnlinePayment, reference=reference, status=OnlinePayment.Status.STARTED)
        return render(request, "giving/fake_checkout.html", {"payment": payment})

    def post(self, request, reference):
        payment = get_object_or_404(OnlinePayment, reference=reference, status=OnlinePayment.Status.STARTED)
        if request.POST.get("action") == "pay":
            OnlinePayment.objects.filter(pk=payment.pk).update(raw={"fake": "paid"})
            return redirect("giving:return", reference)
        OnlinePayment.objects.filter(pk=payment.pk).update(raw={"fake": "cancelled"})
        return redirect("giving:cancel", reference)


# ---------- Staff ----------
class PaymentListView(StaffPermissionMixin, ListView):
    permission_required = "giving.view_onlinepayment"
    template_name = "giving/payment_list.html"
    paginate_by = 30

    def get_queryset(self):
        qs = OnlinePayment.objects.select_related("member", "income_type", "income_entry")
        if status := self.request.GET.get("status"):
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["statuses"] = OnlinePayment.Status.choices
        ctx["review_count"] = OnlinePayment.objects.filter(status=OnlinePayment.Status.REVIEW).count()
        ctx["can_see_giving"] = self.request.user.has_perm("finance.view_giving")
        return ctx


class PaymentDetailView(StaffPermissionMixin, DetailView):
    permission_required = "giving.view_onlinepayment"
    template_name = "giving/payment_detail.html"
    model = OnlinePayment

    def post(self, request, pk):
        payment = self.get_object()
        action = request.POST.get("action")
        try:
            if action == "check":
                if not request.user.has_perm("giving.confirm_onlinepayment"):
                    raise PermissionDenied("You are not allowed to change online payments.")
                payment = services.refresh(payment)
                messages.info(request, f"Status now: {payment.get_status_display()}.")
            elif action == "confirm":
                services.confirm_manually(payment, request.user, request.POST.get("provider_txn", ""))
                messages.success(request, "Payment confirmed and receipt recorded.")
            elif action == "fail":
                services.mark_failed(payment, request.user, request.POST.get("reason", ""))
                messages.success(request, "Payment marked as not paid.")
        except (ValidationError, PermissionDenied) as e:
            messages.error(request, " ".join(getattr(e, "messages", [str(e)])))
        return redirect(payment)
