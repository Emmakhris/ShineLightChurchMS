from django.contrib import admin

from .models import Duty, Position, Service, Team, Unavailability

for model in (Team, Position, Service, Duty, Unavailability):
    admin.site.register(model)
