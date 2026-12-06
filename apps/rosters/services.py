"""Filling rosters fairly: people who have served least recently go first."""
from collections import Counter

from django.db import transaction
from django.db.models import Max

from .models import Duty, Unavailability


@transaction.atomic
def auto_fill(team, services):
    """Fills empty places on the team's positions for each service. Returns (filled, unfilled) counts.

    Skips anyone away that day, anyone already serving at that service, and spreads duties so the
    person who served longest ago (or least often) is chosen first.
    """
    volunteers = list(team.volunteers())
    if not volunteers:
        return 0, sum(p.needed for p in team.positions.all()) * len(services)
    last_served = dict(
        Duty.objects.filter(member__in=volunteers).values_list("member").annotate(last=Max("service__date"))
    )
    load = Counter(Duty.objects.filter(member__in=volunteers, position__team=team).values_list("member", flat=True))
    filled = unfilled = 0
    for service in sorted(services, key=lambda s: (s.date, s.time or 0)):
        away = set(Unavailability.objects.covering(service.date).values_list("member", flat=True))
        busy = set(service.duties.exclude(status=Duty.Status.DECLINED).values_list("member", flat=True))
        for position in team.positions.all():
            have = service.duties.filter(position=position).exclude(status=Duty.Status.DECLINED).count()
            for _ in range(max(position.needed - have, 0)):
                choices = [m for m in volunteers if m.pk not in away and m.pk not in busy]
                if not choices:
                    unfilled += 1
                    continue
                choices.sort(key=lambda m: (load[m.pk], last_served.get(m.pk) or service.date.replace(year=1900), m.pk))
                pick = choices[0]
                Duty.objects.create(service=service, position=position, member=pick)
                busy.add(pick.pk)
                load[pick.pk] += 1
                last_served[pick.pk] = service.date
                filled += 1
    return filled, unfilled
