"""ربات واتساپ مبتنی بر Playwright و مدیر چند اکانت.

این ماژول یک حلقه رویداد asyncio اختصاصی در یک ترد پس‌زمینه اجرا می‌کند و تمام
عملیات مرورگر را به‌صورت thread-safe در همان حلقه انجام می‌دهد.
"""

from __future__ import annotations

import asyncio
import atexit
import base64
import logging
import os
import random
import threading
import time
from pathlib import Path

from asgiref.sync import sync_to_async
from django.conf import settings
from playwright.async_api import async_playwright

from core.models import AutoReply, Settings
from core.phone import PhoneError, normalize_phone
from core.services.autoreply import find_matching_reply

logger = logging.getLogger("core.bot")

WHATSAPP_URL = "https://web.whatsapp.com"

# انتخابگرهای چندلایه برای مقاومت در برابر تغییرات رابط وب واتساپ
CONNECTED_SELECTORS = [
    "#pane-side",
    'div[aria-label="Chat list"]',
    'div[data-testid="chat-list"]',
    'div[role="grid"]',
    'header [data-testid="chat-list-header"]',
]
COMPOSER_SELECTORS = [
    'footer div[contenteditable="true"][data-tab="10"]',
    'div[contenteditable="true"][data-tab="10"]',
    'footer div[contenteditable="true"]',
]
INVALID_TEXT_MARKERS = [
    "phone number shared via url is invalid",
    "شماره تلفن به اشتراک گذاشته شده از طریق آدرس اینترنتی نامعتبر است",
    "شماره تلفن نامعتبر",
]


class WhatsAppBot:
    def __init__(
        self,
        session_name: str,
        headless: bool = True,
        simulate_typing: bool = True,
        typing_delay_min: int = 20,
        typing_delay_max: int = 90,
    ):
        self.session_name = session_name
        base_dir = Path(getattr(settings, "WHATSAPP_PROFILES_DIR", settings.BASE_DIR / "chrome_profiles"))
        self.profile_path = base_dir / session_name
        self.profile_path.mkdir(parents=True, exist_ok=True)

        self.headless = headless
        self.simulate_typing = simulate_typing
        self.typing_delay_min = max(0, int(typing_delay_min))
        self.typing_delay_max = max(self.typing_delay_min, int(typing_delay_max))

        self.browser = None
        self.context = None
        self.page = None
        self.playwright = None
        self._is_logged_in = False
        self.lock = asyncio.Lock()
        self._listener_task = None
        self._stop_event = threading.Event()

    # ------------------------------------------------------------------ راه‌اندازی
    async def setup_driver(self):
        self.playwright = await async_playwright().start()
        try:
            self.context = await self.playwright.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_path),
                headless=self.headless,
                viewport={"width": 1366, "height": 860},
                locale="en-US",
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
                ),
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-notifications",
                    "--disable-popup-blocking",
                ],
                ignore_default_args=["--enable-automation"],
            )
        except Exception as exc:  # معمولاً نبودن مرورگر Chromium
            await self._cleanup_playwright()
            raise RuntimeError(
                "اجرای مرورگر Chromium با خطا مواجه شد. "
                "لطفاً یک‌بار دستور «playwright install chromium» را اجرا کنید. "
                f"جزئیات: {exc}"
            ) from exc

        self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()
        self.page.set_default_timeout(30000)
        await self.page.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
        )

    async def _cleanup_playwright(self):
        if self.playwright:
            try:
                await self.playwright.stop()
            except Exception:
                pass
            self.playwright = None

    # ------------------------------------------------------------------ QR و اتصال
    async def get_qr_code(self, timeout: int = 25):
        """گرفتن QR به‌صورت base64 یا برگرداندن CONNECTED در صورت ورود قبلی."""
        try:
            if self.page is None or self.page.is_closed():
                await self.setup_driver()
            if "web.whatsapp.com" not in (self.page.url or ""):
                await self.page.goto(WHATSAPP_URL, wait_until="domcontentloaded", timeout=60000)

            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if await self._is_logged_in():
                    self._is_logged_in = True
                    return "CONNECTED"

                for selector in (
                    'div[data-ref] canvas',
                    'canvas[aria-label*="Scan"]',
                    'canvas[aria-label*="کد"]',
                    "canvas",
                ):
                    try:
                        qr = await self.page.query_selector(selector)
                        if qr and await qr.is_visible():
                            await asyncio.sleep(1.2)
                            shot = await qr.screenshot()
                            return base64.b64encode(shot).decode("utf-8")
                    except Exception:
                        continue
                await asyncio.sleep(1.0)
            return "ERROR"
        except Exception as exc:
            logger.exception("خطا در دریافت QR: %s", exc)
            return "ERROR"

    async def _is_logged_in(self) -> bool:
        if self.page is None or self.page.is_closed():
            return False
        for selector in CONNECTED_SELECTORS:
            try:
                element = await self.page.query_selector(selector)
                if element and await element.is_visible():
                    return True
            except Exception:
                continue
        return False

    # ------------------------------------------------------------------ ارسال پیام
    async def _find_composer(self, timeout: int = 30000):
        deadline = time.monotonic() + timeout / 1000
        while time.monotonic() < deadline:
            for selector in COMPOSER_SELECTORS:
                try:
                    element = await self.page.query_selector(selector)
                    if element and await element.is_visible():
                        return element
                except Exception:
                    continue
            await asyncio.sleep(0.4)
        return None

    async def _type_into(self, element, text: str):
        """تایپ متن با شبیه‌سازی رفتار انسانی و پشتیبانی از خطوط جدید."""
        await element.click()
        lines = (text or "").split("\n")
        for line_index, line in enumerate(lines):
            if line_index > 0:
                await self.page.keyboard.press("Shift+Enter")
            if not line:
                continue
            if self.simulate_typing:
                for char in line:
                    await self.page.keyboard.type(char)
                    delay_ms = random.uniform(self.typing_delay_min, self.typing_delay_max)
                    if delay_ms > 0:
                        await asyncio.sleep(delay_ms / 1000)
            else:
                await self.page.keyboard.insert_text(line)

    async def send_message(self, phone, message: str, image_path: str | None = None) -> str:
        async with self.lock:
            try:
                try:
                    clean_phone = normalize_phone(phone)
                except PhoneError:
                    return "INVALID"

                url = f"https://web.whatsapp.com/send?phone={clean_phone}"
                await self.page.goto(url, wait_until="domcontentloaded", timeout=60000)

                composer = await self._find_composer(timeout=45000)
                if composer is None:
                    try:
                        content = (await self.page.content()).lower()
                    except Exception:
                        content = ""
                    if any(marker in content for marker in INVALID_TEXT_MARKERS):
                        return "INVALID"
                    return "FAILED"

                await asyncio.sleep(random.uniform(1.0, 2.0))

                if image_path and os.path.exists(image_path):
                    if not await self._send_image(image_path, message):
                        return "FAILED"
                else:
                    await self._type_into(composer, message or "")
                    await asyncio.sleep(random.uniform(0.6, 1.2))
                    await self.page.keyboard.press("Enter")

                # اطمینان از ارسال: کادر متن باید خالی شده باشد
                await asyncio.sleep(random.uniform(2.0, 3.5))
                try:
                    remaining = (await composer.inner_text()).strip() if await composer.is_visible() else ""
                except Exception:
                    remaining = ""
                if remaining and message and remaining.strip() == message.strip():
                    # تلاش مجدد برای ارسال
                    try:
                        await self.page.keyboard.press("Enter")
                        await asyncio.sleep(1.5)
                    except Exception:
                        pass
                    return "FAILED"
                return "SENT"
            except Exception as exc:
                logger.exception("خطا در ارسال پیام به %s: %s", phone, exc)
                return "FAILED"

    async def _send_image(self, image_path: str, caption: str) -> bool:
        try:
            attach_btn = await self.page.wait_for_selector(
                'div[title="Attach"], span[data-icon="plus"], span[data-icon="plus-rounded"], '
                'button[aria-label*="Attach"]',
                timeout=15000,
            )
            await attach_btn.click()
            await asyncio.sleep(0.8)

            # روش اول: استفاده مستقیم از input مخفی فایل
            try:
                await self.page.set_input_files(
                    'input[type="file"][accept*="image"]', image_path, timeout=8000
                )
            except Exception:
                async with self.page.expect_file_chooser(timeout=10000) as fc_info:
                    await self.page.click(
                        'span[data-icon="attach-image"], li button:has-text("Photos"), '
                        'button:has-text("Photos")'
                    )
                chooser = await fc_info.value
                await chooser.set_files(image_path)

            caption_box = None
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline and caption_box is None:
                for selector in COMPOSER_SELECTORS + ['div[contenteditable="true"]']:
                    try:
                        element = await self.page.query_selector(selector)
                        if element and await element.is_visible():
                            caption_box = element
                            break
                    except Exception:
                        continue
                if caption_box is None:
                    await asyncio.sleep(0.4)

            if caption:
                if caption_box is not None:
                    await self._type_into(caption_box, caption)
                else:
                    return False
                await asyncio.sleep(0.8)
            await self.page.keyboard.press("Enter")
            await asyncio.sleep(1.5)
            return True
        except Exception as exc:
            logger.exception("خطا در ارسال تصویر: %s", exc)
            return False

    # ------------------------------------------------------------------ پاسخ خودکار
    async def _settings_snapshot(self):
        return await sync_to_async(_get_settings_values, thread_sensitive=True)()

    async def _match_reply(self, text: str):
        return await sync_to_async(_match_reply_sync, thread_sensitive=True)(text)

    async def listen_for_messages(self):
        """پایش پیام‌های خوانده‌نشده و پاسخ خودکار بر اساس قواعد تعریف‌شده."""
        reply_cooldown: dict[str, float] = {}
        try:
            while not self._stop_event.is_set():
                try:
                    if self.page is None or self.page.is_closed():
                        break
                    settings_data = await self._settings_snapshot()
                    if not settings_data["auto_reply_enabled"]:
                        await asyncio.sleep(10)
                        continue

                    async with self.lock:
                        unread_selector = (
                            'span[aria-label*="unread"], span[aria-label*="پیام نخوانده"], '
                            'span[aria-label*="پیام خوانده‌نشده"]'
                        )
                        unreads = await self.page.query_selector_all(unread_selector)
                        if unreads:
                            await unreads[0].click()
                            await asyncio.sleep(1.5)
                            incoming = await self.page.query_selector_all(
                                ".message-in, div.message-in, [data-testid='msg-in']"
                            )
                            if incoming:
                                last_msg = incoming[-1]
                                text_el = await last_msg.query_selector("span.selectable-text")
                                if text_el:
                                    incoming_text = (await text_el.inner_text()).strip()
                                    chat_key = incoming_text[:200]
                                    now = time.monotonic()
                                    cooldown = max(10, int(settings_data["auto_reply_cooldown"]))
                                    last = reply_cooldown.get(chat_key, 0)
                                    if incoming_text and now - last >= cooldown:
                                        reply = await self._match_reply(incoming_text)
                                        if reply is not None:
                                            composer = await self._find_composer(timeout=10000)
                                            if composer is not None:
                                                await self._type_into(composer, reply.response)
                                                await asyncio.sleep(0.8)
                                                await self.page.keyboard.press("Enter")
                                                reply_cooldown[chat_key] = now
                                                logger.info(
                                                    "پاسخ خودکار ارسال شد (کلیدواژه: %s)", reply.keyword
                                                )
                except Exception as exc:
                    if "Target closed" in str(exc) or "has been closed" in str(exc):
                        break
                    logger.warning("خطا در حلقه پاسخ خودکار: %s", exc)

                await asyncio.sleep(8)
        except Exception as exc:
            logger.exception("خطای مهلک در شنونده پیام‌ها: %s", exc)

    def start_listener(self):
        if self._listener_task is None or self._listener_task.done():
            self._listener_task = asyncio.create_task(self.listen_for_messages())
        return self._listener_task

    async def close(self):
        self._stop_event.set()
        if self._listener_task and not self._listener_task.done():
            self._listener_task.cancel()
            try:
                await self._listener_task
            except (asyncio.CancelledError, Exception):
                pass
        try:
            if self.context:
                await self.context.close()
        except Exception:
            pass
        try:
            if self.playwright:
                await self.playwright.stop()
        except Exception:
            pass
        self.context = None
        self.page = None
        self.playwright = None


# ---------------------------------------------------------------------- توابع همگام با دیتابیس
def _get_settings_values() -> dict:
    s = Settings.get_solo()
    return {
        "headless": s.headless,
        "simulate_typing": s.simulate_typing,
        "typing_delay_min": s.typing_delay_min,
        "typing_delay_max": s.typing_delay_max,
        "auto_reply_enabled": s.auto_reply_enabled,
        "auto_reply_cooldown": s.auto_reply_cooldown,
    }


def _match_reply_sync(text: str):
    replies = list(AutoReply.objects.filter(is_active=True).order_by("priority", "-created_at"))
    return find_matching_reply(text, replies)


class BotManager:
    """مدیریت نمونه‌های ربات در یک حلقه asyncio مشترک."""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(BotManager, cls).__new__(cls)
                cls._instance.bots = {}
                cls._instance._pending = {}
                cls._instance.loop = None
                cls._instance.thread = None
                cls._instance._loop_ready = threading.Event()
                cls._instance._start_lock = threading.Lock()
                cls._instance._cancelled = set()
            return cls._instance

    def start_loop(self):
        if self.thread is not None and self.thread.is_alive():
            return
        with self._start_lock:
            if self.thread is not None and self.thread.is_alive():
                return
            self._loop_ready.clear()
            self.loop = asyncio.new_event_loop()
            self.thread = threading.Thread(target=self._run_event_loop, name="whatsapp-bot-loop", daemon=True)
            self.thread.start()
            self._loop_ready.wait(timeout=5)

    def _run_event_loop(self):
        asyncio.set_event_loop(self.loop)
        self._loop_ready.set()
        try:
            self.loop.run_forever()
        finally:
            pending = asyncio.all_tasks(self.loop)
            for task in pending:
                task.cancel()
            try:
                self.loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            except Exception:
                pass

    def run_async(self, coro):
        self.start_loop()
        return asyncio.run_coroutine_threadsafe(coro, self.loop)

    def is_bot_loaded(self, account_pk: int) -> bool:
        return int(account_pk) in self.bots

    async def _add_bot(self, account_pk: int, session_name: str):
        if account_pk in self.bots:
            return self.bots[account_pk]

        config = await sync_to_async(_get_settings_values, thread_sensitive=True)()
        bot = WhatsAppBot(
            session_name,
            headless=config["headless"],
            simulate_typing=config["simulate_typing"],
            typing_delay_min=config["typing_delay_min"],
            typing_delay_max=config["typing_delay_max"],
        )
        try:
            await bot.setup_driver()
        except Exception:
            bot = None
            raise
        if account_pk in self._cancelled:
            self._cancelled.discard(account_pk)
            await bot.close()
            return None
        self.bots[account_pk] = bot
        bot.start_listener()
        logger.info("ربات اکانت %s با سشن %s راه‌اندازی شد.", account_pk, session_name)
        return bot

    def get_bot(self, account_pk: int, session_name: str | None = None, timeout: int = 60):
        """دریافت ربات فعال؛ در صورت نبودن و ارائه نام سشن، آن را ایجاد می‌کند."""
        account_pk = int(account_pk)
        if account_pk in self.bots:
            return self.bots[account_pk]
        if not session_name:
            return None

        with self._lock:
            pending = self._pending.get(account_pk)
            if pending is None:
                future = self.run_async(self._add_bot(account_pk, session_name))
                self._pending[account_pk] = future
                pending = future

        try:
            bot = pending.result(timeout=timeout)
            with self._lock:
                if self._pending.get(account_pk) is pending:
                    self._pending.pop(account_pk, None)
            return bot
        except Exception as exc:
            with self._lock:
                if self._pending.get(account_pk) is pending:
                    self._pending.pop(account_pk, None)
            logger.exception("خطا در راه‌اندازی ربات اکانت %s: %s", account_pk, exc)
            raise

    async def _remove_bot(self, account_pk: int):
        pending = self._pending.pop(account_pk, None)
        self._cancelled.add(account_pk)
        if pending is not None:
            try:
                bot_from_pending = await asyncio.wrap_future(pending)
                if bot_from_pending:
                    await bot_from_pending.close()
            except Exception:
                pass
        bot = self.bots.pop(account_pk, None)
        if bot:
            await bot.close()
            logger.info("ربات اکانت %s قطع شد.", account_pk)
        self._cancelled.discard(account_pk)

    def disconnect_bot(self, account_pk: int):
        account_pk = int(account_pk)
        if account_pk in self.bots or account_pk in self._pending:
            if self.loop and self.loop.is_running():
                future = self.run_async(self._remove_bot(account_pk))
                try:
                    future.result(timeout=15)
                except Exception:
                    pass
            else:
                self.bots.pop(account_pk, None)
                self._pending.pop(account_pk, None)

    def shutdown(self):
        for account_pk in list(self.bots.keys()):
            try:
                self.disconnect_bot(account_pk)
            except Exception:
                pass
        if self.loop and self.loop.is_running():
            self.loop.call_soon_threadsafe(self.loop.stop)


bot_manager = BotManager()
atexit.register(bot_manager.shutdown)
