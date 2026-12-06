from django.contrib import admin

from .models import AuditLog, Branch, ChurchSettings


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ["name", "location", "is_head_office"]


@admin.register(ChurchSettings)
class ChurchSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not ChurchSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ["timestamp", "user", "action", "model", "object_repr"]
    list_filter = ["action", "model"]
    search_fields = ["object_repr", "user__username", "note"]
    readonly_fields = [f.name for f in AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
