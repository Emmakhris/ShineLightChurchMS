"""Creates roles, default funds, income types, occasions, positions and groups.

Safe to run more than once: it only adds what is missing.
    python manage.py setup_church
"""
from decimal import Decimal

from django.contrib.auth.models import Group as Role
from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.roles import ROLES
from apps.core.models import Branch, ChurchSettings
from apps.assets.models import Category as AssetCategory
from apps.events.models import Facility
from apps.rosters.models import Position as RosterPosition
from apps.rosters.models import Team
from apps.finance.models import ExpenseCategory, Fund, IncomeType, Occasion, PaymentAccount
from apps.members.models import Group, Position

FUNDS = [
    ("General Fund", "GEN", "Day-to-day running of the church.", False),
    ("Tithes", "TTH", "Tithes from members.", False),
    ("Building Fund", "BLD", "Church building and property projects.", True),
    ("Missions and Outreach", "MIS", "Evangelism, missions and outreach.", True),
    ("Welfare Fund", "WEL", "Member welfare dues and benefits.", True),
    ("Programmes and Events", "PRG", "Conventions, harvest, retreats and other programmes.", False),
]
INCOME_TYPES = [
    ("Tithe", "TTH", True),
    ("Sunday Offering", "GEN", False),
    ("Midweek Offering", "GEN", False),
    ("Thanksgiving Offering", "GEN", False),
    ("Special Offering", "GEN", False),
    ("Seed / Pledge Payment", "GEN", False),
    ("Building Fund Contribution", "BLD", False),
    ("Missions Offering", "MIS", False),
    ("Welfare Dues", "WEL", True),
    ("Programme Income", "PRG", False),
    ("Project Contribution", "GEN", False),
    ("Donation", "GEN", False),
    ("Other Income", "GEN", False),
]
OCCASIONS = ["Harvest", "Thanksgiving Service", "Pastor's Appreciation", "Easter", "Christmas",
             "Church Anniversary", "Watch Night", "Mother's Day", "Father's Day", "Children's Day"]
EXPENSE_CATEGORIES = ["Utilities (ECG, water)", "Rent", "Salaries and allowances", "Pastor's support",
                      "Visiting ministers and honoraria", "Transport and fuel", "Repairs and maintenance",
                      "Office and stationery", "Sound and media equipment", "Hospitality and refreshments",
                      "Welfare benefit", "Outreach and evangelism", "Programmes and events",
                      "Bank and MoMo charges", "Donations to others", "Other"]
CHURCH_POSITIONS = ["Senior Pastor", "Associate Pastor", "Elder", "Deacon", "Deaconess", "Church Secretary",
                    "Treasurer", "Financial Secretary", "Organiser", "Head Usher", "Choir Director"]
GROUP_POSITIONS = ["President", "Vice President", "Secretary", "Treasurer", "Organiser", "Leader", "Assistant Leader"]
GROUPS = [
    ("Men's Fellowship", "fellowship"), ("Women's Fellowship", "fellowship"), ("Youth Ministry", "fellowship"),
    ("Children's Ministry", "fellowship"), ("Choir", "ministry"), ("Ushers", "department"),
    ("Media Team", "department"), ("Prayer Team", "ministry"), ("Evangelism Team", "ministry"),
    ("Welfare Committee", "committee"), ("Finance Committee", "committee"),
]
ACCOUNTS = [("Cash Box", "cash"), ("Church Bank Account", "bank"), ("Church MoMo Wallet", "momo")]
ONLINE_TYPES = ["Tithe", "Sunday Offering", "Thanksgiving Offering", "Special Offering", "Seed / Pledge Payment",
                "Building Fund Contribution", "Missions Offering", "Donation"]
ASSET_CATEGORIES = [("Furniture", 10), ("Musical instruments", 5), ("Sound and media equipment", 4),
                    ("Vehicles", 8), ("Office and computer equipment", 4), ("Kitchen and catering", 5),
                    ("Buildings and land", None)]
TEAMS = {"Ushers": ("Ushers", [("Door and welcome", 2), ("Offering", 4), ("Car park", 1)]),
         "Media": ("Media Team", [("Sound desk", 1), ("Projection", 1), ("Livestream", 1)])}
FACILITIES = [("Main Auditorium", None), ("Church Office", None)]


def resolve_permissions(specs):
    perms = Permission.objects.select_related("content_type")
    result = set()
    for spec in specs:
        app, code = spec.split(".", 1)
        if app == "*":
            result.update(perms.filter(content_type__app_label=code))
        elif code.endswith("*"):
            result.update(perms.filter(content_type__app_label=app, codename__startswith=code[:-1]))
        else:
            found = perms.filter(content_type__app_label=app, codename=code)
            if not found:
                raise ValueError(f"Unknown permission {spec}")
            result.update(found)
    return result


class Command(BaseCommand):
    help = "Seed roles and default church data."

    @transaction.atomic
    def handle(self, *args, **options):
        Branch.default()
        ChurchSettings.load()

        for name, specs in ROLES.items():
            role, _ = Role.objects.get_or_create(name=name)
            role.permissions.set(resolve_permissions(specs))
        if options["verbosity"]:
            self.stdout.write(f"Roles: {', '.join(ROLES)}")

        funds = {}
        for name, code, desc, restricted in FUNDS:
            funds[code], _ = Fund.objects.get_or_create(
                code=code, defaults={"name": name, "description": desc, "is_restricted": restricted}
            )
        for name, code, needs_member in INCOME_TYPES:
            IncomeType.objects.get_or_create(
                name=name,
                defaults={"default_fund": funds[code], "requires_member": needs_member, "is_tithe": name == "Tithe",
                          "allow_online": name in ONLINE_TYPES},
            )
        for name in OCCASIONS:
            Occasion.objects.get_or_create(name=name, year=None)
        for name in EXPENSE_CATEGORIES:
            ExpenseCategory.objects.get_or_create(name=name)
        for name, kind in ACCOUNTS:
            PaymentAccount.objects.get_or_create(name=name, defaults={"kind": kind, "opening_balance": Decimal("0")})
        for rank, name in enumerate(CHURCH_POSITIONS, start=1):
            Position.objects.get_or_create(name=name, scope=Position.Scope.CHURCH, defaults={"rank": rank * 10})
        for rank, name in enumerate(GROUP_POSITIONS, start=1):
            Position.objects.get_or_create(name=name, scope=Position.Scope.GROUP, defaults={"rank": rank * 10})
        for name, gtype in GROUPS:
            Group.objects.get_or_create(name=name, defaults={"group_type": gtype})
        for name, capacity in FACILITIES:
            Facility.objects.get_or_create(name=name, defaults={"capacity": capacity})
        for name, life in ASSET_CATEGORIES:
            AssetCategory.objects.get_or_create(name=name, defaults={"useful_life_years": life})
        for name, (group_name, positions) in TEAMS.items():
            team, created = Team.objects.get_or_create(name=name, defaults={"group": Group.objects.filter(name=group_name).first()})
            if created:
                for order, (pos, needed) in enumerate(positions):
                    RosterPosition.objects.create(team=team, name=pos, needed=needed, order=order)
        if options["verbosity"]:
            self.stdout.write(self.style.SUCCESS("Church data is ready."))
