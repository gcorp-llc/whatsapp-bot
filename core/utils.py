"""سازگاری با نسخه‌های قبلی: دسترسی به ربات از مسیر core.utils."""

from .services.bot import (  # noqa: F401
    BotManager,
    WhatsAppBot,
    bot_manager,
)

__all__ = ["WhatsAppBot", "BotManager", "bot_manager"]
