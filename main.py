import time
import random
import sys
import os
from urllib.parse import quote
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys

# تنظیم encoding برای ویندوز
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

from messages import MESSAGES_LIST
from db_manager import WhatsAppDB

# --- تنظیمات پیشرفته ضد اسپم ---
EXCEL_FILE = 'User.xlsx'

# تنظیمات زمانی (در ثانیه)
MIN_DELAY = 180  # 3 دقیقه - افزایش قابل توجه
MAX_DELAY = 420  # 7 دقیقه - افزایش قابل توجه
TYPING_DELAY_MIN = 0.1  # تاخیر بین تایپ کاراکترها
TYPING_DELAY_MAX = 0.3

# روش ارسال پیام: 'typing' یا 'paste'
# typing: کاراکتر به کاراکتر تایپ می‌کند (کند اما طبیعی‌تر)
# paste: از clipboard استفاده می‌کند (سریع‌تر اما ممکن است مشکوک باشد)
SEND_METHOD = 'paste'  # توصیه: 'paste' برای پیام‌های طولانی

# محدودیت‌های روزانه و ساعتی
MAX_MESSAGES_PER_HOUR = 15  # حداکثر 15 پیام در ساعت
MAX_MESSAGES_PER_DAY = 100   # حداکثر 100 پیام در روز
BATCH_SIZE = 5               # هر 5 پیام یک استراحت طولانی
LONG_BREAK_MIN = 900         # 15 دقیقه استراحت
LONG_BREAK_MAX = 1800        # 30 دقیقه استراحت

# ساعات کاری (برای طبیعی‌تر بودن)
WORKING_HOURS_START = 9   # ساعت شروع
WORKING_HOURS_END = 20    # ساعت پایان

def setup_driver():
    """راه‌اندازی مرورگر با تنظیمات ضد شناسایی"""
    print(">>> [*] راه‌اندازی مرورگر کروم با تنظیمات ضد شناسایی...")
    options = webdriver.ChromeOptions()
    
    # تنظیمات اساسی
    options.add_argument("--start-maximized")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option('useAutomationExtension', False)
    
    # استفاده از پروفایل ثابت (بسیار مهم!)
    # مسیر مطلق برای جلوگیری از مشکل
    profile_path = os.path.abspath("chrome_profile")
    if not os.path.exists(profile_path):
        os.makedirs(profile_path)
        print(f"[*] پوشه پروفایل ساخته شد: {profile_path}")
    
    options.add_argument(f"user-data-dir={profile_path}")
    
    # تنظیمات اضافی برای حل مشکل crash
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-software-rasterizer")
    options.add_argument("--disable-extensions")
    options.add_argument("--disable-infobars")
    options.add_argument("--remote-debugging-port=9222")
    
    # User Agent واقعی
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
    
    # جلوگیری از پیام‌های خطا
    options.add_experimental_option('excludeSwitches', ['enable-logging'])
    
    try:
        print("[*] در حال دانلود/بروزرسانی ChromeDriver...")
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
        
        # مخفی کردن ویژگی‌های automation
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        print("[+] مرورگر با موفقیت راه‌اندازی شد!")
        return driver
        
    except Exception as e:
        print(f"[-] خطا در راه‌اندازی کروم: {e}")
        print("\n[!] در حال تلاش بدون پروفایل...")
        
        # تلاش بدون پروفایل
        options = webdriver.ChromeOptions()
        options.add_argument("--start-maximized")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-dev-shm-usage")
        
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        print("[!] توجه: بدون پروفایل راه‌اندازی شد. هر بار باید QR کد اسکن کنید.")
        return driver

def human_like_typing(element, text, driver):
    """تایپ شبیه انسان با تاخیرهای تصادفی"""
    
    # برای پیام‌های طولانی، از روش paste استفاده می‌کنیم که سریع‌تر است
    # اما همچنان طبیعی
    if len(text) > 100:
        print(f"   [*] استفاده از روش paste برای پیام طولانی ({len(text)} کاراکتر)")
        
        # تقسیم پیام به چند قسمت و paste تدریجی
        chunk_size = 50
        chunks = [text[i:i+chunk_size] for i in range(0, len(text), chunk_size)]
        
        for i, chunk in enumerate(chunks):
            element.send_keys(chunk)
            time.sleep(random.uniform(0.3, 0.8))  # مکث کوتاه بین هر قسمت
            
            # هر چند قسمت یکبار مکث طولانی‌تر (مثل فکر کردن)
            if i > 0 and i % 3 == 0:
                time.sleep(random.uniform(1, 2))
    else:
        # برای پیام‌های کوتاه، کاراکتر به کاراکتر
        for char in text:
            element.send_keys(char)
            time.sleep(random.uniform(TYPING_DELAY_MIN, TYPING_DELAY_MAX))
            
            # گاهی اوقات مکث بیشتر (مثل فکر کردن)
            if random.random() < 0.1:
                time.sleep(random.uniform(0.5, 1.5))

def send_message_via_paste(driver, message):
    """ارسال پیام با استفاده از clipboard و paste"""
    print("   [+] ارسال پیام با روش paste...")
    
    try:
        import pyperclip
        
        # پیدا کردن باکس متن
        wait = WebDriverWait(driver, 15)
        text_box = wait.until(EC.presence_of_element_located(
            (By.XPATH, "//div[@contenteditable='true'][@data-tab='10']")
        ))
        
        # کلیک روی باکس
        text_box.click()
        time.sleep(random.uniform(0.5, 1))
        
        print("   [*] کپی کردن پیام...")
        # کپی پیام به clipboard
        pyperclip.copy(message)
        time.sleep(0.3)
        
        print("   [*] paste کردن پیام...")
        # paste با Ctrl+V
        text_box.send_keys(Keys.CONTROL, 'v')
        time.sleep(random.uniform(1, 2))
        
        # حرکت موس تصادفی
        random_mouse_movement(driver)
        
        # پیدا کردن و کلیک دکمه ارسال
        print("   [*] در حال ارسال...")
        send_button = wait.until(EC.element_to_be_clickable(
            (By.XPATH, "//button[@aria-label='ارسال']")
        ))
        send_button.click()
        
        time.sleep(2)
        print("   [+] پیام ارسال شد")
        
        # پاک کردن clipboard برای امنیت
        pyperclip.copy("")
        
        return True
        
    except ImportError:
        print("   [!] کتابخانه pyperclip نصب نیست. از روش تایپ استفاده می‌شود...")
        return False
    except Exception as e:
        print(f"   [ERROR] خطا در paste: {e}")
        return False
    """حرکت تصادفی موس برای شبیه‌سازی رفتار انسانی"""
    try:
        action = ActionChains(driver)
        for _ in range(random.randint(1, 3)):
            x_offset = random.randint(-100, 100)
            y_offset = random.randint(-100, 100)
            action.move_by_offset(x_offset, y_offset).perform()
            time.sleep(random.uniform(0.1, 0.3))
    except:
        pass

def is_within_working_hours():
    """بررسی اینکه آیا در ساعات کاری هستیم"""
    from datetime import datetime
    current_hour = datetime.now().hour
    return WORKING_HOURS_START <= current_hour < WORKING_HOURS_END

def check_invalid_number_dialog(driver):
    """بررسی پاپ‌آپ شماره نامعتبر"""
    try:
        error_texts = [
            "شماره تلفن اشتراک‌گذاری‌شده",
            "Phone number shared via url is invalid",
            "url معتبر نیست"
        ]
        
        page_source = driver.page_source
        for text in error_texts:
            if text in page_source:
                return True
                
        try:
            driver.find_element(By.XPATH, "//div[@data-animate-modal-popup='true']//div[contains(text(), 'معتبر نیست')]")
            return True
        except:
            pass
            
        return False
    except Exception:
        return False

def try_send_with_typing(driver, message):
    """ارسال پیام با تایپ شبیه انسان به جای استفاده از URL"""
    print("   [+] تایپ پیام به صورت دستی...")
    
    try:
        # پیدا کردن باکس متن
        wait = WebDriverWait(driver, 15)
        text_box = wait.until(EC.presence_of_element_located(
            (By.XPATH, "//div[@contenteditable='true'][@data-tab='10']")
        ))
        
        # کلیک روی باکس
        text_box.click()
        time.sleep(random.uniform(0.5, 1))
        
        # تایپ شبیه انسان
        human_like_typing(text_box, message, driver)
        
        # مکث قبل از ارسال
        time.sleep(random.uniform(1, 2))
        
        # حرکت موس تصادفی
        random_mouse_movement(driver)
        
        # پیدا کردن و کلیک دکمه ارسال
        send_button = wait.until(EC.element_to_be_clickable(
            (By.XPATH, "//button[@aria-label='ارسال']")
        ))
        send_button.click()
        
        time.sleep(2)
        return True
        
    except Exception as e:
        print(f"   ❌ خطا در تایپ/ارسال: {e}")
        return False

def process_queue(driver, db):
    """حلقه اصلی با محدودیت‌های ضد اسپم"""
    messages_sent_this_hour = 0
    messages_sent_today = 0
    messages_in_batch = 0
    hour_start_time = time.time()
    
    while True:
        # بررسی ساعت کاری
        if not is_within_working_hours():
            print(f"\n[!] خارج از ساعات کاری ({WORKING_HOURS_START}-{WORKING_HOURS_END}). منتظر می‌مانیم...")
            time.sleep(1800)  # 30 دقیقه صبر
            continue
        
        # ریست شمارنده ساعتی
        if time.time() - hour_start_time > 3600:
            messages_sent_this_hour = 0
            hour_start_time = time.time()
            print("\n[~] شمارنده ساعتی ریست شد")
        
        # بررسی محدودیت روزانه
        if messages_sent_today >= MAX_MESSAGES_PER_DAY:
            print(f"\n[STOP] محدودیت روزانه ({MAX_MESSAGES_PER_DAY} پیام) به پایان رسید. فردا ادامه می‌دهیم.")
            break
        
        # بررسی محدودیت ساعتی
        if messages_sent_this_hour >= MAX_MESSAGES_PER_HOUR:
            wait_time = 3600 - (time.time() - hour_start_time)
            print(f"\n[WAIT] محدودیت ساعتی رسید. {int(wait_time/60)} دقیقه صبر می‌کنیم...")
            time.sleep(wait_time)
            continue
        
        # استراحت طولانی بعد از هر batch
        if messages_in_batch >= BATCH_SIZE:
            long_break = random.randint(LONG_BREAK_MIN, LONG_BREAK_MAX)
            print(f"\n[BREAK] استراحت طولانی: {int(long_break/60)} دقیقه...")
            time.sleep(long_break)
            messages_in_batch = 0
        
        # دریافت کاربر بعدی
        user = db.get_pending_user()
        
        if not user:
            print("\n[DONE] تمام شد! هیچ کاربر pending باقی نمانده است.")
            break
        
        user_id = user['id']
        name = user['name']
        phone = user['phone']
        
        print(f"\n{'='*20}")
        print(f"[USER] کاربر: {name} ({phone})")
        print(f"[STATS] آمار: {messages_sent_this_hour}/{MAX_MESSAGES_PER_HOUR} این ساعت | {messages_sent_today}/{MAX_MESSAGES_PER_DAY} امروز")
        
        # انتخاب پیام
        msg_row = db.get_random_message()
        if not msg_row:
            print("[-] خطا: هیچ پیامی در دیتابیس یافت نشد!")
            break
        
        msg_content = msg_row['content']
        msg_id = msg_row['id']
        final_message = msg_content.format(name=name)
        
        # نمایش اطلاعات پیام برای debug
        print(f"[MSG] ID پیام: {msg_id}")
        print(f"[MSG] طول پیام: {len(final_message)} کاراکتر")
        print(f"[MSG] 50 کاراکتر اول: {final_message[:50]}...")
        
        try:
            # روش 1: باز کردن چت بدون متن (امن‌تر)
            url = f"https://web.whatsapp.com/send/?phone={phone}&type=phone_number&app_absent=0"
            driver.get(url)
            
            # انتظار برای لود
            time.sleep(random.uniform(5, 8))
            
            # بررسی شماره نامعتبر
            if check_invalid_number_dialog(driver):
                print("   [-] شماره نامعتبر است.")
                db.update_user_status(user_id, 'invalid')
                continue
            
            # حرکت موس تصادفی
            random_mouse_movement(driver)
            
            # تایپ و ارسال پیام
            if SEND_METHOD == 'paste':
                sent = send_message_via_paste(driver, final_message)
                if not sent:
                    # اگر paste کار نکرد، از تایپ استفاده کن
                    sent = try_send_with_typing(driver, final_message)
            else:
                sent = try_send_with_typing(driver, final_message)
            
            if sent:
                print("   [+] پیام با موفقیت ارسال شد.")
                db.update_user_status(user_id, 'sent', message_id=msg_id)
                
                messages_sent_this_hour += 1
                messages_sent_today += 1
                messages_in_batch += 1
                
                # مکث تصادفی طولانی
                delay = random.randint(MIN_DELAY, MAX_DELAY)
                print(f"   [WAIT] مکث امن: {int(delay/60)} دقیقه و {delay%60} ثانیه...")
                time.sleep(delay)
            else:
                print("   [-] ارسال ناموفق بود.")
                db.update_user_status(user_id, 'failed')
                time.sleep(30)
                
        except Exception as e:
            print(f"   [ERROR] خطای غیرمنتظره: {e}")
            time.sleep(10)

def main():
    print("=" * 60)
    print("   ربات واتساپ - نسخه ضد اسپم پیشرفته")
    print("=" * 60)
    
    # راه‌اندازی دیتابیس
    print("\n[DB] در حال راه‌اندازی دیتابیس...")
    db = WhatsAppDB()
    
    # وارد کردن پیام‌ها
    db.seed_messages(MESSAGES_LIST)
    
    # وارد کردن کاربران
    print("[EXCEL] بررسی فایل اکسل...")
    db.import_users_from_excel(EXCEL_FILE)
    
    # نمایش آمار
    stats = db.get_stats()
    pending_count = stats.get('pending', 0)
    print(f"\n[STATS] آمار: {stats}")
    
    if pending_count == 0:
        print("[!] هیچ پیام در صف نیست.")
        return
    
    # محاسبه زمان تقریبی
    avg_delay = (MIN_DELAY + MAX_DELAY) / 2
    estimated_hours = (pending_count * avg_delay) / 3600
    print(f"\n[TIME] زمان تقریبی: {estimated_hours:.1f} ساعت برای {pending_count} پیام")
    print(f"[LIMIT] محدودیت‌ها: {MAX_MESSAGES_PER_HOUR}/ساعت، {MAX_MESSAGES_PER_DAY}/روز")
    print(f"[WORK] ساعت کاری: {WORKING_HOURS_START}:00 تا {WORKING_HOURS_END}:00")
    
    inp = input(f"\n[?] آیا با این تنظیمات موافقید؟ (y/n): ")
    if inp.lower() != 'y':
        print("خداحافظ!")
        return
    
    # راه‌اندازی درایور
    driver = setup_driver()
    driver.get("https://web.whatsapp.com")
    input("\n[QR] QR کد را اسکن کنید و Enter بزنید...")
    
    # اطمینان از لود کامل
    time.sleep(5)
    
    # شروع پردازش
    process_queue(driver, db)
    
    # نمایش آمار نهایی
    final_stats = db.get_stats()
    print("\n" + "=" * 60)
    print("[FINAL] آمار نهایی:")
    print(f"   [+] ارسال شده: {final_stats.get('sent', 0)}")
    print(f"   [-] ناموفق: {final_stats.get('failed', 0)}")
    print(f"   [!] نامعتبر: {final_stats.get('invalid', 0)}")
    print(f"   [~] در صف: {final_stats.get('pending', 0)}")
    print("=" * 60)
    
    driver.quit()
    db.close()

if __name__ == "__main__":
    main()