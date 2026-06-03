from django.db import models

class WhatsAppAccount(models.Model):
    STATUS_CHOICES = [
        ('connected', 'متصل'),
        ('disconnected', 'قطع'),
        ('scanning', 'در حال اسکن'),
    ]
    name = models.CharField(max_length=100, verbose_name="نام اکانت")
    phone = models.CharField(max_length=20, blank=True, null=True, verbose_name="شماره تلفن")
    session_path = models.CharField(max_length=255, unique=True, verbose_name="مسیر سشن")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='disconnected', verbose_name="وضعیت")
    created_at = models.DateTimeField(auto_now_add=True)
    last_used = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name

class Contact(models.Model):
    STATUS_CHOICES = [
        ('pending', 'در انتظار'),
        ('sent', 'ارسال شده'),
        ('failed', 'ناموفق'),
        ('invalid', 'نامعتبر'),
    ]
    name = models.CharField(max_length=255, verbose_name="نام")
    phone = models.CharField(max_length=20, verbose_name="شماره تلفن")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name="وضعیت")
    sent_at = models.DateTimeField(null=True, blank=True, verbose_name="زمان ارسال")

    def __str__(self):
        return f"{self.name} ({self.phone})"

class MessageTemplate(models.Model):
    name = models.CharField(max_length=100, verbose_name="نام قالب", default="قالب بدون نام")
    content = models.TextField(verbose_name="متن پیام")
    image = models.ImageField(upload_to='templates/', null=True, blank=True, verbose_name="تصویر (اختیاری)")

    def __str__(self):
        return self.name

class AutoReply(models.Model):
    keyword = models.CharField(max_length=100, verbose_name="کلمه کلیدی")
    response = models.TextField(verbose_name="پاسخ")
    is_active = models.BooleanField(default=True, verbose_name="فعال")

    def __str__(self):
        return self.keyword

class Campaign(models.Model):
    STATUS_CHOICES = [
        ('running', 'در حال اجرا'),
        ('paused', 'متوقف شده'),
        ('completed', 'تکمیل شده'),
    ]
    name = models.CharField(max_length=100, verbose_name="نام کمپین")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='paused')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

class MessageLog(models.Model):
    contact = models.ForeignKey(Contact, on_delete=models.CASCADE, verbose_name="مخاطب")
    account = models.ForeignKey(WhatsAppAccount, on_delete=models.SET_NULL, null=True, verbose_name="اکانت")
    template = models.ForeignKey(MessageTemplate, on_delete=models.SET_NULL, null=True, verbose_name="قالب پیام")
    status = models.CharField(max_length=20, verbose_name="وضعیت")
    timestamp = models.DateTimeField(auto_now_add=True, verbose_name="زمان")

    def __str__(self):
        return f"{self.contact.phone} - {self.status}"

class Settings(models.Model):
    min_delay = models.IntegerField(default=180, verbose_name="حداقل تاخیر (ثانیه)")
    max_delay = models.IntegerField(default=420, verbose_name="حداکثر تاخیر (ثانیه)")
    max_messages_per_hour = models.IntegerField(default=15, verbose_name="حداکثر پیام در ساعت")
    max_messages_per_day = models.IntegerField(default=100, verbose_name="حداکثر پیام در روز")
    batch_size = models.IntegerField(default=5, verbose_name="اندازه هر دسته")
    long_break_min = models.IntegerField(default=900, verbose_name="حداقل استراحت طولانی (ثانیه)")
    long_break_max = models.IntegerField(default=1800, verbose_name="حداکثر استراحت طولانی (ثانیه)")
    working_hours_start = models.IntegerField(default=9, verbose_name="ساعت شروع کار")
    working_hours_end = models.IntegerField(default=20, verbose_name="ساعت پایان کار")

    class Meta:
        verbose_name = "تنظیمات"
        verbose_name_plural = "تنظیمات"
