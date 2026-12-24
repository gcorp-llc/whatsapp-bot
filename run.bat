@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0"

echo ============================================
echo   واتساپ‌یار - راه انداز خودکار
echo ============================================

where python >nul 2>nul
if errorlevel 1 (
    echo [خطا] Python نصب نیست. ابتدا Python 3.11 یا بالاتر را نصب کنید.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/5] ساخت محیط مجازی...
    python -m venv .venv
    if errorlevel 1 goto :error
)

set "PY=.venv\Scripts\python.exe"

echo [2/5] نصب و بروزرسانی پکیج ها...
"%PY%" -m pip install --disable-pip-version-check -q --upgrade pip
"%PY%" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 goto :error

echo [3/5] بررسی مرورگر Playwright...
"%PY%" -m playwright install chromium
if errorlevel 1 (
    echo [هشدار] نصب از سرور اصلی ناموفق بود؛ تلاش با سرور جایگزین...
    set "PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright"
    "%PY%" -m playwright install chromium
    set "PLAYWRIGHT_DOWNLOAD_HOST="
)
"%PY%" -c "from playwright.sync_api import sync_playwright; import sys; p=sync_playwright().start(); ok=__import__('pathlib').Path(p.chromium.executable_path).exists(); p.stop(); sys.exit(0 if ok else 1)"
if errorlevel 1 echo [هشدار] مرورگر Chromium نصب نشد؛ بعدا دستور python -m playwright install chromium را اجرا کنید.

if not exist ".env" (
    if exist ".env.example" copy ".env.example" ".env" >nul
)

if not exist "theme\static\css\dist\styles.css" (
    echo [4/5] ساخت فایل استایل Tailwind...
    "%PY%" manage.py tailwind build
)

echo [5/5] اعمال دیتابیس و بررسی سلامت...
"%PY%" manage.py migrate --noinput
if errorlevel 1 goto :error
"%PY%" manage.py bot_check

echo.
echo سرور در حال اجرا است: http://127.0.0.1:8000
start "" http://127.0.0.1:8000/
"%PY%" manage.py runserver 127.0.0.1:8000
exit /b 0

:error
echo.
echo [خطا] اجرای راه انداز ناموفق بود. پیام بالا را بررسی کنید.
pause
exit /b 1
