"""افزودن داده‌های نمونه برای آشنایی سریع با محیط برنامه."""

from django.core.management.base import BaseCommand

from core.models import AutoReply, Contact, MessageTemplate, Settings


class Command(BaseCommand):
    help = "ساخت داده‌های نمونه (قالب پیام، پاسخ خودکار، مخاطبین آزمایشی)"

    def handle(self, *args, **options):
        settings_obj = Settings.get_solo()

        if not MessageTemplate.objects.exists():
            MessageTemplate.objects.create(
                name="پیام خوش‌آمدگویی",
                content=(
                    "سلام {name} عزیز 👋\n"
                    "از اینکه با ما همراه هستید خوشحالیم. برای اطلاع از تخفیف‌های ویژه همین پیام را پاسخ دهید."
                ),
            )
            MessageTemplate.objects.create(
                name="معرفی محصول",
                content=(
                    "{name} جان،\n"
                    "محصولات جدید ما با تخفیف ۲۰ درصدی در دسترس هستند. در صورت تمایل جزئیات بیشتر را برایتان ارسال می‌کنیم."
                ),
            )
            self.stdout.write(self.style.SUCCESS("۲ قالب پیام نمونه ساخته شد."))

        if not AutoReply.objects.exists():
            AutoReply.objects.create(
                keyword="قیمت",
                response="سلام! لطفاً نام محصول مورد نظر خود را ارسال کنید تا لیست قیمت را برایتان بفرستیم.",
                match_type="contains",
                priority=1,
            )
            AutoReply.objects.create(
                keyword="سلام",
                response="سلام و وقت بخیر 🌹 در خدمت شما هستیم. چطور می‌توانیم کمکتان کنیم؟",
                match_type="contains",
                priority=5,
            )
            self.stdout.write(self.style.SUCCESS("۲ پاسخ خودکار نمونه ساخته شد."))

        if Contact.objects.count() < 3:
            samples = [
                ("علی رضایی", "09121234567"),
                ("سارا محمدی", "09351234567"),
                ("محمد حسینی", "09901234567"),
                ("نگار کریمی", "09123456789"),
            ]
            created = 0
            for name, phone in samples:
                _, was_created = Contact.objects.get_or_create(name=name, phone=phone)
                created += int(was_created)
            self.stdout.write(self.style.SUCCESS(f"{created} مخاطب نمونه ساخته شد."))

        self.stdout.write(
            self.style.SUCCESS(
                f"داده‌های نمونه آماده است. تنظیمات فعلی: حداقل تاخیر {settings_obj.min_delay} ثانیه، "
                f"حداکثر {settings_obj.max_messages_per_day} پیام در روز."
            )
        )
