from datetime import date

from django import forms

from apps.finance.models import PaymentAccount, PaymentMethod
from apps.members.forms import DateInput
from apps.members.models import Member

from .models import WelfareClaim, WelfareMember


class EnrolForm(forms.ModelForm):
    class Meta:
        model = WelfareMember
        fields = ["member", "start_month", "notes"]
        widgets = {"start_month": DateInput()}
        help_texts = {"start_month": "Dues are counted from this month. Leave empty for this month."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["member"].queryset = Member.objects.active().filter(welfare__isnull=True)
        self.fields["start_month"].required = False


class PayDuesForm(forms.Form):
    months = forms.IntegerField(min_value=1, max_value=36, initial=1, help_text="How many months this payment covers.")
    paid_on = forms.DateField(initial=date.today, widget=DateInput(), label="Date paid")
    account = forms.ModelChoiceField(queryset=PaymentAccount.objects.filter(is_active=True), label="Received into")
    payment_method = forms.ChoiceField(choices=PaymentMethod.choices, initial=PaymentMethod.CASH)
    reference = forms.CharField(max_length=100, required=False, help_text="MoMo transaction ID or slip number.")

    def clean_paid_on(self):
        d = self.cleaned_data["paid_on"]
        if d > date.today():
            raise forms.ValidationError("The date cannot be in the future.")
        return d


class ClaimForm(forms.ModelForm):
    class Meta:
        model = WelfareClaim
        fields = ["welfare_member", "claim_type", "event_date", "amount_requested", "description"]
        widgets = {"event_date": DateInput(), "description": forms.Textarea(attrs={"rows": 3})}
        labels = {"welfare_member": "Member"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["welfare_member"].queryset = WelfareMember.objects.filter(is_active=True).select_related("member")

    def clean_welfare_member(self):
        from django.core.exceptions import ValidationError as DjangoValidationError

        from .services import check_can_claim

        wm = self.cleaned_data["welfare_member"]
        try:
            check_can_claim(wm)
        except DjangoValidationError as exc:
            raise forms.ValidationError(exc.messages[0])
        return wm


class DecideForm(forms.Form):
    amount = forms.DecimalField(max_digits=14, decimal_places=2, required=False, label="Amount approved")
    note = forms.CharField(max_length=255, required=False, label="Note or reason")


class PayClaimForm(forms.Form):
    account = forms.ModelChoiceField(queryset=PaymentAccount.objects.filter(is_active=True), label="Paid from")
    paid_on = forms.DateField(initial=date.today, widget=DateInput())
    reference = forms.CharField(max_length=100, required=False)
