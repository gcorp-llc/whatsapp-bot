import time
import random
from urllib.parse import quote
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from webdriver_manager.chrome import ChromeDriverManager

# ایمپورت فایل‌های شخصی‌سازی شده
from messages import MESSAGES_LIST
from db_manager import WhatsAppDB

# --- تنظیمات ---
EXCEL_FILE = 'User.xlsx'
MIN_DELAY = 45  # حداقل زمان مکث بین پیام‌ها (ثانیه)
MAX_DELAY = 85  # حداکثر زمان مکث بین پیام‌ها (ثانیه)

def setup_driver():
    """راه‌اندازی مرورگر"""
    print(">>> 🌐 راه‌اندازی مرورگر کروم...")
    options = webdriver.ChromeOptions()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option('useAutomationExtension', False)
    
    # برای پایداری بیشتر پروفایل کاربری را ذخیره میکنیم (اختیاری)
    # options.add_argument("user-data-dir=./chrome_profile")
    
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
    return driver

def check_invalid_number_dialog(driver):
    """بررسی پاپ‌آپ شماره نامعتبر"""
    try:
        # جستجوی دیالوگ خطا با متن‌های مختلف
        error_texts = [
            "شماره تلفن اشتراک‌گذاری‌شده",
            "Phone number shared via url is invalid",
            "url معتبر نیست"
        ]
        
        # بررسی سریع وجود متن در کل صفحه
        page_source = driver.page_source
        for text in error_texts:
            if text in page_source:
                return True
                
        # بررسی دقیق‌تر المنت (اگر پاپ‌آپ باز شده باشد)
        try:
            driver.find_element(By.XPATH, "//div[@data-animate-modal-popup='true']//div[contains(text(), 'معتبر نیست')]")
            return True
        except:
            pass
            
        return False
    except Exception:
        return False

def try_send_automatically(driver):
    """تلاش برای کلیک روی دکمه ارسال"""
    print("   🤖 تلاش برای کلیک روی دکمه ارسال...")
    
    selectors = [
        "//button[@aria-label='ارسال']",
        "//button[@aria-label='Send']",
        "//span[@data-icon='send']",
        "//span[@data-icon='wds-ic-send-filled']//ancestor::button"
    ]
    
    wait = WebDriverWait(driver, 6)
    
    for xpath in selectors:
        try:
            btn = wait.until(EC.element_to_be_clickable((By.XPATH, xpath)))
            driver.execute_script("arguments[0].click();", btn)
            time.sleep(1)
            return True
        except:
            continue
            
    return False

def process_queue(driver, db):
    """حلقه اصلی پردازش صف انتظار"""
    while True:
        # 1. دریافت کاربر بعدی از دیتابیس
        user = db.get_pending_user()
        
        if not user:
            print("\n🎉 تمام شد! هیچ کاربر 'pending' (در صف) باقی نمانده است.")
            break
            
        user_id = user['id']
        name = user['name']
        phone = user['phone']
        
        print(f"\n{'🔹'*20}")
        print(f"👤 در حال پردازش: {name} ({phone})")
        
        # 2. انتخاب پیام
        msg_row = db.get_random_message()
        if not msg_row:
            print("❌ خطا: هیچ پیامی در دیتابیس یافت نشد!")
            break
            
        msg_content = msg_row['content']
        msg_id = msg_row['id']
        final_message = msg_content.format(name=name)
        
        # 3. باز کردن واتساپ
        try:
            url = f"https://web.whatsapp.com/send/?phone={phone}&text={quote(final_message)}&type=phone_number&app_absent=0"
            driver.get(url)
            
            # انتظار هوشمند برای لود شدن صفحه چت یا پیام خطا
            # صبر می‌کنیم تا یا دکمه ارسال دیده شود یا پیام خطا
            try:
                WebDriverWait(driver, 25).until(
                    lambda d: check_invalid_number_dialog(d) or 
                              d.find_elements(By.XPATH, "//div[@contenteditable='true']") or
                              d.find_elements(By.XPATH, "//button[@aria-label='ارسال']")
                )
            except TimeoutException:
                print("   ⚠️ تایم‌اوت در لود صفحه (شاید اینترنت کند است)")
            
            time.sleep(2) # مکث کوتاه برای اطمینان
            
            # 4. بررسی وضعیت شماره
            if check_invalid_number_dialog(driver):
                print("   ❌ شماره نامعتبر است.")
                db.update_user_status(user_id, 'invalid')
                continue
            
            # 5. ارسال پیام
            sent = try_send_automatically(driver)
            
            if not sent:
                print("   ⚠️ ارسال خودکار انجام نشد. لطفاً دستی ارسال کنید و Enter بزنید...")
                # در صورت نیاز به دخالت دستی، منتظر کاربر می‌مانیم
                # input("   ⌨️ پس از ارسال Enter بزنید...") 
                # sent = True 
                # اگر می‌خواهید کاملا خودکار باشد خط بالا را فعال نکنید و آن را failed در نظر بگیرید:
                print("   ❌ ارسال ناموفق بود.")
                db.update_user_status(user_id, 'failed')
            else:
                print("   ✅ پیام با موفقیت ارسال شد.")
                db.update_user_status(user_id, 'sent', message_id=msg_id)
                
                # مکث تصادفی
                delay = random.randint(MIN_DELAY, MAX_DELAY)
                print(f"   ⏳ مکث {delay} ثانیه برای امنیت...")
                time.sleep(delay)
                
        except Exception as e:
            print(f"   ❌ خطای غیرمنتظره: {e}")
            # وضعیت را تغییر نمی‌دهیم تا بعداً دوباره تلاش شود یا آن را failed می‌کنیم
            # db.update_user_status(user_id, 'failed')
            time.sleep(5)

def main():
    # 1. راه‌اندازی دیتابیس
    print("🗄️ در حال راه‌اندازی دیتابیس...")
    db = WhatsAppDB()
    
    # 2. وارد کردن پیام‌ها از فایل messages.py
    db.seed_messages(MESSAGES_LIST)
    
    # 3. وارد کردن کاربران از اکسل (اختیاری - اگر جدید باشند اضافه می‌شوند)
    print("📂 بررسی فایل اکسل برای کاربران جدید...")
    db.import_users_from_excel(EXCEL_FILE)
    
    # نمایش آمار قبل از شروع
    stats = db.get_stats()
    pending_count = stats.get('pending', 0)
    print(f"\n📊 آمار فعلی دیتابیس: {stats}")
    
    if pending_count == 0:
        print("✅ هیچ پیام در صف انتظاری وجود ندارد.")
        return

    inp = input(f"\n🚀 تعداد {pending_count} کاربر در صف انتظار است. آیا شروع کنیم؟ (y/n): ")
    if inp.lower() != 'y':
        print("خداحافظ!")
        return

    # 4. راه‌اندازی درایور و شروع کار
    driver = setup_driver()
    driver.get("https://web.whatsapp.com")
    input("\n📸 لطفاً QR کد را اسکن کنید و سپس Enter را بزنید تا ربات شروع کند...")
    
    process_queue(driver, db)
    
    driver.quit()
    db.close()

if __name__ == "__main__":
    main()