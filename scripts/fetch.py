#!/usr/bin/env python3
"""Pull an EGX snapshot from TradingView's public screener (same source the bot reads).
Writes data/snapshot.json. No auth, no paid feed."""
import json, os, sys, urllib.request, datetime

COLS = ["name","description","close","change","change_abs","open","high","low","volume",
        "average_volume_10d_calc","relative_volume_10d_calc","RSI","SMA20","SMA50","SMA200",
        "ATR","price_52_week_high","price_52_week_low","High.1M","Low.1M","High.3M","Low.3M",
        "High.6M","Low.6M","sector","industry","market_cap_basic","Perf.W","Perf.1M","Perf.3M",
        "Perf.Y","type","subtype","update_mode"]

def post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
        headers={"Content-Type":"application/json","User-Agent":"Mozilla/5.0"})
    return json.load(urllib.request.urlopen(req, timeout=40))

def scan():
    payload = {"filter":[{"left":"exchange","operation":"equal","right":"EGX"}],
               "columns":COLS,"sort":{"sortBy":"name","sortOrder":"asc"},"range":[0,600]}
    return post("https://scanner.tradingview.com/egypt/scan", payload)

def index_level(sym):
    try:
        d = post("https://scanner.tradingview.com/egypt/scan",
                 {"symbols":{"tickers":[sym]},"columns":["close","change"]})
        row = d["data"][0]["d"]
        return {"close": row[0], "change": row[1]}
    except Exception as e:
        print("index fetch failed:", e, file=sys.stderr)
        return None

def main():
    d = scan()
    stocks = []
    for r in d["data"]:
        rec = dict(zip(COLS, r["d"]))
        rec["symbol"] = r["s"].split(":")[-1]
        if rec.get("type") != "stock" or not rec.get("close"):
            continue
        stocks.append(rec)
    out = {
        "generated_at": datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2))).isoformat(timespec="seconds"),
        "source": "TradingView screener (EGX), delayed ~15 min",
        "delay_minutes": 15,
        "universe_count": d.get("totalCount"),
        "stock_count": len(stocks),
        "egx30": index_level("EGX:EGX30"),
        "stocks": stocks,
    }
    os.makedirs("data", exist_ok=True)
    json.dump(out, open("data/snapshot.json","w"), ensure_ascii=False, indent=1)
    print("stocks:", len(stocks), "universe:", out["universe_count"], "egx30:", out["egx30"])

if __name__ == "__main__":
    main()
