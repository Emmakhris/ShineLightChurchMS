from django.contrib import admin

from .models import Event, EventRegistration, Facility

admin.site.register(Facility)
admin.site.register(EventRegistration)


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ["title", "start", "end", "facility", "status"]
    list_filter = ["category", "status", "facility"]
