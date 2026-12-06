from django.core.exceptions import ValidationError
from django.db import transaction

from apps.finance.models import Fund, IncomeEntry, IncomeType

from .forms import project_income_type
from .models import Pledge


def pledge_income_type():
    itype, _ = IncomeType.objects.get_or_create(
        name="Seed / Pledge Payment", defaults={"default_fund": Fund.objects.get(code="GEN")}
    )
    return itype


@transaction.atomic
def record_contribution(*, amount, date, account, payment_method, project=None, pledge=None, member=None,
                        payer_name="", reference=""):
    """Records money given to a project or paid against a pledge, and updates the pledge."""
    if pledge is not None:
        if pledge.status == Pledge.Status.CANCELLED:
            raise ValidationError("This pledge was cancelled.")
        project = project or pledge.project
        member = member or pledge.member
        if not member and not payer_name:
            payer_name = pledge.pledger_name
    if project is not None:
        itype, fund = project_income_type(), project.fund
    elif pledge is not None:
        itype = pledge_income_type()
        fund = itype.default_fund
    else:
        raise ValidationError("Choose a project or a pledge.")
    entry = IncomeEntry.objects.create(
        date=date, income_type=itype, fund=fund, amount=amount, member=member, payer_name=payer_name,
        account=account, payment_method=payment_method, reference=reference, project=project, pledge=pledge,
        occasion=pledge.occasion if pledge is not None else None,
        description=f"{'Pledge payment' if pledge else 'Contribution'}: {project or pledge.purpose}",
    )
    if pledge is not None:
        pledge.refresh_status()
    return entry
