#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""جلب أرقام السوق من فيد البورصة المصرية المتأخر (EGID) — مصدر واحد، مفيش أي مصدر تاني.

بيتكتب:
  data/feed.json     — صف لكل سهم: السعر والحجم والقيمة و52 أسبوع والأسماء العربية والقطاع.
  data/sectors.json  — مؤشر كل قطاع من نفس الفيد.

المؤشرات الفنية (متوسطات، RSI، ATR، فترات) مش بتتجاب من أي مكان: بتتحسب في build.py
من الشموع اليومية المخزنة في data/candles.
"""
import json, os, sys, gzip, datetime, urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
BASE = "https://feed.egitdns.net"
HDR = {"User-Agent": "Mozilla/5.0 (Linux; Android 13)", "Referer": "https://www.egidegypt.com/",
       "Accept-Encoding": "gzip", "Accept": "application/json"}

def get(path):
    req = urllib.request.Request(BASE + path, headers=HDR)
    with urllib.request.urlopen(req, timeout=45) as r:
        raw = r.read()
    if raw[:2] == b"\x1f\x8b": raw = gzip.decompress(raw)
    return json.loads(raw.decode("utf-8"))

def main():
    os.makedirs(DATA, exist_ok=True)
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2)))
    feed = get("/api/DelayedFeed/getTickerInfo")
    json.dump({"fetched_at": now.isoformat(timespec="seconds"), "rows": feed},
              open(os.path.join(DATA, "feed.json"), "w"), ensure_ascii=False)
    print("feed rows:", len(feed))
    try:
        sec = get("/api/DelayedFeed/getsectorindex")
        json.dump({"fetched_at": now.isoformat(timespec="seconds"), "rows": sec},
                  open(os.path.join(DATA, "sectors.json"), "w"), ensure_ascii=False)
        print("sector indices:", len(sec))
    except Exception as ex:
        print("sector index failed:", ex, file=sys.stderr)

if __name__ == "__main__":
    main()
