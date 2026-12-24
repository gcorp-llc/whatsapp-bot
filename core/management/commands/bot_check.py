"""بررسی سلامت نصب و پیش‌نیازهای اجرای ربات واتساپ."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection

REQUIRED_PACKAGES = [
    "django",
    "playwright",
    "pandas",
    "openpyxl",
    "PIL",
    "dotenv",
]


class Command(BaseCommand):
    help = "بررسی نصب پایتون، پکیج‌ها، مرورگر Playwright، دیتابیس و پوشه‌ها"

    def handle(self, *args, **options):
        # در کنسول‌های ویندوزی با کدپیج غیر UTF-8، چاپ متن فارسی خطا ندهد.
        for stream in (sys.stdout, getattr(self.stdout, "_out", None)):
            try:
                if stream is not None and hasattr(stream, "reconfigure"):
                    stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

        ok = True
        self.stdout.write(self.style.MIGRATE_HEADING("بررسی سلامت واتساپ‌یار"))
        self.stdout.write(f"نسخه پایتون: {sys.version.split()[0]}")

        for module_name in REQUIRED_PACKAGES:
            try:
                module = importlib.import_module(module_name)
                version = getattr(module, "__version__", "")
                self.stdout.write(self.style.SUCCESS(f"[OK] {module_name} {version}"))
            except Exception as exc:
                ok = False
                self.stdout.write(self.style.ERROR(f"[FAIL] {module_name}: {exc}"))

        # بررسی مرورگر Chromium پلی‌رایت
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                executable = Path(p.chromium.executable_path)
                if executable.exists():
                    self.stdout.write(self.style.SUCCESS(f"[OK] Chromium: {executable}"))
                else:
                    ok = False
                    self.stdout.write(
                        self.style.ERROR(
                            "[FAIL] مرورگر Chromium نصب نیست. دستور «python -m playwright install chromium» را اجرا کنید؛ "
                            "در صورت خطای 403 از PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright استفاده کنید."
                        )
                    )
        except Exception as exc:
            ok = False
            self.stdout.write(self.style.ERROR(f"[FAIL] Playwright: {exc}"))

        # بررسی پوشه‌های برنامه
        important_dirs = [
            Path(settings.BASE_DIR) / "media",
            Path(getattr(settings, "WHATSAPP_PROFILES_DIR", settings.BASE_DIR / "chrome_profiles")),
            Path(settings.BASE_DIR) / "logs",
        ]
        for directory in important_dirs:
            try:
                directory.mkdir(parents=True, exist_ok=True)
                self.stdout.write(self.style.SUCCESS(f"[OK] پوشه: {directory}"))
            except Exception as exc:
                ok = False
                self.stdout.write(self.style.ERROR(f"[FAIL] ساخت پوشه {directory}: {exc}"))

        # بررسی اتصال دیتابیس و مهاجرت‌ها
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            self.stdout.write(self.style.SUCCESS("[OK] اتصال به دیتابیس برقرار است."))
        except Exception as exc:
            ok = False
            self.stdout.write(self.style.ERROR(f"[FAIL] دیتابیس: {exc}"))

        css_path = Path(settings.BASE_DIR) / "theme" / "static" / "css" / "dist" / "styles.css"
        if css_path.exists():
            self.stdout.write(self.style.SUCCESS("[OK] فایل CSS کامپایل‌شده موجود است."))
        else:
            self.stdout.write(
                self.style.WARNING("[WARN] فایل CSS پیدا نشد؛ دستور «python manage.py tailwind build» را اجرا کنید.")
            )

        if ok:
            self.stdout.write(self.style.SUCCESS("\nهمه پیش‌نیازها آماده است. با «python manage.py runserver» اجرا کنید."))
        else:
            self.stdout.write(self.style.ERROR("\nبرخی پیش‌نیازها ناقص است؛ موارد FAIL را برطرف کنید."))
