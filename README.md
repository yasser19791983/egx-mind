# عقل البورصة المصرية — الموقع

صفحات ثابتة لأسهم البورصة المصرية، بتتولد من `scripts/build.py`.
مفيش سيرفر ومفيش قاعدة بيانات: كل صفحة ملف، والتحديث اليومي بيعيد بناء الملفات ويرفعها.

- الأرقام: فيد البورصة المصرية المتأخر (EGID) + مؤشرات TradingView.
- الأسماء العربية والقطاعات: من نفس الفيد (`ARB_NAME` / `arabic_desc`).
- البناء: `python3 scripts/fetch.py && OUT_DIR=. python3 scripts/build.py`
- التحديث اليومي: `deploy/README.md`

الروابط: `/stocks/<CODE>` و `/sectors/<slug>` (بدون `.html`).
