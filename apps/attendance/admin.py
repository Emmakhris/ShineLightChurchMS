from django.contrib import admin

from .models import AttendanceRecord, HeadCount, Meeting, Visitor


@admin.register(Meeting)
class MeetingAdmin(admin.ModelAdmin):
    list_display = ["title", "meeting_type", "date", "group"]
    list_filter = ["meeting_type"]


admin.site.register(HeadCount)
admin.site.register(AttendanceRecord)
admin.site.register(Visitor)
