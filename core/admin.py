from django.contrib import admin
from .models import WhatsAppAccount, Contact, MessageTemplate, MessageLog, Settings

@admin.register(WhatsAppAccount)
class WhatsAppAccountAdmin(admin.ModelAdmin):
    list_display = ('name', 'phone', 'status', 'last_used')

@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ('name', 'phone', 'status', 'sent_at')
    list_filter = ('status',)
    search_fields = ('name', 'phone')

@admin.register(MessageTemplate)
class MessageTemplateAdmin(admin.ModelAdmin):
    list_display = ('content_excerpt',)

    def content_excerpt(self, obj):
        return obj.content[:100]

@admin.register(MessageLog)
class MessageLogAdmin(admin.ModelAdmin):
    list_display = ('contact', 'status', 'timestamp', 'account')

@admin.register(Settings)
class SettingsAdmin(admin.ModelAdmin):
    list_display = ('min_delay', 'max_delay', 'max_messages_per_day')
