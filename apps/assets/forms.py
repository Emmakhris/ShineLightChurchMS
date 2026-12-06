from django import forms

from apps.finance.models import Expense
from apps.members.forms import DateInput
from apps.members.models import Member

from .models import Asset, Maintenance


class AssetForm(forms.ModelForm):
    class Meta:
        model = Asset
        fields = ["name", "category", "quantity", "location", "location_note", "custodian", "condition", "status",
                  "serial_number", "supplier", "purchase_date", "cost", "funded_by", "warranty_until", "photo",
                  "disposed_on", "disposal_note", "notes"]
        widgets = {"purchase_date": DateInput(), "warranty_until": DateInput(), "disposed_on": DateInput(),
                   "notes": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["custodian"].queryset = Member.objects.active().order_by("first_name", "last_name")

    def clean(self):
        data = super().clean()
        if data.get("status") in (Asset.Status.DISPOSED, Asset.Status.LOST) and not data.get("disposed_on"):
            self.add_error("disposed_on", "Give the date it was disposed of or lost.")
        return data


class MaintenanceForm(forms.ModelForm):
    class Meta:
        model = Maintenance
        fields = ["date", "description", "done_by", "cost", "expense", "next_due"]
        widgets = {"date": DateInput(), "next_due": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["expense"].queryset = Expense.objects.filter(status=Expense.Status.PAID).order_by("-paid_on")[:100]
