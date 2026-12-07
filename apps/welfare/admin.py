from django.contrib import admin

from .models import WelfareClaim, WelfareContribution, WelfareMember


@admin.register(WelfareMember)
class WelfareMemberAdmin(admin.ModelAdmin):
    list_display = ["member", "start_month", "is_active"]
    search_fields = ["member__first_name", "member__last_name"]


admin.site.register(WelfareContribution)
admin.site.register(WelfareClaim)
