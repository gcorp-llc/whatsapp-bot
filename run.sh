#!/usr/bin/env bash
set -e
export PYTHONUTF8=1
cd "$(dirname "$0")"

echo "============================================"
echo "  واتساپ‌یار - راه‌انداز خودکار"
echo "============================================"

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python"
fi

if [ ! -d ".venv" ]; then
  echo "[1/5] ساخت محیط مجازی..."
  "$PYTHON_BIN" -m venv .venv
fi
PY=".venv/bin/python"

echo "[2/5] نصب و بروزرسانی پکیج‌ها..."
"$PY" -m pip install --disable-pip-version-check -q --upgrade pip
"$PY" -m pip install --disable-pip-version-check -q -r requirements.txt

echo "[3/5] نصب مرورگر Playwright..."
if ! "$PY" -m playwright install chromium; then
  echo "[هشدار] نصب از سرور اصلی ناموفق بود؛ تلاش با سرور جایگزین..."
  PLAYWRIGHT_DOWNLOAD_HOST="https://cdn.npmmirror.com/binaries/playwright" "$PY" -m playwright install chromium || \
    echo "[هشدار] مرورگر Chromium نصب نشد؛ بعدا دستور python -m playwright install chromium را اجرا کنید."
fi

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
fi

if [ ! -f "theme/static/css/dist/styles.css" ]; then
  echo "[4/5] ساخت فایل استایل Tailwind..."
  "$PY" manage.py tailwind build
fi

echo "[5/5] اعمال دیتابیس و بررسی سلامت..."
"$PY" manage.py migrate --noinput
"$PY" manage.py bot_check

echo "سرور در حال اجرا است: http://127.0.0.1:8000"
"$PY" manage.py runserver 127.0.0.1:8000
