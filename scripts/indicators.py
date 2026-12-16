#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""حساب المؤشرات من شموعنا اليومية — مفيش أي مصدر خارجي وقت البناء.

الشموع في data/candles/<CODE>.json: {"s":CODE,"hist":"tv","since":"YYYY-MM-DD","bars":[[date,o,h,l,c,v],...]}
- hist: مصدر التعبئة الأولية (tv = تعبئة مرة واحدة).
- since: أول يوم بقى فيه الشمع من فيد البورصة نفسه. الشموع من التاريخ ده ورايح من البورصة.
"""
import json, os, datetime

def load(path):
    return json.load(open(path, encoding="utf-8"))

def save(path, data):
    json.dump(data, open(path, "w", encoding="utf-8"), separators=(",", ":"))

def d(s): return datetime.date.fromisoformat(s)

def add_months(dt, m):
    y = dt.year + (dt.month - 1 + m) // 12
    mo = (dt.month - 1 + m) % 12 + 1
    dim = [31, 29 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mo - 1]
    return datetime.date(y, mo, min(dt.day, dim))

# ---------- appending the exchange candle ----------
def apply_feed(data, row):
    """يضيف/يحدّث شمعة اليوم من فيد البورصة (المصدر الرسمي). بيرجع True لو الملف اتغير."""
    if not row: return False
    ts = (row.get("LAST_TRADE_DATE") or "")[:10]
    if not ts: return False
    o, h, l, c, v = row.get("OPEN_PRICE"), row.get("HIGH_PRICE"), row.get("LOW_PRICE"), row.get("CLOSE_PRICE"), row.get("TOTAL_VOLUME")
    if not c: return False
    hi = max([x for x in (h, o, c, l) if x] or [c])
    lo = min([x for x in (l, o, c, h) if x] or [c])
    bar = [ts, round(float(o or c), 3), round(float(hi), 3), round(float(lo), 3), round(float(c), 3), int(v or 0)]
    bars = data["bars"]
    if bars and bars[-1][0] == ts:
        changed = bars[-1] != bar
        bars[-1] = bar
    elif not bars or bars[-1][0] < ts:
        bars.append(bar); changed = True
    else:
        return False
    data["since"] = ts if data.get("since") in (None, "", "tv") else min(data["since"], ts)
    if data.get("hist") == "tv" and data.get("since") == ts and len(bars) > 1:
        pass
    return changed

# ---------- indicators ----------
def sma(vals, n):
    return sum(vals[-n:]) / n if len(vals) >= n else None

def rsi(closes, n=14):
    if len(closes) < n + 1: return None
    g = []; l = []
    for i in range(1, len(closes)):
        ch = closes[i] - closes[i - 1]
        g.append(ch if ch > 0 else 0.0); l.append(-ch if ch < 0 else 0.0)
    ag = sum(g[:n]) / n; al = sum(l[:n]) / n
    for i in range(n, len(g)):
        ag = (ag * (n - 1) + g[i]) / n
        al = (al * (n - 1) + l[i]) / n
    if al == 0: return 100.0
    return 100 - 100 / (1 + ag / al)

def atr(highs, lows, closes, n=14):
    if len(closes) < n + 1: return None
    tr = [max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1])) for i in range(1, len(closes))]
    a = sum(tr[:n]) / n
    for i in range(n, len(tr)):
        a = (a * (n - 1) + tr[i]) / n
    return a

def _ref_close(bars, cutoff):
    prev = [b for b in bars if d(b[0]) < cutoff]
    return prev[-1][4] if prev else None

def perf(bars, last_date, kind):
    """نفس تعريف الفترات المعتاد: آخر إغلاق قبل (آخر جلسة ناقص المدة)."""
    if kind == "W": cutoff = last_date - datetime.timedelta(days=7)
    elif kind == "M": cutoff = add_months(last_date, -1)
    elif kind == "Q": cutoff = last_date - datetime.timedelta(days=90)
    elif kind == "Y": cutoff = add_months(last_date, -12)
    else: return None
    r = _ref_close(bars, cutoff)
    if not r: return None
    return (bars[-1][4] / r - 1) * 100

def window_hl(bars, last_date, months=None, days=None):
    cut = (last_date - datetime.timedelta(days=days)) if days else add_months(last_date, -months)
    win = [b for b in bars if d(b[0]) > cut]
    if not win: return None, None
    return max(b[2] for b in win), min(b[3] for b in win)

def compute(bars):
    """كل المؤشرات من سلسلة الشموع. أي قيمة مش ممكن حسابها بترجع None."""
    if not bars: return {}
    closes = [b[4] for b in bars]; highs = [b[2] for b in bars]; lows = [b[3] for b in bars]
    last_date = d(bars[-1][0])
    h1m, l1m = window_hl(bars, last_date, months=1)
    h3m, l3m = window_hl(bars, last_date, days=90)
    return {
        "n": len(bars),
        "sma20": sma(closes, 20), "sma50": sma(closes, 50), "sma200": sma(closes, 200),
        "rsi": rsi(closes), "atr": atr(highs, lows, closes),
        "hi1m": h1m, "lo1m": l1m, "hi3m": h3m, "lo3m": l3m,
        "perf_w": perf(bars, last_date, "W"), "perf_m": perf(bars, last_date, "M"),
        "perf_3m": perf(bars, last_date, "Q"), "perf_y": perf(bars, last_date, "Y"),
    }
