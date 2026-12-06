from django import forms

from apps.accounts.models import User
from apps.members.forms import DateInput
from apps.members.models import Member

from .models import CareRecord, PrayerRequest


class CareRecordForm(forms.ModelForm):
    class Meta:
        model = CareRecord
        fields = ["member", "kind", "date", "summary", "assigned_to", "follow_up_date", "status", "is_confidential", "notes"]
        widgets = {"date": DateInput(), "follow_up_date": DateInput(), "notes": forms.Textarea(attrs={"rows": 5})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["member"].queryset = Member.objects.order_by("last_name", "first_name")
        self.fields["assigned_to"].queryset = User.objects.filter(is_active=True, groups__isnull=False).distinct()


class PrayerRequestForm(forms.ModelForm):
    class Meta:
        model = PrayerRequest
        fields = ["member", "name", "phone", "request", "is_private", "wants_contact"]
        widgets = {"request": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["member"].queryset = Member.objects.active()

    def clean(self):
        data = super().clean()
        if not data.get("member") and not data.get("name"):
            raise forms.ValidationError("Choose a member or enter the person's name.")
        return data


class PrayerUpdateForm(forms.ModelForm):
    class Meta:
        model = PrayerRequest
        fields = ["status", "response", "is_private"]
        widgets = {"response": forms.Textarea(attrs={"rows": 3})}


class PortalPrayerForm(forms.ModelForm):
    class Meta:
        model = PrayerRequest
        fields = ["request", "is_private", "wants_contact"]
        widgets = {"request": forms.Textarea(attrs={"rows": 4, "placeholder": "What would you like us to pray about?"})}
