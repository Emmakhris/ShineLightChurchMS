from django import forms

from apps.members.models import Group, Member

from .models import Message

AUDIENCES = [
    ("all", "All active members"),
    ("group", "One group or fellowship"),
    ("men", "Men"),
    ("women", "Women"),
    ("youth", "Youth"),
    ("children_parents", "Children (sent to their household phone)"),
    ("leaders", "Current leaders"),
    ("member", "One member"),
]


class ComposeForm(forms.Form):
    channel = forms.ChoiceField(choices=Message.Channel.choices, initial=Message.Channel.SMS, widget=forms.RadioSelect)
    audience = forms.ChoiceField(choices=AUDIENCES)
    group = forms.ModelChoiceField(queryset=Group.objects.filter(is_active=True), required=False)
    member = forms.ModelChoiceField(queryset=Member.objects.active(), required=False)
    subject = forms.CharField(max_length=200, required=False, help_text="Email only.")
    body = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 5}),
        help_text="You can write {first_name}, {name} or {church}; each person gets their own copy. One SMS is 160 characters.",
    )

    def clean(self):
        data = super().clean()
        if data.get("audience") == "group" and not data.get("group"):
            self.add_error("group", "Choose the group.")
        if data.get("audience") == "member" and not data.get("member"):
            self.add_error("member", "Choose the member.")
        if data.get("channel") == Message.Channel.EMAIL and not data.get("subject"):
            self.add_error("subject", "An email needs a subject.")
        return data


class ReminderForm(forms.Form):
    body = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 4}),
        initial=(
            "Dear {first_name}, thank you for your pledge of {amount} towards {purpose}. "
            "Your balance is {balance}. God bless you. {church}"
        ),
        help_text="You can use {first_name}, {amount}, {paid}, {balance}, {purpose} and {church}.",
    )
