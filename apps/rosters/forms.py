from datetime import date, timedelta

from django import forms

from apps.members.forms import DateInput
from apps.members.models import Member

from .models import Position, Team, Unavailability


class TeamForm(forms.ModelForm):
    class Meta:
        model = Team
        fields = ["name", "group", "leader", "description", "extra_members", "is_active"]
        widgets = {"extra_members": forms.SelectMultiple(attrs={"size": 8})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["extra_members"].queryset = Member.objects.active().order_by("first_name", "last_name")
        self.fields["leader"].queryset = Member.objects.active().order_by("first_name", "last_name")


class PositionForm(forms.ModelForm):
    class Meta:
        model = Position
        fields = ["name", "needed", "order"]


class ServicesForm(forms.Form):
    """Adds the same service on the same weekday for several weeks."""

    name = forms.CharField(max_length=100, initial="Sunday Service")
    first_date = forms.DateField(widget=DateInput(), help_text="The first date; the next ones are a week apart.")
    time = forms.TimeField(required=False, widget=forms.TimeInput(attrs={"type": "time"}))
    weeks = forms.IntegerField(min_value=1, max_value=26, initial=4)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        today = date.today()
        self.fields["first_date"].initial = today + timedelta(days=(6 - today.weekday()) % 7)  # next Sunday


class UnavailabilityForm(forms.ModelForm):
    class Meta:
        model = Unavailability
        fields = ["start", "end", "reason"]
        widgets = {"start": DateInput(), "end": DateInput()}
