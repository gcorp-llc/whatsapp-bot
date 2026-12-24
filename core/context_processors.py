"""اطلاعات مشترک مورد نیاز قالب‌ها (نوار کناری و وضعیت کمپین)."""

from django.db import DatabaseError

from .models import Campaign, Contact, MessageTemplate, Settings, WhatsAppAccount


def global_context(request):
    try:
        campaign = Campaign.get_default()
        settings_obj = Settings.get_solo()
        return {
            "nav_pending_count": Contact.objects.filter(status="pending").count(),
            "nav_connected_accounts": WhatsAppAccount.objects.filter(status="connected").count(),
            "nav_accounts_count": WhatsAppAccount.objects.count(),
            "nav_templates_count": MessageTemplate.objects.filter(is_active=True).count(),
            "current_campaign": campaign,
            "global_settings": settings_obj,
        }
    except (DatabaseError, Exception):
        return {
            "nav_pending_count": 0,
            "nav_connected_accounts": 0,
            "nav_accounts_count": 0,
            "nav_templates_count": 0,
            "current_campaign": None,
            "global_settings": None,
        }
