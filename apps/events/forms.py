from django import forms

from apps.finance.models import Programme
from apps.members.models import Group, Member

from .models import Event, EventRegistration, Facility


class DateTimeInput(forms.DateTimeInput):
    input_type = "datetime-local"

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m-%dT%H:%M", **kwargs)


class EventForm(forms.ModelForm):
    repeat_weeks = forms.IntegerField(
        min_value=0, max_value=52, required=False, initial=0, label="Repeat weekly for",
        help_text="Number of extra weeks to add the same event (0 for a one-off).",
    )

    class Meta:
        model = Event
        fields = ["title", "category", "start", "end", "facility", "location", "group", "programme", "is_public",
                  "registration_required", "capacity", "description"]
        widgets = {"start": DateTimeInput(), "end": DateTimeInput(), "description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["facility"].queryset = Facility.objects.filter(is_active=True)
        self.fields["group"].queryset = Group.objects.filter(is_active=True)
        self.fields["programme"].queryset = Programme.objects.exclude(status=Programme.Status.CLOSED)
        if self.instance.pk:
            del self.fields["repeat_weeks"]


class RegistrationForm(forms.ModelForm):
    class Meta:
        model = EventRegistration
        fields = ["member", "name", "phone", "guests"]

    def __init__(self, *args, event=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.event = event
        self.fields["member"].queryset = Member.objects.active()
        self.fields["member"].required = False

    def clean(self):
        data = super().clean()
        if not data.get("member") and not data.get("name"):
            raise forms.ValidationError("Choose a member or enter the guest's name.")
        if data.get("member") and self.event.registrations.filter(member=data["member"]).exists():
            raise forms.ValidationError("This member is already registered.")
        return data
