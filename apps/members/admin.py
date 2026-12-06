from django.contrib import admin

from .models import Group, GroupMembership, Household, LeadershipAssignment, Member, Position


class GroupMembershipInline(admin.TabularInline):
    model = GroupMembership
    extra = 0
    autocomplete_fields = ["member"]


@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    list_display = ["member_no", "full_name", "gender", "phone", "status"]
    list_filter = ["status", "gender"]
    search_fields = ["first_name", "last_name", "phone", "member_no"]


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ["name", "group_type", "is_active"]
    inlines = [GroupMembershipInline]


admin.site.register(Household)
admin.site.register(Position)
admin.site.register(LeadershipAssignment)
