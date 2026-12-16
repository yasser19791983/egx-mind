# عقل البورصة المصرية — الموقع

صفحات ثابتة لأسهم البورصة المصرية، بتتولد من `scripts/build.py`.
كل صفحة بتتحدّث بعد قفل السوق. مفيش سيرفر ومفيش قاعدة بيانات.

- البناء: `python3 scripts/fetch.py && python3 scripts/build.py`
- النشر: commit + push على الفرع `main` → GitHub Pages بيبني لوحده.
