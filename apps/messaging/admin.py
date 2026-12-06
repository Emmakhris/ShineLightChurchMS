from django.contrib import admin

from .models import Message, MessageRecipient


class RecipientInline(admin.TabularInline):
    model = MessageRecipient
    extra = 0
    readonly_fields = ["member", "name", "to", "status", "error", "provider_ref"]


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ["created_at", "channel", "kind", "audience", "sent_count", "failed_count"]
    inlines = [RecipientInline]
