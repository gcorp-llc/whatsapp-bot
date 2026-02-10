import os
import time
import random
import base64
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from webdriver_manager.chrome import ChromeDriverManager
from django.conf import settings

class WhatsAppBot:
    def __init__(self, session_name):
        self.session_name = session_name
        self.profile_path = os.path.join(settings.BASE_DIR, 'chrome_profiles', session_name)
        if not os.path.exists(self.profile_path):
            os.makedirs(self.profile_path)

        self.driver = None

    def setup_driver(self):
        options = webdriver.ChromeOptions()
        options.add_argument(f"user-data-dir={self.profile_path}")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

        self.driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
        self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

    def get_qr_code(self):
        """Captures the QR code as a base64 string or returns 'CONNECTED' if already logged in"""
        try:
            self.driver.get("https://web.whatsapp.com")

            # Wait for either the chat list (logged in) or the QR code
            wait = WebDriverWait(self.driver, 20)

            try:
                # Chat list icon or search box indicating logged in
                wait.until(EC.presence_of_element_located((By.XPATH, "//div[@data-tab='3'] | //div[@contenteditable='true']")))
                return "CONNECTED"
            except:
                # Not logged in, look for QR code
                try:
                    qr_canvas = wait.until(EC.presence_of_element_located((By.TAG_NAME, "canvas")))
                    time.sleep(2) # Wait for QR to fully load
                    return qr_canvas.screenshot_as_base64
                except:
                    return "ERROR"
        except Exception as e:
            print(f"Error getting QR: {e}")
            return "ERROR"

    def human_like_typing(self, element, text):
        for char in text:
            element.send_keys(char)
            time.sleep(random.uniform(0.05, 0.2))

    def send_message(self, phone, message):
        try:
            # Using the URL method to open the chat
            url = f"https://web.whatsapp.com/send?phone={phone}"
            self.driver.get(url)

            wait = WebDriverWait(self.driver, 40)

            # Check for invalid number dialog
            try:
                # Wait a bit to see if invalid number popup appears
                time.sleep(5)
                invalid_texts = ["شماره تلفن", "Phone number shared via url is invalid", "url معتبر نیست"]
                for t in invalid_texts:
                    if t in self.driver.page_source:
                        return "INVALID"
            except:
                pass

            # Wait for the text box
            text_box = wait.until(EC.presence_of_element_located((By.XPATH, "//div[@contenteditable='true'][@data-tab='10']")))

            # Click and type
            text_box.click()
            time.sleep(random.uniform(1, 2))

            # Simulate typing or use paste
            # We use typing for small messages, paste for long ones but user asked for engineering and anti-block
            # Let's do a mix or just paste if it's too long
            if len(message) > 100:
                # Simulation of paste:
                # In real scenario we'd use pyperclip but here we can just use send_keys if it's reliable
                # or better: execute_script to set value then send a key to trigger UI update
                self.driver.execute_script("arguments[0].innerText = arguments[1];", text_box, message)
                text_box.send_keys(Keys.SPACE)
                text_box.send_keys(Keys.BACKSPACE)
            else:
                self.human_like_typing(text_box, message)

            time.sleep(random.uniform(1, 2))

            # Find and click send button
            send_btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//button[@aria-label='ارسال'] | //span[@data-icon='send']")))
            send_btn.click()

            # Wait for message to appear in the list (sent)
            time.sleep(3)
            return "SENT"
        except Exception as e:
            print(f"Error sending to {phone}: {e}")
            return "FAILED"

    def close(self):
        if self.driver:
            try:
                self.driver.quit()
            except:
                pass
