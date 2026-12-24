from __future__ import annotations

import re

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from .phone import PhoneError, format_phone_display, normalize_phone


def _int_validator(min_value=0, max_value=None):
    validators = [MinValueValidator(min_value)]
    if max_value is not None:
        validators.append(MaxValueValidator(max_value))
    return validators


class WhatsAppAccount(models.Model):
    STATUS_CHOICES = [
        ("connected", "متصل"),
        ("disconnected", "قطع"),
        ("scanning", "در حال اسکن"),
    ]

    name = models.CharField(max_length=100, verbose_name="نام اکانت")
    phone = models.CharField(max_length=20, blank=True, null=True, verbose_name="شماره تلفن")
    session_path = models.CharField(max_length=255, unique=True, verbose_name="مسیر سشن")
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default="disconnected", verbose_name="وضعیت"
    )
    is_active = models.BooleanField(default=True, verbose_name="فعال در کمپین")
    notes = models.CharField(max_length=255, blank=True, verbose_name="یادداشت")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="تاریخ ایجاد")
    last_used = models.DateTimeField(null=True, blank=True, verbose_name="آخرین استفاده")
    last_connected_at = models.DateTimeField(null=True, blank=True, verbose_name="آخرین اتصال")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "اکانت واتساپ"
        verbose_name_plural = "اکانت‌های واتساپ"
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    @property
    def is_connected(self) -> bool:
        return self.status == "connected"

    @property
    def phone_display(self) -> str:
        return format_phone_display(self.phone or "")

    def mark_connected(self):
        self.status = "connected"
        now = timezone.now()
        self.last_connected_at = now
        self.save(update_fields=["status", "last_connected_at", "updated_at"])

    def mark_disconnected(self):
        self.status = "disconnected"
        self.save(update_fields=["status", "updated_at"])


class Contact(models.Model):
    STATUS_CHOICES = [
        ("pending", "در انتظار"),
        ("sent", "ارسال شده"),
        ("failed", "ناموفق"),
        ("invalid", "نامعتبر"),
    ]

    name = models.CharField(max_length=255, verbose_name="نام")
    phone = models.CharField(max_length=20, unique=True, verbose_name="شماره تلفن")
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default="pending", verbose_name="وضعیت"
    )
    sent_at = models.DateTimeField(null=True, blank=True, verbose_name="زمان ارسال")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="تاریخ افزودن")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "مخاطب"
        verbose_name_plural = "مخاطبین"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["phone"]),
        ]

    def __str__(self):
        return f"{self.name} ({self.phone})"

    def clean(self):
        try:
            self.phone = normalize_phone(self.phone)
        except PhoneError as exc:
            raise ValidationError({"phone": str(exc)})

    def save(self, *args, **kwargs):
        try:
            self.phone = normalize_phone(self.phone)
        except PhoneError:
            # در صورت نامعتبر بودن در فرم‌ها اعتبارسنجی جداگانه انجام می‌شود
            pass
        super().save(*args, **kwargs)

    @property
    def phone_display(self) -> str:
        return format_phone_display(self.phone)

    @property
    def status_badge(self) -> str:
        return {
            "pending": "amber",
            "sent": "emerald",
            "failed": "rose",
            "invalid": "slate",
        }.get(self.status, "slate")


class MessageTemplate(models.Model):
    name = models.CharField(max_length=100, verbose_name="نام قالب", default="قالب بدون نام")
    content = models.TextField(verbose_name="متن پیام")
    image = models.ImageField(upload_to="templates/", null=True, blank=True, verbose_name="تصویر (اختیاری)")
    is_active = models.BooleanField(default=True, verbose_name="فعال")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="تاریخ ایجاد")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "قالب پیام"
        verbose_name_plural = "قالب‌های پیام"
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    def render_for(self, contact) -> str:
        """جایگذاری متغیرهای پشتیبانی‌شده در متن قالب."""
        replacements = {
            "{name}": contact.name or "",
            "{phone}": str(contact.phone or ""),
            "{date}": timezone.localtime().strftime("%Y-%m-%d"),
        }
        text = self.content or ""
        for key, value in replacements.items():
            text = text.replace(key, value)
        return text

    @property
    def variables(self):
        return sorted(set(re.findall(r"\{[a-zA-Z_]+\}", self.content or "")))


class AutoReply(models.Model):
    MATCH_TYPE_CHOICES = [
        ("contains", "شامل باشد"),
        ("exact", "دقیقاً برابر باشد"),
        ("starts_with", "شروع شود با"),
        ("regex", "عبارت منظم (Regex)"),
    ]

    keyword = models.CharField(max_length=100, verbose_name="کلمه کلیدی")
    response = models.TextField(verbose_name="پاسخ")
    match_type = models.CharField(
        max_length=20, choices=MATCH_TYPE_CHOICES, default="contains", verbose_name="نوع تطبیق"
    )
    priority = models.PositiveIntegerField(default=10, verbose_name="اولویت")
    is_active = models.BooleanField(default=True, verbose_name="فعال")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="تاریخ ایجاد")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "پاسخ خودکار"
        verbose_name_plural = "پاسخ‌های خودکار"
        ordering = ["priority", "-created_at"]

    def __str__(self):
        return self.keyword

    def clean(self):
        super().clean()
        if self.match_type == "regex":
            try:
                re.compile(self.keyword)
            except re.error as exc:
                raise ValidationError({"keyword": f"الگوی Regex نامعتبر است: {exc}"})

    def matches(self, text: str) -> bool:
        text = (text or "").strip()
        keyword = (self.keyword or "").strip()
        if not keyword:
            return False
        haystack = text.lower()
        needle = keyword.lower()
        if self.match_type == "exact":
            return haystack == needle
        if self.match_type == "starts_with":
            return haystack.startswith(needle)
        if self.match_type == "regex":
            try:
                return re.search(keyword, text, flags=re.IGNORECASE) is not None
            except re.error:
                return False
        return needle in haystack


class Campaign(models.Model):
    STATUS_CHOICES = [
        ("running", "در حال اجرا"),
        ("paused", "متوقف شده"),
        ("completed", "تکمیل شده"),
    ]

    name = models.CharField(max_length=100, unique=True, verbose_name="نام کمپین")
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default="paused", verbose_name="وضعیت"
    )
    started_at = models.DateTimeField(null=True, blank=True, verbose_name="زمان شروع")
    finished_at = models.DateTimeField(null=True, blank=True, verbose_name="زمان پایان")
    last_error = models.TextField(blank=True, verbose_name="آخرین خطا")
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "کمپین"
        verbose_name_plural = "کمپین‌ها"
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    @classmethod
    def get_default(cls):
        campaign, _ = cls.objects.get_or_create(name="Default Campaign")
        return campaign

    @property
    def is_running(self) -> bool:
        return self.status == "running"

    def mark_running(self):
        self.status = "running"
        self.started_at = timezone.now()
        self.finished_at = None
        self.last_error = ""
        self.save(update_fields=["status", "started_at", "finished_at", "last_error", "updated_at"])

    def mark_paused(self, error: str = ""):
        self.status = "paused"
        self.last_error = error or ""
        self.save(update_fields=["status", "last_error", "updated_at"])

    def mark_completed(self):
        self.status = "completed"
        self.finished_at = timezone.now()
        self.save(update_fields=["status", "finished_at", "updated_at"])


class MessageLog(models.Model):
    STATUS_CHOICES = [
        ("sent", "ارسال موفق"),
        ("failed", "ناموفق"),
        ("invalid", "شماره نامعتبر"),
    ]

    contact = models.ForeignKey(
        Contact, on_delete=models.CASCADE, verbose_name="مخاطب", related_name="logs"
    )
    account = models.ForeignKey(
        WhatsAppAccount,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="اکانت",
        related_name="logs",
    )
    template = models.ForeignKey(
        MessageTemplate,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="قالب پیام",
        related_name="logs",
    )
    campaign = models.ForeignKey(
        Campaign,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="کمپین",
        related_name="logs",
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, verbose_name="وضعیت")
    error_message = models.TextField(blank=True, verbose_name="پیام خطا")
    timestamp = models.DateTimeField(auto_now_add=True, verbose_name="زمان", db_index=True)

    class Meta:
        verbose_name = "گزارش ارسال"
        verbose_name_plural = "گزارش‌های ارسال"
        ordering = ["-timestamp", "-id"]
        indexes = [
            models.Index(fields=["status", "timestamp"]),
        ]

    def __str__(self):
        return f"{self.contact.phone} - {self.get_status_display()}"


class Settings(models.Model):
    """تنظیمات سراسری برنامه (تک‌ردیفی با شناسه ۱)."""

    min_delay = models.IntegerField(default=180, verbose_name="حداقل تاخیر (ثانیه)")
    max_delay = models.IntegerField(default=420, verbose_name="حداکثر تاخیر (ثانیه)")
    max_messages_per_hour = models.IntegerField(default=15, verbose_name="حداکثر پیام در ساعت")
    max_messages_per_day = models.IntegerField(default=100, verbose_name="حداکثر پیام در روز")
    batch_size = models.IntegerField(default=5, verbose_name="اندازه هر دسته")
    long_break_min = models.IntegerField(default=900, verbose_name="حداقل استراحت طولانی (ثانیه)")
    long_break_max = models.IntegerField(default=1800, verbose_name="حداکثر استراحت طولانی (ثانیه)")
    working_hours_start = models.IntegerField(
        default=9, verbose_name="ساعت شروع کار", validators=_int_validator(0, 23)
    )
    working_hours_end = models.IntegerField(
        default=20, verbose_name="ساعت پایان کار", validators=_int_validator(0, 24)
    )
    # تنظیمات مرورگر و شبیه‌سازی رفتار انسانی
    headless = models.BooleanField(default=True, verbose_name="اجرای مرورگر در پس‌زمینه (Headless)")
    simulate_typing = models.BooleanField(default=True, verbose_name="شبیه‌سازی تایپ انسانی")
    typing_delay_min = models.IntegerField(default=20, verbose_name="حداقل تاخیر تایپ (میلی‌ثانیه)")
    typing_delay_max = models.IntegerField(default=90, verbose_name="حداکثر تاخیر تایپ (میلی‌ثانیه)")
    # پاسخ خودکار
    auto_reply_enabled = models.BooleanField(default=True, verbose_name="پاسخ خودکار فعال")
    auto_reply_cooldown = models.IntegerField(default=600, verbose_name="فاصله پاسخ به هر مخاطب (ثانیه)")

    class Meta:
        verbose_name = "تنظیمات"
        verbose_name_plural = "تنظیمات"

    def __str__(self):
        return "تنظیمات سیستم"

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def save(self, *args, **kwargs):
        # تضمین تک‌ردیفی بودن تنظیمات
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):  # جلوگیری از حذف تنظیمات اصلی
        return super().delete(*args, **kwargs)

    @property
    def batch_break_enabled(self) -> bool:
        return bool(self.batch_size and self.batch_size > 0)
