#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""جلب أرقام السوق لمشروع الموقع.

مصدرين:
  1) فيد البورصة المصرية المتأخر (EGID) — نفس الفيد اللي البوت بيقرا منه.
     فيه الاسم العربي، الاسم الإنجليزي، القطاع بالعربي، السعر، الحجم، القيمة،
     عدد الصفقات، مدى 52 أسبوع، متوسط 5/30 يوم، القيمة السوقية، EPS، م.ربحية، عائد التوزيعات.
  2) TradingView screener — للمؤشرات اللي الفيد مش فيه (RSI، متوسطات 20/50/200، ATR، مدى شهر/3 شهور، تغير الفترات).

بيتكتب: data/feed.json و data/snapshot.json. مفيش مفاتيح ولا دفع.
"""
import json, os, sys, gzip, datetime, urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
FEED_URL = "https://feed.egitdns.net/api/DelayedFeed/getTickerInfo"
TV_URL = "https://scanner.tradingview.com/egypt/scan"
HDR = {"User-Agent": "Mozilla/5.0 (Linux; Android 13)", "Referer": "https://www.egidegypt.com/",
       "Accept-Encoding": "gzip", "Accept": "application/json"}
COLS = ["name","close","change","change_abs","open","high","low","volume","average_volume_10d_calc",
        "relative_volume_10d_calc","RSI","SMA20","SMA50","SMA200","ATR","price_52_week_high",
        "price_52_week_low","High.1M","Low.1M","High.3M","Low.3M","sector","industry","type",
        "Perf.W","Perf.1M","Perf.3M","Perf.Y","update_mode"]

def get(url, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    h = dict(HDR)
    if payload is not None: h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=45) as r:
        raw = r.read()
    if raw[:2] == b"\x1f\x8b": raw = gzip.decompress(raw)
    return json.loads(raw.decode("utf-8"))

def main():
    os.makedirs(DATA, exist_ok=True)
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2)))

    feed = get(FEED_URL)
    json.dump({"fetched_at": now.isoformat(timespec="seconds"), "rows": feed},
              open(os.path.join(DATA, "feed.json"), "w"), ensure_ascii=False)
    print("feed rows:", len(feed))

    tv = get(TV_URL, {"filter": [{"left": "exchange", "operation": "equal", "right": "EGX"}],
                      "columns": COLS, "sort": {"sortBy": "name", "sortOrder": "asc"}, "range": [0, 600]})
    snap = {"fetched_at": now.isoformat(timespec="seconds"),
            "source": "TradingView screener (EGX), delayed ~15 min",
            "stocks": []}
    for r in tv["data"]:
        rec = dict(zip(COLS, r["d"])); rec["symbol"] = r["s"].split(":")[-1]
        if rec.get("type") == "stock" and rec.get("close"): snap["stocks"].append(rec)
    try:
        idx = get(TV_URL, {"symbols": {"tickers": ["EGX:EGX30"]}, "columns": ["close", "change"]})
        snap["egx30"] = {"close": idx["data"][0]["d"][0], "change": idx["data"][0]["d"][1]}
    except Exception as ex:
        print("egx30 failed:", ex, file=sys.stderr)
    json.dump(snap, open(os.path.join(DATA, "snapshot.json"), "w"), ensure_ascii=False)
    print("tv stocks:", len(snap["stocks"]), "egx30:", snap.get("egx30"))

if __name__ == "__main__":
    main()
