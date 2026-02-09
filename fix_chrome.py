"""
اسکریپت حل مشکلات کروم و پروفایل
اگر با خطای Chrome crash مواجه شدید، این را اجرا کنید
"""

import sys
import os
import shutil

# تنظیم encoding
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

print("=" * 60)
print("   ابزار حل مشکلات کروم و پروفایل")
print("=" * 60)

def delete_profile():
    """حذف پوشه پروفایل کروم"""
    profile_path = os.path.abspath("chrome_profile")
    
    if os.path.exists(profile_path):
        print(f"\n[*] پوشه پروفایل یافت شد: {profile_path}")
        
        choice = input("[?] آیا می‌خواهید پوشه پروفایل را حذف کنید؟ (y/n): ")
        
        if choice.lower() == 'y':
            try:
                shutil.rmtree(profile_path)
                print("[+] پوشه پروفایل با موفقیت حذف شد")
                print("[i] در اجرای بعدی، باید دوباره QR کد اسکن کنید")
            except Exception as e:
                print(f"[-] خطا در حذف پوشه: {e}")
                print("[!] لطفاً پوشه را دستی پاک کنید:")
                print(f"    {profile_path}")
        else:
            print("[i] پوشه پروفایل حذف نشد")
    else:
        print("[i] پوشه پروفایل وجود ندارد")

def check_chrome_processes():
    """بررسی پروسه‌های کروم در حال اجرا"""
    print("\n[*] بررسی پروسه‌های کروم...")
    
    if sys.platform == 'win32':
        import subprocess
        try:
            result = subprocess.run(
                ['tasklist', '/FI', 'IMAGENAME eq chrome.exe'],
                capture_output=True,
                text=True
            )
            
            if 'chrome.exe' in result.stdout:
                print("[!] کروم در حال اجرا است")
                print("[!] لطفاً تمام پنجره‌های کروم را ببندید")
                
                choice = input("[?] آیا می‌خواهید تمام پروسه‌های کروم را ببندید؟ (y/n): ")
                if choice.lower() == 'y':
                    os.system('taskkill /F /IM chrome.exe')
                    print("[+] پروسه‌های کروم بسته شدند")
            else:
                print("[+] هیچ پروسه کرومی در حال اجرا نیست")
                
        except Exception as e:
            print(f"[-] خطا در بررسی پروسه‌ها: {e}")

def test_chrome_simple():
    """تست ساده کروم بدون پروفایل"""
    print("\n[*] تست کروم بدون پروفایل...")
    
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.service import Service
        from webdriver_manager.chrome import ChromeDriverManager
        
        options = webdriver.ChromeOptions()
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--start-maximized")
        
        print("[*] در حال باز کردن کروم...")
        driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()),
            options=options
        )
        
        print("[+] کروم باز شد!")
        driver.get("https://www.google.com")
        print(f"[+] صفحه باز شد: {driver.title}")
        
        input("\n[i] Enter بزنید تا کروم بسته شود...")
        driver.quit()
        print("[+] تست موفق بود!")
        
        return True
        
    except Exception as e:
        print(f"[-] خطا در تست: {e}")
        return False

def test_chrome_with_profile():
    """تست کروم با پروفایل"""
    print("\n[*] تست کروم با پروفایل...")
    
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.service import Service
        from webdriver_manager.chrome import ChromeDriverManager
        
        profile_path = os.path.abspath("chrome_profile_test")
        if not os.path.exists(profile_path):
            os.makedirs(profile_path)
        
        options = webdriver.ChromeOptions()
        options.add_argument(f"user-data-dir={profile_path}")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--start-maximized")
        
        print("[*] در حال باز کردن کروم با پروفایل...")
        driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()),
            options=options
        )
        
        print("[+] کروم با پروفایل باز شد!")
        driver.get("https://www.google.com")
        print(f"[+] صفحه باز شد: {driver.title}")
        
        input("\n[i] Enter بزنید تا کروم بسته شود...")
        driver.quit()
        
        # پاک کردن پروفایل تست
        shutil.rmtree(profile_path)
        print("[+] تست با پروفایل موفق بود!")
        
        return True
        
    except Exception as e:
        print(f"[-] خطا در تست با پروفایل: {e}")
        return False

def main_menu():
    """منوی اصلی"""
    while True:
        print("\n" + "-" * 60)
        print("انتخاب کنید:")
        print("1. بررسی و بستن پروسه‌های کروم")
        print("2. حذف پوشه پروفایل (حل مشکل crash)")
        print("3. تست کروم بدون پروفایل")
        print("4. تست کروم با پروفایل")
        print("5. انجام همه مراحل به ترتیب")
        print("0. خروج")
        print("-" * 60)
        
        choice = input("انتخاب شما: ").strip()
        
        if choice == '1':
            check_chrome_processes()
        elif choice == '2':
            delete_profile()
        elif choice == '3':
            test_chrome_simple()
        elif choice == '4':
            test_chrome_with_profile()
        elif choice == '5':
            print("\n[*] شروع فرآیند کامل...")
            check_chrome_processes()
            delete_profile()
            if test_chrome_simple():
                test_chrome_with_profile()
        elif choice == '0':
            print("\nخداحافظ!")
            break
        else:
            print("\n[-] انتخاب نامعتبر")

if __name__ == "__main__":
    try:
        main_menu()
    except KeyboardInterrupt:
        print("\n\n[!] متوقف شد توسط کاربر")
    except Exception as e:
        print(f"\n[-] خطای غیرمنتظره: {e}")
    
    input("\nEnter برای بستن...")