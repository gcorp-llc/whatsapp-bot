"""ورود و خروج مخاطبین از فایل اکسل / CSV."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field

import pandas as pd
from django.db import transaction

from core.models import Contact
from core.phone import PhoneError, normalize_phone

NAME_HEADERS = {
    "name",
    "نام",
    "نام مخاطب",
    "نام و نام خانوادگی",
    "full name",
    "fullname",
    "contact",
}
PHONE_HEADERS = {
    "phone number",
    "phone",
    "mobile",
    "tel",
    "telephone",
    "شماره تلفن",
    "شماره",
    "موبایل",
    "شماره موبایل",
    "تلفن",
    "شماره تماس",
}


@dataclass
class ImportResult:
    imported: int = 0
    updated: int = 0
    duplicates: int = 0
    invalid: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def total_rows(self) -> int:
        return self.imported + self.updated + self.duplicates + self.invalid


def _normalize_header(value) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"[\u200c\s_\-]+", " ", text)
    return text.strip()


def _pick_column(columns, candidates) -> object | None:
    normalized = {_normalize_header(col): col for col in columns}
    for col in columns:
        if _normalize_header(col) in candidates:
            return col
    # جستجوی نسبی (مثلاً "Phone Number (Mobile)")
    for norm, original in normalized.items():
        for candidate in candidates:
            if candidate in norm:
                return original
    return None


def parse_contacts_file(file_obj, default_country_code="98") -> list[dict]:
    """خواندن فایل اکسل (xlsx/xls) یا CSV و برگرداندن ردیف‌های تمیز شده."""
    name = getattr(file_obj, "name", "") or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""

    if ext == "csv":
        raw = file_obj.read()
        if isinstance(raw, bytes):
            try:
                raw = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                raw = raw.decode("cp1256", errors="replace")
        try:
            sample = raw[:2048]
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
            df = pd.read_csv(io.StringIO(raw), sep=dialect.delimiter)
        except Exception:
            df = pd.read_csv(io.StringIO(raw))
    else:
        df = pd.read_excel(file_obj)

    if df.empty:
        raise ValueError("فایل انتخاب‌شده خالی است.")

    name_col = _pick_column(df.columns, NAME_HEADERS)
    phone_col = _pick_column(df.columns, PHONE_HEADERS)

    if phone_col is None:
        raise ValueError(
            "ستون شماره تلفن پیدا نشد. لطفاً از ستون «Phone Number» یا «شماره تلفن» استفاده کنید."
        )

    rows = []
    for index, row in df.iterrows():
        raw_name = row.get(name_col) if name_col is not None else ""
        raw_phone = row.get(phone_col)
        if pd.isna(raw_name):
            raw_name = ""
        if pd.isna(raw_phone):
            raw_phone = ""
        name_text = str(raw_name).strip()
        if not name_text and not str(raw_phone).strip():
            continue
        rows.append({"row": int(index) + 2, "name": name_text, "raw_phone": raw_phone})
    return rows


def import_contacts(file_obj, default_country_code="98") -> ImportResult:
    """ورود مخاطبین به دیتابیس با گزارش دقیق ردیف‌های نامعتبر و تکراری."""
    rows = parse_contacts_file(file_obj, default_country_code)
    result = ImportResult()

    existing = set(Contact.objects.values_list("phone", flat=True))

    with transaction.atomic():
        for item in rows:
            row_no = item["row"]
            try:
                phone = normalize_phone(item["raw_phone"], default_country_code)
            except PhoneError:
                result.invalid += 1
                if len(result.errors) < 10:
                    result.errors.append(f"ردیف {row_no}: شماره «{item['raw_phone']}» نامعتبر است.")
                continue

            name = item["name"] or f"مخاطب {phone}"
            if phone in existing:
                # به‌روزرسانی نام در صورت خالی بودن نام قبلی
                contact = Contact.objects.filter(phone=phone).first()
                if contact and (not contact.name or contact.name.startswith("مخاطب ")) and item["name"]:
                    contact.name = name
                    contact.save(update_fields=["name", "updated_at"])
                    result.updated += 1
                else:
                    result.duplicates += 1
                continue

            Contact.objects.create(name=name, phone=phone)
            existing.add(phone)
            result.imported += 1

    return result


def export_contacts_csv() -> str:
    """خروجی CSV (سازگار با اکسل) از تمام مخاطبین."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Name", "Phone Number", "Status", "Sent At"])
    for contact in Contact.objects.all().order_by("id"):
        writer.writerow(
            [
                contact.name,
                contact.phone,
                contact.get_status_display(),
                contact.sent_at.strftime("%Y-%m-%d %H:%M") if contact.sent_at else "",
            ]
        )
    data = output.getvalue()
    # BOM برای نمایش صحیح فارسی در Excel
    return "\ufeff" + data


def sample_contacts_xlsx() -> bytes:
    """ساخت فایل اکسل نمونه برای دانلود کاربر."""
    from io import BytesIO

    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Contacts"
    ws.append(["Name", "Phone Number"])
    ws.append(["علی رضایی", "09121234567"])
    ws.append(["سارا محمدی", "09351234567"])
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
