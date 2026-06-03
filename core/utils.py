import os
import asyncio
import random
import base64
import threading
from playwright.async_api import async_playwright
from django.conf import settings
from .models import AutoReply

class WhatsAppBot:
    def __init__(self, session_name):
        self.session_name = session_name
        self.profile_path = os.path.join(settings.BASE_DIR, 'chrome_profiles', session_name)
        if not os.path.exists(self.profile_path):
            os.makedirs(self.profile_path)

        self.browser = None
        self.context = None
        self.page = None
        self.playwright = None
        self._is_logged_in = False
        self.lock = asyncio.Lock()

    async def setup_driver(self):
        self.playwright = await async_playwright().start()
        # Launch persistent context with the profile path
        self.context = await self.playwright.chromium.launch_persistent_context(
            user_data_dir=self.profile_path,
            headless=True,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ]
        )
        self.page = await self.context.new_page()
        # Set a common user agent
        await self.page.set_extra_http_headers({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        })

    async def get_qr_code(self):
        """Captures the QR code as a base64 string or returns 'CONNECTED' if already logged in"""
        try:
            if self.page.url == "about:blank":
                await self.page.goto("https://web.whatsapp.com")

            # Check if we're already logged in
            try:
                # Look for the search box or main chat list
                await self.page.wait_for_selector('div[data-tab="3"], div[contenteditable="true"]', timeout=15000)
                self._is_logged_in = True
                return "CONNECTED"
            except:
                # Not logged in, look for QR code canvas
                try:
                    qr_canvas = await self.page.wait_for_selector("canvas", timeout=10000)
                    await asyncio.sleep(2)  # Wait for QR to fully load
                    screenshot_bytes = await qr_canvas.screenshot()
                    return base64.b64encode(screenshot_bytes).decode('utf-8')
                except:
                    return "ERROR"
        except Exception as e:
            print(f"Error getting QR: {e}")
            return "ERROR"

    async def human_like_typing(self, selector, text):
        # Playwright's type method already has a delay option, but we can make it more random
        for char in text:
            await self.page.type(selector, char, delay=random.uniform(50, 150))

    async def send_message(self, phone, message, image_path=None):
        async with self.lock:
            try:
                # Clean phone number for URL
                clean_phone = ''.join(filter(str.isdigit, phone))
                url = f"https://web.whatsapp.com/send?phone={clean_phone}"
                await self.page.goto(url)

                # Wait for text box OR invalid number alert
                try:
                    # Wait for the main text input area
                    text_box_selector = 'div[contenteditable="true"][data-tab="10"]'
                    await self.page.wait_for_selector(text_box_selector, timeout=45000)
                except:
                    # Check for invalid phone number dialog
                    content = await self.page.content()
                    if "Phone number shared via url is invalid" in content or "شماره تلفن" in content:
                        return "INVALID"
                    return "FAILED"

                if image_path and os.path.exists(image_path):
                    # Handle image with optional caption
                    # Click the attach button (+)
                    await self.page.click('div[title="Attach"], span[data-icon="plus"]')

                    # Use the file input directly if possible, or wait for the "Photos & Videos" menu
                    try:
                        # In newer WA Web, the input might be hidden but accessible
                        async with self.page.expect_file_chooser() as fc_info:
                            # Click "Photos & Videos" icon
                            await self.page.click('span[data-icon="attach-image"]')
                        file_chooser = await fc_info.value
                        await file_chooser.set_files(image_path)

                        # Wait for the preview/caption screen
                        caption_selector = 'div[contenteditable="true"][data-tab="10"]' # Sometimes it's the same selector
                        await self.page.wait_for_selector(caption_selector, timeout=10000)

                        if message:
                            await self.human_like_typing(caption_selector, message)

                        # Press Enter to send
                        await self.page.keyboard.press("Enter")
                    except Exception as e:
                        print(f"Error during file upload: {e}")
                        return "FAILED"
                else:
                    # Just text message
                    await self.page.click('div[contenteditable="true"][data-tab="10"]')
                    await self.human_like_typing('div[contenteditable="true"][data-tab="10"]', message)
                    await asyncio.sleep(1)
                    await self.page.keyboard.press("Enter")

                # Wait a bit to ensure it's sent
                await asyncio.sleep(random.uniform(2, 4))
                return "SENT"
            except Exception as e:
                print(f"Error sending message to {phone}: {e}")
                return "FAILED"

    async def listen_for_messages(self):
        """
        Listen for incoming messages and trigger auto-reply.
        """
        try:
            # Simple keyword-based auto-reply
            unread_selector = 'span[aria-label*="unread"], span[aria-label*="پیام نخوانده"]'
            while True:
                async with self.lock:
                    try:
                        unreads = await self.page.query_selector_all(unread_selector)
                        for unread in unreads:
                            await unread.click()
                            await asyncio.sleep(1)

                            messages = await self.page.query_selector_all('div.message-in')
                        if messages:
                            last_msg_element = messages[-1]
                            text_element = await last_msg_element.query_selector('span.selectable-text')
                            if text_element:
                                incoming_text = (await text_element.inner_text()).lower().strip()

                                # Check for auto-reply matches
                                # We need to run this in a thread-safe way or use sync_to_async
                                # For simplicity, let's just use the model directly if we are in the same loop
                                from asgiref.sync import sync_to_async
                                replies = await sync_to_async(list)(AutoReply.objects.filter(is_active=True))

                                for reply in replies:
                                    if reply.keyword.lower() in incoming_text:
                                        await self.human_like_typing('div[contenteditable="true"][data-tab="10"]', reply.response)
                                        await asyncio.sleep(1)
                                        await self.page.keyboard.press("Enter")
                                        break
                except Exception as e:
                    print(f"Error in auto-reply loop: {e}")

                await asyncio.sleep(10)
        except Exception as e:
            print(f"Fatal error in listener: {e}")

    async def close(self):
        try:
            if self.context:
                await self.context.close()
            if self.playwright:
                await self.playwright.stop()
        except:
            pass

class BotManager:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(BotManager, cls).__new__(cls)
                cls._instance.bots = {}
                cls._instance.loop = None
                cls._instance.thread = None
            return cls._instance

    def start_loop(self):
        if self.thread is None:
            self.loop = asyncio.new_event_loop()
            self.thread = threading.Thread(target=self._run_event_loop, daemon=True)
            self.thread.start()

    def _run_event_loop(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def run_async(self, coro):
        if self.loop is None:
            self.start_loop()
        return asyncio.run_coroutine_threadsafe(coro, self.loop)

    async def _add_bot(self, account_pk, session_name):
        if account_pk in self.bots:
            return self.bots[account_pk]

        bot = WhatsAppBot(session_name)
        await bot.setup_driver()
        self.bots[account_pk] = bot
        # Start the listener task
        asyncio.create_task(bot.listen_for_messages())
        return bot

    def get_bot(self, account_pk, session_name=None):
        if account_pk in self.bots:
            return self.bots[account_pk]
        if session_name:
            future = self.run_async(self._add_bot(account_pk, session_name))
            return future.result(timeout=30)
        return None

    async def _remove_bot(self, account_pk):
        bot = self.bots.pop(account_pk, None)
        if bot:
            await bot.close()

    def disconnect_bot(self, account_pk):
        if account_pk in self.bots:
            self.run_async(self._remove_bot(account_pk))

bot_manager = BotManager()
