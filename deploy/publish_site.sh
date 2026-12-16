#!/bin/bash
# يشتغل من جوه نسخة من الريبو ده على سيرفر البوت (Railway)، بعد قفل السوق.
# محتاج متغير بيئة SITE_GIT_TOKEN فيه توكن كتابة على ريبو egx-mind.
set -e
cd "$(dirname "$0")/.."
git pull --rebase --quiet
python3 scripts/fetch.py
OUT_DIR=. python3 scripts/build.py
git add -A
if git diff --cached --quiet; then echo "no change"; exit 0; fi
git commit -qm "تحديث $(date -u '+%Y-%m-%d %H:%M UTC')"
git push --quiet
echo "published $(date -u '+%Y-%m-%d %H:%M UTC')"
