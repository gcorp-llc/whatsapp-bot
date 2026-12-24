"""منطق تطبیق پاسخ‌های خودکار با پیام‌های ورودی."""

from __future__ import annotations

from core.models import AutoReply


def find_matching_reply(text: str, replies=None):
    """اولین پاسخ فعال که با متن ورودی تطبیق دارد را برمی‌گرداند.

    پاسخ‌ها به ترتیب اولویت (priority) بررسی می‌شوند.
    """
    if replies is None:
        replies = AutoReply.objects.filter(is_active=True).order_by("priority", "-created_at")
    for reply in replies:
        if reply.is_active and reply.matches(text):
            return reply
    return None
