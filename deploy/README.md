# طريقة التحديث اليومي

الموقع صفحات ثابتة. مفيش سيرفر بيشغّله — فيه بس عملية بتعيد بناء الملفات وترفعها.

`scripts/fetch.py` بيجيب من مصدرين: فيد البورصة المصرية المتأخر (أسعار + الأسماء العربية + القطاعات)
و TradingView (المؤشرات الفنية). `scripts/build.py` بيبني 230 صفحة سهم + 18 قطاع + الفهارس + sitemap.xml.

## الخيار 1: البوت على Railway (المفضّل)

البوت شغال 24 ساعة أصلًا، فمش محتاجين أي حاجة جديدة:

1. في Railway: Variables → أضف `SITE_GIT_TOKEN` = توكن GitHub بصلاحية كتابة على ريبو `egx-mind`.
2. مرة واحدة: `git clone https://x-access-token:$SITE_GIT_TOKEN@github.com/yasser19791983/egx-mind.git /data/egx-mind`
3. كل يوم بعد القفل (15:15 القاهرة، الأحد–الخميس): `bash /data/egx-mind/deploy/publish_site.sh`

الاسكربت بيسحب آخر نسخة، بيجيب أرقام السوق، بيبني الصفحات، ويرفع لو فيه تغيير.

## الخيار 2: GitHub Actions (جاهز، محتاج صلاحية)

`deploy/daily.yml` جاهز ومكتوب فيه إنه يشتغل 13:15 UTC الأحد–الخميس.
نقله لـ `.github/workflows/daily.yml` والرفع محتاج توكن فيه صلاحية `workflow`.

## إعادة البناء يدويًا

```bash
python3 scripts/fetch.py && OUT_DIR=. python3 scripts/build.py
```

## ملاحظة على الفيد

فيد EGID مجاني وغير موثق رسميًا. طلب واحد كل بناء كفاية — متزودش عنه.
