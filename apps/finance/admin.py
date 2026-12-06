from django.contrib import admin

from .models import Expense, ExpenseCategory, Fund, IncomeEntry, IncomeType, Occasion, PaymentAccount, Programme


@admin.register(IncomeEntry)
class IncomeEntryAdmin(admin.ModelAdmin):
    list_display = ["receipt_no", "date", "income_type", "amount", "member", "is_reversed"]
    list_filter = ["income_type", "fund", "is_reversed"]
    search_fields = ["receipt_no", "member__last_name", "payer_name"]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ["voucher_no", "date", "payee", "amount", "status"]
    list_filter = ["status", "category"]

    def has_delete_permission(self, request, obj=None):
        return False


for model in (Fund, IncomeType, Occasion, PaymentAccount, ExpenseCategory, Programme):
    admin.site.register(model)
