from django.contrib import admin

from .models import (
    AutoReply,
    Campaign,
    Contact,
    MessageLog,
    MessageTemplate,
    Settings,
    WhatsAppAccount,
)


@admin.register(WhatsAppAccount)
class WhatsAppAccountAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "status", "is_active", "last_used", "last_connected_at")
    list_filter = ("status", "is_active")
    search_fields = ("name", "phone")


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "status", "sent_at", "created_at")
    list_filter = ("status",)
    search_fields = ("name", "phone")


@admin.register(MessageTemplate)
class MessageTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "content_excerpt", "is_active", "created_at")
    list_filter = ("is_active",)

    @admin.display(description="متن پیام")
    def content_excerpt(self, obj):
        return obj.content[:100]


@admin.register(AutoReply)
class AutoReplyAdmin(admin.ModelAdmin):
    list_display = ("keyword", "match_type", "priority", "is_active")
    list_filter = ("match_type", "is_active")
    search_fields = ("keyword", "response")


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ("name", "status", "started_at", "finished_at", "updated_at")
    list_filter = ("status",)


@admin.register(MessageLog)
class MessageLogAdmin(admin.ModelAdmin):
    list_display = ("contact", "status", "account", "timestamp")
    list_filter = ("status",)
    search_fields = ("contact__name", "contact__phone")


@admin.register(Settings)
class SettingsAdmin(admin.ModelAdmin):
    list_display = ("min_delay", "max_delay", "max_messages_per_day", "working_hours_start", "working_hours_end")
