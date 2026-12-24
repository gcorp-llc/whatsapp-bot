"""فیلترهای قالب برای نمایش اعداد فارسی، تاریخ شمسی و قالب‌بندی وضعیت‌ها."""

from django import template
from django.utils import timezone

register = template.Library()

_PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

def gregorian_to_jalali(gy: int, gm: int, gd: int):
    """تبدیل تاریخ میلادی به شمسی (الگوریتم استاندارد جلالی)."""
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        355666
        + (365 * gy)
        + ((gy2 + 3) // 4)
        - ((gy2 + 99) // 100)
        + ((gy2 + 399) // 400)
        + gd
        + g_d_m[gm - 1]
    )
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + (days // 31)
        jd = 1 + (days % 31)
    else:
        jm = 7 + ((days - 186) // 30)
        jd = 1 + ((days - 186) % 30)
    return jy, jm, jd


JALALI_MONTHS = [
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
]


@register.filter(name="fa_digits")
def fa_digits(value):
    if value is None:
        return ""
    return str(value).translate(_PERSIAN_DIGITS)


@register.filter(name="jalali")
def jalali(value, with_time: bool = True):
    """نمایش تاریخ شمسی با ارقام فارسی."""
    if not value:
        return "—"
    if hasattr(value, "tzinfo") and timezone.is_aware(value):
        value = timezone.localtime(value)
    jy, jm, jd = gregorian_to_jalali(value.year, value.month, value.day)
    result = f"{jd} {JALALI_MONTHS[jm - 1]} {jy}"
    if with_time:
        result += f" - {value.strftime('%H:%M')}"
    return result.translate(_PERSIAN_DIGITS)


@register.filter(name="jalali_short")
def jalali_short(value):
    return jalali(value, with_time=False)


@register.filter(name="duration_fa")
def duration_fa(seconds):
    """نمایش خوانای مدت‌زمان به فارسی."""
    try:
        total = int(seconds)
    except (TypeError, ValueError):
        return "—"
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    parts = []
    if hours:
        parts.append(f"{fa_digits(hours)} ساعت")
    if minutes:
        parts.append(f"{fa_digits(minutes)} دقیقه")
    if secs or not parts:
        parts.append(f"{fa_digits(secs)} ثانیه")
    return " و ".join(parts)


@register.filter(name="percent")
def percent(part, total):
    try:
        part, total = float(part), float(total)
        if total <= 0:
            return 0
        return round(part * 100 / total)
    except (TypeError, ValueError):
        return 0
