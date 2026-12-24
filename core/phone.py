"""ابزارهای استانداردسازی و اعتبارسنجی شماره تلفن.

تمام شماره‌ها به فرمت بین‌المللی بدون علامت `+` (مثلاً 989121234567) ذخیره می‌شوند
تا ارسال پیام از طریق لینک wa.me / web.whatsapp.com به‌صورت یکدست انجام شود.
"""

from __future__ import annotations

import re

DEFAULT_COUNTRY_CODE = "98"

# نگاشت ارقام فارسی و عربی به لاتین
_DIGIT_MAP = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789",
)

_PHONE_RE = re.compile(r"^\d{10,15}$")


class PhoneError(ValueError):
    """شماره تلفن نامعتبر است."""


def normalize_phone(raw, default_country_code: str = DEFAULT_COUNTRY_CODE) -> str:
    """شماره تلفن را به فرمت بین‌المللی (بدون +) تبدیل می‌کند.

    ورودی‌های پشتیبانی‌شده:
    - 09123456789  -> 989123456789
    - +98 912 345 6789 -> 989123456789
    - 00989123456789 -> 989123456789
    - 9123456789 -> 989123456789
    - 989121234567.0 (سلول عددی اکسل) -> 989121234567
    """
    if raw is None:
        raise PhoneError("شماره تلفن خالی است.")

    text = str(raw).translate(_DIGIT_MAP).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        raise PhoneError("شماره تلفن خالی است.")

    # حذف بخش اعشاری سلول‌های عددی اکسل
    if text.endswith(".0"):
        text = text[:-2]

    # حذف کاراکترهای غیرعددی به‌جز علامت +
    text = re.sub(r"[^\d+]", "", text)
    if text.startswith("+"):
        text = text[1:]

    # حذف پیشوندهای بین‌المللی
    if text.startswith("00"):
        text = text[2:]

    country = re.sub(r"\D", "", str(default_country_code or DEFAULT_COUNTRY_CODE))
    if not country:
        country = DEFAULT_COUNTRY_CODE

    if text.startswith("0"):
        text = country + text[1:]
    elif not text.startswith(country):
        text = country + text

    if not _PHONE_RE.match(text):
        raise PhoneError(f"شماره تلفن نامعتبر است: {raw}")

    return text


def phone_search_digits(raw) -> str:
    """تبدیل عبارت جستجوی کاربر به بخشی از شماره که با فرمت ذخیره‌شده هم‌خوانی دارد.

    مثلاً «۰۹۳۵» به «935» تبدیل می‌شود تا با شماره ذخیره‌شده «989351234567» تطبیق یابد.
    """
    text = str(raw or "").translate(_DIGIT_MAP)
    text = re.sub(r"\D", "", text)
    if text.startswith("00"):
        text = text[2:]
    elif text.startswith("0"):
        text = text[1:]
    return text


def is_valid_phone(raw, default_country_code: str = DEFAULT_COUNTRY_CODE) -> bool:
    try:
        normalize_phone(raw, default_country_code)
        return True
    except PhoneError:
        return False


def format_phone_display(phone: str) -> str:
    """نمایش خوانا برای شماره‌های ایرانی: +98 912 345 6789"""
    digits = re.sub(r"\D", "", str(phone or ""))
    if digits.startswith("98") and len(digits) == 12:
        return f"+98 {digits[2:5]} {digits[5:8]} {digits[8:]}"
    if digits:
        return "+" + digits
    return ""


def wa_link(phone: str, text: str = "") -> str:
    """ساخت لینک کلیک‌شو واتساپ برای یک شماره."""
    try:
        digits = normalize_phone(phone)
    except PhoneError:
        digits = re.sub(r"\D", "", str(phone or ""))
    base = f"https://wa.me/{digits}"
    if text:
        from urllib.parse import quote

        base += f"?text={quote(text)}"
    return base
