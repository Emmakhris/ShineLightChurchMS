from datetime import date

from django import forms

from apps.finance.models import Fund, IncomeType, Occasion, PaymentAccount, PaymentMethod
from apps.members.forms import DateInput
from apps.members.models import Member

from .models import Pledge, Project


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ["name", "target_amount", "start_date", "end_date", "fund", "status", "description"]
        widgets = {"start_date": DateInput(), "end_date": DateInput(), "description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fund"].required = False
        self.fields["fund"].queryset = Fund.objects.filter(is_active=True)


class PledgeForm(forms.ModelForm):
    class Meta:
        model = Pledge
        fields = ["project", "occasion", "member", "pledger_name", "pledger_phone", "amount", "pledge_date", "due_date", "notes"]
        widgets = {"pledge_date": DateInput(), "due_date": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["project"].queryset = Project.objects.filter(status=Project.Status.ACTIVE)
        self.fields["occasion"].queryset = Occasion.objects.filter(is_active=True)
        self.fields["member"].queryset = Member.objects.active()

    def clean(self):
        data = super().clean()
        if not data.get("member") and not data.get("pledger_name"):
            self.add_error("member", "Choose a member or type the pledger's name.")
        if data.get("project") and data.get("occasion"):
            self.add_error("occasion", "A pledge is for a project or an occasion, not both.")
        return data


class ContributionForm(forms.Form):
    """A gift towards a project, optionally paying off a pledge."""

    date = forms.DateField(initial=date.today, widget=DateInput())
    amount = forms.DecimalField(max_digits=14, decimal_places=2, min_value=0.01)
    member = forms.ModelChoiceField(queryset=Member.objects.none(), required=False)
    payer_name = forms.CharField(max_length=150, required=False, help_text="For givers who are not members.")
    pledge = forms.ModelChoiceField(queryset=Pledge.objects.none(), required=False, help_text="If this pays off a pledge.")
    account = forms.ModelChoiceField(queryset=PaymentAccount.objects.filter(is_active=True), label="Received into")
    payment_method = forms.ChoiceField(choices=PaymentMethod.choices, initial=PaymentMethod.CASH)
    reference = forms.CharField(max_length=100, required=False)

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.project = project
        self.fields["member"].queryset = Member.objects.active()
        pledges = Pledge.objects.filter(status=Pledge.Status.OPEN)
        self.fields["pledge"].queryset = pledges.filter(project=project) if project else pledges

    def clean(self):
        data = super().clean()
        pledge = data.get("pledge")
        if pledge and pledge.member_id and not data.get("member"):
            data["member"] = pledge.member
        if pledge and data.get("member") and pledge.member_id and pledge.member != data["member"]:
            self.add_error("pledge", "This pledge belongs to someone else.")
        if data.get("date") and data["date"] > date.today():
            self.add_error("date", "The date cannot be in the future.")
        return data


def project_income_type():
    from apps.finance.models import Fund

    itype, _ = IncomeType.objects.get_or_create(
        name="Project Contribution", defaults={"default_fund": Fund.objects.get(code="GEN")}
    )
    return itype
