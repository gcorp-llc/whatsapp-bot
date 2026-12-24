"""موتور اجرای کمپین ارسال انبوه با کنترل نرخ، ساعات کاری و ضدبلاک."""

from __future__ import annotations

import logging
import random
import threading
import time
from datetime import timedelta

from django.db import close_old_connections, connection
from django.utils import timezone

from core.models import (
    Campaign,
    Contact,
    MessageLog,
    MessageTemplate,
    Settings,
    WhatsAppAccount,
)
from core.services.bot import bot_manager

logger = logging.getLogger("core.campaign")

_state_lock = threading.Lock()
_stop_event = threading.Event()
_worker_thread: threading.Thread | None = None


def is_worker_running() -> bool:
    with _state_lock:
        return _worker_thread is not None and _worker_thread.is_alive()


def interruptible_sleep(seconds: float, chunk: float = 1.0) -> bool:
    """خواب قابل قطع؛ در صورت درخواست توقف True برمی‌گرداند."""
    end = time.monotonic() + max(0, seconds)
    while time.monotonic() < end:
        if _stop_event.is_set():
            return True
        time.sleep(min(chunk, max(0, end - time.monotonic())))
    return _stop_event.is_set()


def reset_stuck_campaigns():
    """کمپین‌هایی که به‌اشتباه در وضعیت running مانده‌اند را متوقف می‌کند."""
    Campaign.objects.filter(status="running").update(status="paused")


def start_campaign_worker() -> tuple[bool, str]:
    global _worker_thread
    with _state_lock:
        if _worker_thread is not None and _worker_thread.is_alive():
            return False, "کمپین در حال اجرا است."

        campaign = Campaign.get_default()
        settings = Settings.get_solo()

        if not Contact.objects.filter(status="pending").exists():
            return False, "مخاطب در انتظاری برای ارسال وجود ندارد."
        if not WhatsAppAccount.objects.filter(status="connected", is_active=True).exists():
            return False, "هیچ اکانت متصل و فعالی وجود ندارد. ابتدا یک اکانت را متصل کنید."
        if not MessageTemplate.objects.filter(is_active=True).exists():
            return False, "حداقل یک قالب پیام فعال تعریف کنید."

        campaign.mark_running()
        _stop_event.clear()
        _worker_thread = threading.Thread(
            target=_run_campaign_loop, name="whatsapp-campaign", daemon=True
        )
        _worker_thread.start()
        logger.info("کمپین شروع شد (حداکثر %s پیام در ساعت).", settings.max_messages_per_hour)
        return True, "کمپین با موفقیت شروع شد."


def stop_campaign_worker() -> str:
    _stop_event.set()
    campaign = Campaign.get_default()
    if campaign.status == "running":
        campaign.mark_paused()
    return "کمپین متوقف شد."


def _quota_usage(settings: Settings) -> tuple[int, int]:
    now = timezone.now()
    hour_ago = now - timedelta(hours=1)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    sent_this_hour = MessageLog.objects.filter(status="sent", timestamp__gte=hour_ago).count()
    sent_today = MessageLog.objects.filter(status="sent", timestamp__gte=day_start).count()
    return sent_this_hour, sent_today


def _choose_account():
    """انتخاب اکانت متصل با کمترین استفاده اخیر (توزیع متعادل)."""
    accounts = list(
        WhatsAppAccount.objects.filter(status="connected", is_active=True).order_by(
            "last_used", "id"
        )
    )
    if not accounts:
        return None
    # کمی تصادفی‌سازی بین دو گزینه کم‌استفاده‌تر برای شبیه‌سازی رفتار طبیعی
    pool = accounts[: max(1, min(2, len(accounts)))]
    return random.choice(pool)


def _run_campaign_loop():
    campaign = Campaign.get_default()
    settings = Settings.get_solo()
    sent_in_batch = 0

    try:
        while not _stop_event.is_set():
            close_old_connections()
            campaign.refresh_from_db()
            if campaign.status != "running":
                break

            settings = Settings.get_solo()

            contact = Contact.objects.filter(status="pending").order_by("id").first()
            if not contact:
                campaign.mark_completed()
                logger.info("کمپین تکمیل شد؛ همه مخاطبین پردازش شدند.")
                break

            # بررسی ساعات کاری
            current_hour = timezone.localtime().hour
            if not (settings.working_hours_start <= current_hour < settings.working_hours_end):
                logger.info("خارج از ساعات کاری (%s)؛ مکث کوتاه.", current_hour)
                if interruptible_sleep(60):
                    break
                continue

            # بررسی سهمیه ساعتی و روزانه
            sent_this_hour, sent_today = _quota_usage(settings)
            if sent_this_hour >= settings.max_messages_per_hour:
                logger.info("سهمیه ساعتی پر شد (%s)؛ مکث.", sent_this_hour)
                if interruptible_sleep(60):
                    break
                continue
            if sent_today >= settings.max_messages_per_day:
                logger.info("سهمیه روزانه پر شد (%s)؛ مکث.", sent_today)
                if interruptible_sleep(300):
                    break
                continue

            account = _choose_account()
            if account is None:
                campaign.mark_paused("هیچ اکانت متصل و فعالی وجود ندارد.")
                break

            try:
                bot = bot_manager.get_bot(account.pk, account.session_path)
            except Exception as exc:
                logger.exception("خطا در آماده‌سازی اکانت %s: %s", account.name, exc)
                account.mark_disconnected()
                if interruptible_sleep(5):
                    break
                continue

            if not bot:
                if interruptible_sleep(5):
                    break
                continue

            templates = list(MessageTemplate.objects.filter(is_active=True))
            if not templates:
                campaign.mark_paused("هیچ قالب پیام فعالی وجود ندارد.")
                break

            template = random.choice(templates)
            message = template.render_for(contact)
            image_path = template.image.path if template.image else None

            try:
                future = bot_manager.run_async(bot.send_message(contact.phone, message, image_path))
                status = future.result(timeout=150)
            except Exception as exc:
                logger.exception("خطای ارسال به %s: %s", contact.phone, exc)
                status = "FAILED"
                error_message = str(exc)
            else:
                error_message = ""

            now = timezone.now()
            if status == "SENT":
                contact.status = "sent"
                contact.sent_at = now
                contact.save(update_fields=["status", "sent_at", "updated_at"])
                MessageLog.objects.create(
                    contact=contact,
                    account=account,
                    template=template,
                    campaign=campaign,
                    status="sent",
                )
                account.last_used = now
                account.save(update_fields=["last_used", "updated_at"])
                sent_in_batch += 1

                delay = random.randint(min(settings.min_delay, settings.max_delay), max(settings.min_delay, settings.max_delay))
                if settings.batch_size and sent_in_batch % settings.batch_size == 0:
                    delay = random.randint(
                        min(settings.long_break_min, settings.long_break_max),
                        max(settings.long_break_min, settings.long_break_max),
                    )
                    logger.info("استراحت طولانی بعد از %s پیام: %s ثانیه", sent_in_batch, delay)
                if interruptible_sleep(delay):
                    break
            elif status == "INVALID":
                contact.status = "invalid"
                contact.save(update_fields=["status", "updated_at"])
                MessageLog.objects.create(
                    contact=contact,
                    account=account,
                    template=template,
                    campaign=campaign,
                    status="invalid",
                    error_message="شماره تلفن نامعتبر است.",
                )
                if interruptible_sleep(2):
                    break
            else:
                contact.status = "failed"
                contact.save(update_fields=["status", "updated_at"])
                MessageLog.objects.create(
                    contact=contact,
                    account=account,
                    template=template,
                    campaign=campaign,
                    status="failed",
                    error_message=error_message or "خطا در ارسال پیام",
                )
                if interruptible_sleep(30):
                    break

    except Exception as exc:  # خطای پیش‌بینی‌نشده
        logger.exception("خطای کمپین: %s", exc)
        try:
            campaign.refresh_from_db()
            campaign.mark_paused(str(exc))
        except Exception:
            pass
    finally:
        try:
            campaign.refresh_from_db()
            if campaign.status == "running" and _stop_event.is_set():
                campaign.mark_paused()
        except Exception:
            pass
        close_old_connections()
        try:
            connection.close()
        except Exception:
            pass
        logger.info("حلقه کمپین پایان یافت.")
