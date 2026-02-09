"""
اسکریپت تست برای بررسی آماده بودن سیستم
قبل از اجرای ربات اصلی، این را اجرا کنید
"""

import sys
import os

# تنظیم encoding برای ویندوز
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

print("=" * 60)
print("   تست آماده بودن سیستم برای ربات واتساپ")
print("=" * 60)

# 1. بررسی نسخه پایتون
print("\n[1/7] بررسی نسخه پایتون...")
python_version = sys.version_info
if python_version.major == 3 and python_version.minor >= 8:
    print(f"   [+] نسخه پایتون: {python_version.major}.{python_version.minor}.{python_version.micro} - OK")
else:
    print(f"   [-] نسخه پایتون قدیمی است: {python_version.major}.{python_version.minor}")
    print("   [!] حداقل نسخه 3.8 مورد نیاز است")

# 2. بررسی کتابخانه‌ها
print("\n[2/7] بررسی کتابخانه‌های مورد نیاز...")
required_packages = {
    'selenium': 'selenium',
    'pandas': 'pandas', 
    'openpyxl': 'openpyxl',
    'webdriver_manager': 'webdriver-manager'
}

missing_packages = []
for package, pip_name in required_packages.items():
    try:
        __import__(package)
        print(f"   [+] {package} نصب شده است")
    except ImportError:
        print(f"   [-] {package} نصب نشده است")
        missing_packages.append(pip_name)

if missing_packages:
    print(f"\n   [!] برای نصب کتابخانه‌های گمشده:")
    print(f"   pip install {' '.join(missing_packages)}")

# 3. بررسی فایل‌های پروژه
print("\n[3/7] بررسی فایل‌های پروژه...")
required_files = ['db_manager.py', 'messages.py', 'User.xlsx']
for file in required_files:
    if os.path.exists(file):
        print(f"   [+] {file} موجود است")
    else:
        print(f"   [-] {file} یافت نشد!")

# 4. تست فایل اکسل
print("\n[4/7] بررسی فایل اکسل...")
try:
    import pandas as pd
    if os.path.exists('User.xlsx'):
        df = pd.read_excel('User.xlsx')
        print(f"   [+] فایل اکسل خوانده شد")
        print(f"   [i] تعداد سطرها: {len(df)}")
        
        # بررسی ستون‌ها
        if 'Name' in df.columns and 'Phone Number' in df.columns:
            print(f"   [+] ستون‌های Name و Phone Number موجود است")
            print(f"   [i] نمونه اولین سطر:")
            print(f"       نام: {df['Name'].iloc[0]}")
            print(f"       شماره: {df['Phone Number'].iloc[0]}")
        else:
            print(f"   [-] ستون‌های مورد نیاز یافت نشد")
            print(f"   [i] ستون‌های موجود: {list(df.columns)}")
    else:
        print("   [-] فایل User.xlsx یافت نشد")
except Exception as e:
    print(f"   [-] خطا در خواندن فایل اکسل: {e}")

# 5. تست دیتابیس
print("\n[5/7] تست دیتابیس...")
try:
    from db_manager import WhatsAppDB
    db = WhatsAppDB("test_db.db")
    print("   [+] دیتابیس با موفقیت ساخته شد")
    
    # تست عملیات
    db.seed_messages(["پیام تست {name}"])
    msg = db.get_random_message()
    if msg:
        print(f"   [+] تست دریافت پیام: موفق")
    
    db.close()
    
    # پاک کردن دیتابیس تست
    if os.path.exists("test_db.db"):
        os.remove("test_db.db")
        print("   [+] دیتابیس تست پاک شد")
        
except Exception as e:
    print(f"   [-] خطا در تست دیتابیس: {e}")

# 6. تست Selenium و ChromeDriver
print("\n[6/7] تست Selenium و ChromeDriver...")
print("   [*] در حال دانلود/بررسی ChromeDriver...")
try:
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service
    from webdriver_manager.chrome import ChromeDriverManager
    
    options = webdriver.ChromeOptions()
    options.add_argument("--headless")  # بدون نمایش پنجره
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    
    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=options
    )
    
    driver.get("https://www.google.com")
    title = driver.title
    driver.quit()
    
    print(f"   [+] ChromeDriver کار می‌کند")
    print(f"   [+] تست باز کردن صفحه: موفق (عنوان: {title})")
    
except Exception as e:
    print(f"   [-] خطا در تست ChromeDriver: {e}")
    print("   [!] احتمالاً Chrome نصب نیست یا نسخه قدیمی دارید")

# 7. تست پوشه پروفایل
print("\n[7/7] بررسی پوشه پروفایل...")
profile_path = os.path.abspath("chrome_profile")
if os.path.exists(profile_path):
    print(f"   [+] پوشه پروفایل موجود است: {profile_path}")
    
    # بررسی فایل‌های داخل
    files = os.listdir(profile_path)
    if files:
        print(f"   [i] تعداد فایل‌ها: {len(files)}")
    else:
        print("   [i] پوشه خالی است (اولین بار اجرا)")
else:
    print(f"   [i] پوشه پروفایل وجود ندارد (در اجرای اول ساخته می‌شود)")

# نتیجه نهایی
print("\n" + "=" * 60)
if not missing_packages:
    print("   [SUCCESS] سیستم آماده است! می‌توانید ربات را اجرا کنید")
    print("   دستور اجرا: python main.py")
else:
    print("   [WARNING] ابتدا کتابخانه‌های گمشده را نصب کنید")
print("=" * 60)

input("\nEnter را بزنید تا بسته شود...")