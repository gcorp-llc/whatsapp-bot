"""
اسکریپت بررسی پیام‌های دیتابیس
برای مطمئن شدن از اینکه پیام‌ها درست ذخیره شده‌اند
"""

import sys
import os

# تنظیم encoding
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

from db_manager import WhatsAppDB
from messages import MESSAGES_LIST

print("=" * 80)
print("   بررسی پیام‌های دیتابیس")
print("=" * 80)

# 1. بررسی فایل messages.py
print("\n[1] بررسی فایل messages.py...")
print(f"   [INFO] تعداد پیام‌ها در فایل: {len(MESSAGES_LIST)}")

if MESSAGES_LIST:
    print(f"\n   [SAMPLE] نمونه اولین پیام:")
    print("-" * 80)
    print(MESSAGES_LIST[0][:200] + "...")
    print("-" * 80)
    print(f"   [INFO] طول اولین پیام: {len(MESSAGES_LIST[0])} کاراکتر")
else:
    print("   [ERROR] لیست پیام‌ها خالی است!")

# 2. ساخت/باز کردن دیتابیس
print("\n[2] بررسی دیتابیس...")
db = WhatsAppDB()

# 3. وارد کردن پیام‌ها
print("\n[3] وارد کردن پیام‌ها به دیتابیس...")
db.seed_messages(MESSAGES_LIST)

# 4. بررسی پیام‌های ذخیره شده
print("\n[4] خواندن پیام‌ها از دیتابیس...")
cursor = db.conn.cursor()
cursor.execute("SELECT COUNT(*) FROM messages")
count = cursor.fetchone()[0]
print(f"   [INFO] تعداد پیام‌ها در دیتابیس: {count}")

# 5. نمایش چند پیام نمونه
print("\n[5] نمایش 3 پیام تصادفی از دیتابیس:")
print("=" * 80)

for i in range(min(3, count)):
    msg = db.get_random_message()
    if msg:
        print(f"\n   پیام #{i+1} (ID: {msg['id']}):")
        print(f"   طول: {len(msg['content'])} کاراکتر")
        print("-" * 80)
        print(msg['content'][:300] + "..." if len(msg['content']) > 300 else msg['content'])
        print("-" * 80)

# 6. تست با نام واقعی
print("\n[6] تست فرمت پیام با نام نمونه:")
test_name = "دکتر احمدی"
msg = db.get_random_message()
if msg:
    formatted = msg['content'].format(name=test_name)
    print(f"\n   نام تست: {test_name}")
    print(f"   طول پیام فرمت‌شده: {len(formatted)} کاراکتر")
    print("-" * 80)
    print(formatted[:400] + "..." if len(formatted) > 400 else formatted)
    print("-" * 80)

# 7. بررسی ساختار دیتابیس
print("\n[7] بررسی ساختار جدول messages:")
cursor.execute("PRAGMA table_info(messages)")
columns = cursor.fetchall()
print("   ستون‌ها:")
for col in columns:
    print(f"   - {col[1]} ({col[2]})")

# 8. نمایش تمام ID های پیام‌ها
print("\n[8] لیست ID های پیام‌ها:")
cursor.execute("SELECT id FROM messages ORDER BY id")
ids = cursor.fetchall()
print(f"   IDs: {[row[0] for row in ids]}")

# 9. بررسی کاربران
print("\n[9] بررسی جدول users:")
cursor.execute("SELECT COUNT(*) FROM users")
user_count = cursor.fetchone()[0]
print(f"   [INFO] تعداد کاربران: {user_count}")

if user_count > 0:
    cursor.execute("SELECT name, phone, status FROM users LIMIT 5")
    users = cursor.fetchall()
    print("\n   نمونه کاربران:")
    for user in users:
        print(f"   - {user[0]} | {user[1]} | وضعیت: {user[2]}")

# 10. نتیجه
print("\n" + "=" * 80)
if count > 0 and count == len(MESSAGES_LIST):
    print("   [SUCCESS] همه‌چیز درست است!")
    print(f"   - {len(MESSAGES_LIST)} پیام در فایل messages.py")
    print(f"   - {count} پیام در دیتابیس")
    print("   - فرمت پیام‌ها صحیح است")
elif count == 0:
    print("   [ERROR] هیچ پیامی در دیتابیس نیست!")
    print("   [FIX] فایل messages.py را چک کنید")
else:
    print("   [WARNING] تعداد پیام‌ها در فایل و دیتابیس مطابقت ندارد")
    print(f"   - فایل: {len(MESSAGES_LIST)} پیام")
    print(f"   - دیتابیس: {count} پیام")

print("=" * 80)

db.close()

input("\nEnter را بزنید تا بسته شود...")