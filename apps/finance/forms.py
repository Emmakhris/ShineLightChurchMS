from datetime import date

from django import forms
from django.forms import formset_factory

from apps.attendance.models import Meeting
from apps.members.forms import DateInput
from apps.members.models import Member

from .models import (
    Budget, Expense, Fund, IncomeEntry, IncomeType, Occasion, PaymentAccount, PaymentMethod, Programme, Transfer,
)


class IncomeEntryForm(forms.ModelForm):
    class Meta:
        model = IncomeEntry
        fields = [
            "date", "income_type", "amount", "member", "payer_name", "occasion", "meeting", "programme",
            "payment_method", "account", "reference", "fund", "description",
        ]
        widgets = {"date": DateInput()}
        help_texts = {"fund": "Leave empty to use the income type's usual fund."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["income_type"].queryset = IncomeType.objects.filter(is_active=True)
        self.fields["occasion"].queryset = Occasion.objects.filter(is_active=True)
        self.fields["account"].queryset = PaymentAccount.objects.filter(is_active=True)
        self.fields["fund"].queryset = Fund.objects.filter(is_active=True)
        self.fields["fund"].required = False
        self.fields["member"].queryset = Member.objects.active()
        self.fields["programme"].queryset = Programme.objects.exclude(status=Programme.Status.CLOSED)
        self.fields["meeting"].queryset = Meeting.objects.filter(date__gte=date.today().replace(day=1, month=1))

    def clean(self):
        data = super().clean()
        itype = data.get("income_type")
        if itype and itype.requires_member and not data.get("member"):
            self.add_error("member", f"{itype} must be recorded against a member.")
        if data.get("date") and data["date"] > date.today():
            self.add_error("date", "The date cannot be in the future.")
        if itype and not data.get("fund"):
            data["fund"] = itype.default_fund
        return data


class CollectionHeaderForm(forms.Form):
    """Top of the bulk entry screen for a service's collections."""

    date = forms.DateField(initial=date.today, widget=DateInput())
    meeting = forms.ModelChoiceField(queryset=Meeting.objects.none(), required=False, label="Service")
    occasion = forms.ModelChoiceField(queryset=Occasion.objects.filter(is_active=True), required=False)
    programme = forms.ModelChoiceField(queryset=Programme.objects.exclude(status="closed"), required=False)
    account = forms.ModelChoiceField(queryset=PaymentAccount.objects.filter(is_active=True), label="Received into")
    payment_method = forms.ChoiceField(choices=PaymentMethod.choices, initial=PaymentMethod.CASH)
    counted_by = forms.CharField(max_length=150)
    verified_by = forms.CharField(max_length=150)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["meeting"].queryset = Meeting.objects.filter(date__gte=date.today().replace(day=1, month=1))

    def clean(self):
        data = super().clean()
        if data.get("counted_by") and data.get("counted_by", "").strip().lower() == data.get("verified_by", "").strip().lower():
            self.add_error("verified_by", "A different person must verify the count.")
        if data.get("date") and data["date"] > date.today():
            self.add_error("date", "The date cannot be in the future.")
        return data


class CollectionLineForm(forms.Form):
    income_type = forms.ModelChoiceField(
        queryset=IncomeType.objects.filter(is_active=True, requires_member=False), required=False
    )
    amount = forms.DecimalField(max_digits=14, decimal_places=2, min_value=0.01, required=False)
    description = forms.CharField(max_length=255, required=False)

    def clean(self):
        data = super().clean()
        if bool(data.get("income_type")) != bool(data.get("amount")):
            raise forms.ValidationError("Give both the income type and the amount, or leave the row empty.")
        return data


CollectionLineFormSet = formset_factory(CollectionLineForm, extra=6)


class ReverseForm(forms.Form):
    reason = forms.CharField(max_length=255, widget=forms.TextInput(attrs={"placeholder": "Why is this being reversed?"}))


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["date", "category", "fund", "programme", "payee", "description", "amount", "attachment"]
        widgets = {"date": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fund"].queryset = Fund.objects.filter(is_active=True)
        self.fields["category"].queryset = self.fields["category"].queryset.filter(is_active=True)
        self.fields["programme"].queryset = Programme.objects.exclude(status=Programme.Status.CLOSED)


class RejectForm(forms.Form):
    reason = forms.CharField(max_length=255)


class PayForm(forms.Form):
    account = forms.ModelChoiceField(queryset=PaymentAccount.objects.filter(is_active=True), label="Paid from")
    paid_on = forms.DateField(initial=date.today, widget=DateInput())
    reference = forms.CharField(max_length=100, required=False)


class PeriodForm(forms.Form):
    start = forms.DateField(widget=DateInput())
    end = forms.DateField(widget=DateInput())

    def clean(self):
        data = super().clean()
        if data.get("start") and data.get("end") and data["end"] < data["start"]:
            raise forms.ValidationError("End date must be after the start date.")
        return data


class ProgrammeForm(forms.ModelForm):
    class Meta:
        model = Programme
        fields = ["name", "start_date", "end_date", "budget_income", "budget_expense", "status", "description"]
        widgets = {"start_date": DateInput(), "end_date": DateInput(), "description": forms.Textarea(attrs={"rows": 3})}


class TransferForm(forms.ModelForm):
    class Meta:
        model = Transfer
        fields = ["date", "from_account", "to_account", "amount", "reference", "description"]
        widgets = {"date": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        active = PaymentAccount.objects.filter(is_active=True)
        self.fields["from_account"].queryset = active
        self.fields["to_account"].queryset = active

    def clean(self):
        data = super().clean()
        if data.get("from_account") and data.get("from_account") == data.get("to_account"):
            raise forms.ValidationError("Choose two different accounts.")
        return data


class ReconcileStartForm(forms.Form):
    account = forms.ModelChoiceField(
        queryset=PaymentAccount.objects.filter(is_active=True).exclude(kind=PaymentAccount.Kind.CASH),
        help_text="Bank account or MoMo wallet.",
    )
    statement_date = forms.DateField(widget=DateInput(), help_text="Date of the statement's closing balance.")
    statement_balance = forms.DecimalField(max_digits=14, decimal_places=2, help_text="Closing balance on the statement.")


class BudgetForm(forms.ModelForm):
    class Meta:
        model = Budget
        fields = ["year", "notes"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 2})}
        help_texts = {"year": "The year the financial year starts in (set the start month in Church settings)."}
