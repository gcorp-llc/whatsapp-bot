import sqlite3
import pandas as pd
import re
from datetime import datetime

class WhatsAppDB:
    def __init__(self, db_name="whatsapp_bot.db"):
        self.db_name = db_name
        self.conn = None
        self.connect()
        self.create_tables()

    def connect(self):
        """اتصال به دیتابیس"""
        self.conn = sqlite3.connect(self.db_name)
        self.conn.row_factory = sqlite3.Row

    def create_tables(self):
        """ساخت جداول مورد نیاز"""
        cursor = self.conn.cursor()
        
        # جدول کاربران
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            phone TEXT UNIQUE,
            status TEXT DEFAULT 'pending', -- وضعیت‌ها: pending, sent, failed, invalid
            message_id INTEGER,
            sent_at DATETIME,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        ''')
        
        # جدول پیام‌ها
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT UNIQUE
        )
        ''')
        
        self.conn.commit()

    def clean_phone_number(self, phone):
        """استانداردسازی شماره تلفن"""
        clean_number = re.sub(r'\D', '', str(phone))
        if clean_number.startswith('0'):
            clean_number = '98' + clean_number[1:]
        elif clean_number.startswith('9') and len(clean_number) == 10:
            clean_number = '98' + clean_number
        return clean_number

    def import_users_from_excel(self, excel_file):
        """خواندن کاربران از اکسل و ذخیره در دیتابیس"""
        try:
            df = pd.read_excel(excel_file)
            cursor = self.conn.cursor()
            new_count = 0
            
            print("⏳ در حال بررسی فایل اکسل...")
            
            for _, row in df.iterrows():
                name = row.get('Name', 'Unknown')
                raw_phone = row.get('Phone Number', '')
                
                if not raw_phone:
                    continue
                    
                clean_phone = self.clean_phone_number(raw_phone)
                
                # استفاده از INSERT OR IGNORE برای رد کردن شماره‌های تکراری
                cursor.execute('''
                    INSERT OR IGNORE INTO users (name, phone, status) 
                    VALUES (?, ?, 'pending')
                ''', (name, clean_phone))
                
                if cursor.rowcount > 0:
                    new_count += 1
            
            self.conn.commit()
            if new_count > 0:
                print(f"✅ {new_count} کاربر جدید از اکسل اضافه شد.")
            else:
                print("ℹ️ لیست کاربران به‌روز است (کاربر جدیدی در اکسل نبود).")
            return True
        except Exception as e:
            print(f"❌ خطا در خواندن اکسل: {e}")
            return False

    def seed_messages(self, messages_list):
        """
        همگام‌سازی پیام‌های فایل متنی با دیتابیس.
        فقط پیام‌های جدید را اضافه می‌کند و تکراری‌ها را نادیده می‌گیرد.
        """
        cursor = self.conn.cursor()
        added_count = 0
        
        for msg in messages_list:
            try:
                # اگر پیام تکراری باشد (به خاطر قید UNIQUE) ارور می‌دهد و به except می‌رود
                cursor.execute("INSERT INTO messages (content) VALUES (?)", (msg,))
                added_count += 1
            except sqlite3.IntegrityError:
                # پیام قبلاً وجود دارد، نادیده می‌گیریم
                pass
                
        self.conn.commit()
        if added_count > 0:
            print(f"📥 {added_count} پیام جدید به دیتابیس اضافه شد.")

    def get_pending_user(self):
        """دریافت یک کاربر که هنوز پیامی دریافت نکرده"""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM users WHERE status = 'pending' LIMIT 1")
        return cursor.fetchone()

    def get_random_message(self):
        """انتخاب یک پیام تصادفی از دیتابیس"""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM messages ORDER BY RANDOM() LIMIT 1")
        return cursor.fetchone()

    def update_user_status(self, user_id, status, message_id=None):
        """آپدیت وضعیت کاربر پس از تلاش برای ارسال"""
        cursor = self.conn.cursor()
        now = datetime.now()
        cursor.execute('''
            UPDATE users 
            SET status = ?, message_id = ?, sent_at = ? 
            WHERE id = ?
        ''', (status, message_id, now, user_id))
        self.conn.commit()

    def get_stats(self):
        """دریافت آمار کلی برای نمایش به کاربر"""
        cursor = self.conn.cursor()
        cursor.execute("SELECT status, COUNT(*) as count FROM users GROUP BY status")
        return dict(cursor.fetchall())

    def close(self):
        if self.conn:
            self.conn.close()