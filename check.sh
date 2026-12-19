#!/usr/bin/env bash
# فحص سريع قبل النشر: صيغة Python + اختبارات المولّدات + الوحدات + مسارات الويب + وجود الملفات.
set -euo pipefail

cd "$(dirname "$0")"

echo "→ فحص صيغة Python"
python3 -m compileall -q bot scripts tests

echo "→ فحص صيغة JavaScript"
if command -v node >/dev/null 2>&1; then
  node --check mini/app.js
  node --check admin_ui/app.js
else
  echo "  (node مش موجود — تخطي فحص JS)"
fi

echo "→ اختبارات المولّدات"
python3 -m tests.test_builders

echo "→ اختبارات الوحدات النقية (حسابات/نقاط/مزوّدين/قراءة ملفات/initData)"
python3 -m tests.test_core

echo "→ اختبار تكامل السيرفر والـ API (aiohttp + SQLite)"
python3 -m tests.test_web

echo "→ اختبار سلوك الجروبات (منشن/ردود)"
python3 -m tests.test_groups

echo "→ اختبار تغطية الترجمة (تطبيق + لوحة)"
python3 -m tests.test_i18n

echo "→ اختبار التشغيل الكامل بالويبهوك (محتاج aiogram 3)"
if python3 -c "import aiogram, sys; sys.exit(0 if aiogram.__version__.startswith('3.') else 1)" >/dev/null 2>&1; then
  python3 -m tests.smoke_test
else
  echo "  (aiogram 3 مش متثبّت هنا — الاختبار ده بيتشغّل تلقائيًا على VPS بعد pip install)"
fi

echo "→ فحص وجود الملفات"
for f in \
  bot/main.py bot/handlers.py bot/web_routes.py bot/builders.py \
  bot/accounts.py bot/providers.py bot/quota.py bot/readers.py bot/webapp_auth.py \
  providers.example.json \
  mini/index.html mini/style.css mini/app.js mini/logo.svg mini/logo.png \
  admin_ui/index.html admin_ui/style.css admin_ui/app.js admin_ui/logo.svg admin_ui/logo.png \
  requirements.txt .env.example README.md; do
  [ -f "$f" ] || { echo "مفقود: $f"; exit 1; }
done

echo "→ كل حاجة تمام ✅"
