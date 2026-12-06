from datetime import date
from decimal import Decimal

from django.contrib.auth.models import Group as Role
from django.core.management import call_command

from apps.accounts.models import User
from apps.finance.models import ExpenseCategory, Fund, IncomeType, PaymentAccount
from apps.members.models import Member


def seed():
    call_command("setup_church", verbosity=0)


def user(username, role=None, superuser=False, member=None):
    u = User.objects.create_user(username=username, password="test-pass-123", is_superuser=superuser, member=member)
    if role:
        u.groups.add(Role.objects.get(name=role))
    return u


def member(first="Ama", last="Mensah", gender="F", dob=date(1990, 5, 1), **kw):
    return Member.objects.create(first_name=first, last_name=last, gender=gender, date_of_birth=dob, **kw)


def tithe():
    return IncomeType.objects.get(name="Tithe")


def offering():
    return IncomeType.objects.get(name="Sunday Offering")


def cash():
    return PaymentAccount.objects.get(name="Cash Box")


def general():
    return Fund.objects.get(code="GEN")


def category():
    return ExpenseCategory.objects.first()


D = Decimal
