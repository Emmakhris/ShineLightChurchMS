from django import forms

from apps.members.models import Member


class MyDetailsForm(forms.ModelForm):
    """What members may change themselves. Names, dates and status stay with the church office."""

    class Meta:
        model = Member
        fields = ["phone", "alt_phone", "email", "address", "digital_address", "occupation",
                  "emergency_contact_name", "emergency_contact_phone", "sms_opt_in"]
