from django import forms

from apps.members.forms import DateInput

from .models import FollowUpNote, HeadCount, Meeting, Visitor


class MeetingForm(forms.ModelForm):
    class Meta:
        model = Meeting
        fields = ["title", "meeting_type", "group", "date", "start_time", "notes"]
        widgets = {
            "date": DateInput(),
            "start_time": forms.TimeInput(attrs={"type": "time"}),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, group_scope=None, **kwargs):
        super().__init__(*args, **kwargs)
        if group_scope is not None:
            self.fields["group"].queryset = self.fields["group"].queryset.filter(pk__in=group_scope)
            self.fields["group"].required = True

    def clean(self):
        data = super().clean()
        if data.get("meeting_type") == Meeting.MeetingType.GROUP and not data.get("group"):
            self.add_error("group", "Choose the group for a group meeting.")
        return data


class HeadCountForm(forms.ModelForm):
    class Meta:
        model = HeadCount
        fields = ["men", "women", "children", "visitors"]

    def clean(self):
        data = super().clean()
        total = sum(data.get(k) or 0 for k in ("men", "women", "children"))
        if (data.get("visitors") or 0) > total:
            self.add_error("visitors", "Visitors are part of the total, so they cannot be more than it.")
        return data


class VisitorForm(forms.ModelForm):
    class Meta:
        model = Visitor
        fields = [
            "meeting", "name", "gender", "phone", "address", "invited_by", "prayer_request",
            "follow_up_status", "assigned_to", "next_contact_date",
        ]
        widgets = {"prayer_request": forms.Textarea(attrs={"rows": 2}), "next_contact_date": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.accounts.models import User

        self.fields["assigned_to"].queryset = User.objects.filter(is_active=True)


class FollowUpNoteForm(forms.ModelForm):
    next_contact_date = forms.DateField(required=False, widget=DateInput(), help_text="When to contact them next.")
    follow_up_status = forms.ChoiceField(choices=Visitor.FollowUp.choices)

    class Meta:
        model = FollowUpNote
        fields = ["method", "note"]
        widgets = {"note": forms.Textarea(attrs={"rows": 3})}
