from django import forms

from .models import Group, Household, LeadershipAssignment, Member


class DateInput(forms.DateInput):
    input_type = "date"


class MemberForm(forms.ModelForm):
    groups = forms.ModelMultipleChoiceField(
        queryset=Group.objects.filter(is_active=True), required=False, widget=forms.CheckboxSelectMultiple
    )

    class Meta:
        model = Member
        exclude = ["branch", "member_no", "consent_date"]
        widgets = {
            "date_of_birth": DateInput(),
            "date_joined": DateInput(),
            "baptism_date": DateInput(),
            "confirmation_date": DateInput(),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["groups"].initial = self.instance.church_groups.all()

    def save(self, commit=True):
        member = super().save(commit=commit)
        if commit:
            from .models import GroupMembership

            wanted = set(self.cleaned_data["groups"])
            current = {gm.group: gm for gm in member.group_memberships.select_related("group")}
            for group, gm in current.items():
                if group not in wanted:
                    gm.delete()
            for group in wanted - set(current):
                GroupMembership.objects.create(member=member, group=group)
        return member


class HouseholdForm(forms.ModelForm):
    class Meta:
        model = Household
        fields = ["name", "address", "phone"]


class GroupForm(forms.ModelForm):
    class Meta:
        model = Group
        fields = ["name", "group_type", "description", "meeting_day", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class LeadershipForm(forms.ModelForm):
    class Meta:
        model = LeadershipAssignment
        fields = ["member", "position", "group", "start_date", "end_date"]
        widgets = {"start_date": DateInput(), "end_date": DateInput()}

    def clean(self):
        data = super().clean()
        position, group = data.get("position"), data.get("group")
        if position and position.scope == position.Scope.GROUP and not group:
            self.add_error("group", "Choose the group for this position.")
        if position and position.scope == position.Scope.CHURCH and group:
            self.add_error("group", "This is a church-wide position; leave the group empty.")
        start, end = data.get("start_date"), data.get("end_date")
        if start and end and end < start:
            self.add_error("end_date", "End date must be after the start date.")
        return data


class AddGroupMemberForm(forms.Form):
    member = forms.ModelChoiceField(queryset=Member.objects.active())
