from decimal import Decimal

from django import forms

from apps.core.models import ChurchSettings
from apps.finance.models import IncomeType
from apps.projects.models import Pledge, Project

from .models import OnlinePayment


class GiveForm(forms.Form):
    """What to give for. Members signed in to the portal also see their welfare dues and pledges."""

    purpose = forms.ChoiceField(label="Giving for")
    amount = forms.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("1.00"), required=False,
                                label="Amount (GH₵)")
    months = forms.IntegerField(min_value=1, max_value=24, required=False, initial=1, label="Welfare months",
                                help_text="For welfare dues only.")
    payer_name = forms.CharField(max_length=150, label="Your name")
    payer_phone = forms.CharField(max_length=30, label="Mobile number", required=False)
    payer_email = forms.EmailField(label="Email (for the card receipt)", required=False)
    note = forms.CharField(max_length=255, required=False, label="Note (optional)")

    def __init__(self, *args, member=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.member = member
        church = ChurchSettings.load()
        self.fields["amount"].label = f"Amount ({church.currency_symbol})"
        types = IncomeType.objects.filter(is_active=True, allow_online=True)
        if member is None:
            types = types.filter(requires_member=False)
        choices = [(f"type:{t.pk}", t.name) for t in types]
        if member is not None:
            welfare = getattr(member, "welfare", None)
            if welfare is not None and welfare.is_active and church.welfare_monthly_due > 0:
                choices.append(("welfare", f"Welfare dues ({church.currency_symbol} {church.welfare_monthly_due} a month)"))
            for p in Pledge.objects.filter(member=member, status=Pledge.Status.OPEN):
                choices.append((f"pledge:{p.pk}", f"My pledge: {p.purpose} (balance {p.balance})"))
        for p in Project.objects.filter(status=Project.Status.ACTIVE):
            choices.append((f"project:{p.pk}", f"Project: {p}"))
        self.fields["purpose"].choices = [("", "Choose…")] + choices
        if member is not None:
            self.fields["payer_name"].initial = member.full_name
            self.fields["payer_phone"].initial = member.phone
            self.fields["payer_email"].initial = member.email

    def clean(self):
        data = super().clean()
        purpose = data.get("purpose", "")
        if not data.get("payer_phone") and not data.get("payer_email"):
            raise forms.ValidationError("Enter your mobile number or email so we can send your receipt.")
        if purpose == "welfare":
            if not data.get("months"):
                self.add_error("months", "How many months are you paying for?")
            else:
                data["amount"] = ChurchSettings.load().welfare_monthly_due * data["months"]
        elif not data.get("amount"):
            self.add_error("amount", "Enter an amount.")
        return data

    def build_payment(self):
        """An unsaved OnlinePayment for the chosen purpose."""
        d = self.cleaned_data
        kind, _, pk = d["purpose"].partition(":")
        p = OnlinePayment(
            amount=d["amount"], member=self.member, payer_name=d["payer_name"], payer_phone=d["payer_phone"],
            payer_email=d["payer_email"], note=d["note"],
        )
        if kind == "welfare":
            p.purpose, p.welfare_months = OnlinePayment.Purpose.WELFARE, d["months"]
        elif kind == "pledge":
            p.purpose = OnlinePayment.Purpose.PLEDGE
            p.pledge = Pledge.objects.get(pk=pk, member=self.member)
            p.project = p.pledge.project
        elif kind == "project":
            p.purpose, p.project = OnlinePayment.Purpose.PROJECT, Project.objects.get(pk=pk)
        else:
            p.purpose, p.income_type = OnlinePayment.Purpose.GIVING, IncomeType.objects.get(pk=pk)
        return p
