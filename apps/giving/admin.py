from django.contrib import admin

from .models import OnlinePayment


@admin.register(OnlinePayment)
class OnlinePaymentAdmin(admin.ModelAdmin):
    list_display = ["reference", "created_at", "payer_name", "purpose", "amount", "status"]
    list_filter = ["status", "purpose", "provider"]
    search_fields = ["reference", "payer_name", "provider_txn"]
    readonly_fields = [f.name for f in OnlinePayment._meta.fields]

    def has_add_permission(self, request):
        return False
