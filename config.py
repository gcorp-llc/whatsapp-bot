"""
فایل تنظیمات ربات واتساپ
این تنظیمات را بر اساس نیاز خود تغییر دهید
"""

# ===== تنظیمات فایل =====
EXCEL_FILE = 'User.xlsx'

# ===== تنظیمات زمانی (ثانیه) =====
# توصیه: حداقل 3-7 دقیقه بین پیام‌ها
MIN_DELAY = 180  # 3 دقیقه
MAX_DELAY = 420  # 7 دقیقه

# تاخیر در تایپ (شبیه‌سازی انسان)
TYPING_DELAY_MIN = 0.1
TYPING_DELAY_MAX = 0.3

# ===== محدودیت‌های ارسال =====
# این محدودیت‌ها برای جلوگیری از اسپم هستند
MAX_MESSAGES_PER_HOUR = 15   # حداکثر پیام در ساعت (توصیه: 10-20)
MAX_MESSAGES_PER_DAY = 100    # حداکثر پیام در روز (توصیه: 80-150)

# ===== تنظیمات Batch (دسته‌بندی) =====
BATCH_SIZE = 5                # بعد از چند پیام استراحت طولانی؟
LONG_BREAK_MIN = 900          # 15 دقیقه استراحت حداقل
LONG_BREAK_MAX = 1800         # 30 دقیقه استراحت حداکثر

# ===== ساعات کاری =====
# ربات فقط در این بازه زمانی کار می‌کند (طبیعی‌تر است)
WORKING_HOURS_START = 9   # ساعت شروع
WORKING_HOURS_END = 20    # ساعت پایان

# ===== تنظیمات پیشرفته =====
# استفاده از روش تایپ دستی (امن‌تر) یا URL
USE_MANUAL_TYPING = True  # True = تایپ دستی | False = از URL استفاده کن

# تعداد تلاش مجدد در صورت خطا
MAX_RETRY_ATTEMPTS = 2

# مکث بعد از خطا (ثانیه)
ERROR_WAIT_TIME = 30

# ===== توضیحات مهم =====
"""
⚠️ نکات امنیتی برای جلوگیری از بلاک شدن:

1. محدودیت روزانه:
   - شروع با 50-80 پیام در روز
   - بعد از چند روز می‌توانید به 100-150 برسانید
   - هرگز بیش از 200 پیام در روز نفرستید

2. تاخیر بین پیام‌ها:
   - حداقل 3 دقیقه (180 ثانیه)
   - برای امنیت بیشتر: 5-10 دقیقه

3. استفاده از پروفایل کروم:
   - حتماً از پروفایل ثابت استفاده کنید
   - اکانت واتساپ را از قبل در آن پروفایل لاگین کنید

4. ساعات کاری:
   - پیام‌ها را در ساعات طبیعی بفرستید (9 صبح تا 8 شب)
   - از ارسال شبانه خودداری کنید

5. تنوع در پیام‌ها:
   - از پیام‌های مختلف استفاده کنید
   - از ارسال پیام یکسان به همه خودداری کنید

6. Warm-up اکانت:
   - روز اول: 20-30 پیام
   - روز دوم: 40-50 پیام
   - روز سوم: 60-80 پیام
   - روز چهارم به بعد: 80-120 پیام

7. رفتار طبیعی:
   - گاهی دستی با دوستان چت کنید
   - Status بگذارید
   - عکس پروفایل داشته باشید
"""

# ===== سطوح امنیت =====
# می‌توانید یکی از این preset ها را انتخاب کنید

SECURITY_PRESETS = {
    "safe": {  # امن‌ترین حالت
        "MIN_DELAY": 300,
        "MAX_DELAY": 600,
        "MAX_MESSAGES_PER_HOUR": 10,
        "MAX_MESSAGES_PER_DAY": 60,
        "BATCH_SIZE": 3,
    },
    "moderate": {  # حالت متعادل
        "MIN_DELAY": 180,
        "MAX_DELAY": 420,
        "MAX_MESSAGES_PER_HOUR": 15,
        "MAX_MESSAGES_PER_DAY": 100,
        "BATCH_SIZE": 5,
    },
    "aggressive": {  # پرخطر (توصیه نمی‌شود)
        "MIN_DELAY": 120,
        "MAX_DELAY": 240,
        "MAX_MESSAGES_PER_HOUR": 25,
        "MAX_MESSAGES_PER_DAY": 150,
        "BATCH_SIZE": 8,
    }
}

# انتخاب preset (بدون تغییر تنظیمات بالا)
ACTIVE_PRESET = "moderate"  # safe | moderate | aggressive

def get_active_config():
    """دریافت تنظیمات فعال بر اساس preset"""
    if ACTIVE_PRESET in SECURITY_PRESETS:
        return SECURITY_PRESETS[ACTIVE_PRESET]
    return {
        "MIN_DELAY": MIN_DELAY,
        "MAX_DELAY": MAX_DELAY,
        "MAX_MESSAGES_PER_HOUR": MAX_MESSAGES_PER_HOUR,
        "MAX_MESSAGES_PER_DAY": MAX_MESSAGES_PER_DAY,
        "BATCH_SIZE": BATCH_SIZE,
    }