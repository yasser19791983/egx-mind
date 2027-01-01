#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""بناء صفحات الموقع من فيد البورصة + مؤشرات محسوبة عندنا من الشموع اليومية. مفيش سيرفر ومفيش قاعدة بيانات."""
import json, os, re, html, datetime
import indicators as ind

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
OUT = os.path.abspath(os.environ.get("OUT_DIR", os.path.join(HERE, "site")))
CFG = json.load(open(os.path.join(DATA, "config.json"), encoding="utf-8"))
FEED = json.load(open(os.path.join(DATA, "feed.json"), encoding="utf-8"))
CANDLES = os.path.join(DATA, "candles")
BASE = CFG["base_url"].rstrip("/") + "/"
BRAND = CFG["brand"]; BRAND_EN = CFG["brand_en"]
BOT = CFG["bot"]; CHANNEL = CFG["channel"]
GOOGLE_VERIFY = CFG.get("google_verification", "").strip()

AR = re.compile(r"[\u0600-\u06FF]")
def B(x):
    t = str(x)
    return t if AR.search(t) else f"<bdi>{t}</bdi>"
def esc(t): return html.escape(str(t), quote=True)
def norm(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    s = re.sub(r"\s*\)\s*", ")", s)
    s = re.sub(r"\(\s*", "(", s)
    s = re.sub(r"\s+-\s*", " - ", s)
    return s.strip(" -")

def price(x):
    if x in (None, "", 0) and x != 0: return "—"
    try: x = float(x)
    except Exception: return "—"
    if x == 0: return "—"
    return f"{x:,.2f}" if abs(x) >= 1 else f"{x:,.3f}"
def pct(x, dec=2, sign=True):
    if x is None or x == "": return "—"
    try: x = float(x)
    except Exception: return "—"
    return f"{x:+.{dec}f}%" if sign else f"{x:.{dec}f}%"
def num(x, dec=0):
    if x is None or x == "": return "—"
    try: return f"{float(x):,.{dec}f}"
    except Exception: return "—"
def vol(x):
    if not x: return "—"
    x = float(x)
    if x >= 1e6: return f"{x/1e6:.2f} مليون"
    if x >= 1e3: return f"{x/1e3:.0f} ألف"
    return f"{x:,.0f}"
def money(x):
    if not x: return "—"
    x = float(x)
    if x >= 1e9: return f"{x/1e9:.2f} مليار ج.م"
    if x >= 1e6: return f"{x/1e6:.1f} مليون ج.م"
    if x >= 1e3: return f"{x/1e3:.0f} ألف ج.م"
    return f"{x:,.0f} ج.م"
def cls(x):
    try: x = float(x)
    except Exception: return "flat"
    return "up" if x > 0 else ("down" if x < 0 else "flat")
def arrow(x):
    try: x = float(x)
    except Exception: return ""
    return "▲" if x > 0 else ("▼" if x < 0 else "■")

MONTHS = ["يناير","فبراير","مارس","أبريل","مايو","يونيو","يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"]
def dt_ar(iso, with_time=True):
    if not iso: return "—"
    try: d = datetime.datetime.fromisoformat(str(iso)[:19])
    except Exception: return "—"
    s = f"{d.day} {MONTHS[d.month-1]} {d.year}"
    if with_time:
        h12 = d.hour % 12 or 12
        s += f"، {h12}:{d.minute:02d} {'ص' if d.hour < 12 else 'م'}"
    return s

# ---------- data: candles we own + the exchange feed ----------
fmap = {}
for r in FEED["rows"]:
    sym = (r.get("Reuters") or "").replace(".CA", "").upper()
    if sym: fmap[sym] = r

def chg_abs(f):
    c, p = f.get("CLOSE_PRICE"), f.get("PREVIOUS_CLOSE")
    try: c, p = float(c), float(p)
    except (TypeError, ValueError): return None
    return round(c - p, 6) if p > 0 else None

def chg_pct(f):
    a, p = chg_abs(f), f.get("PREVIOUS_CLOSE")
    try: p = float(p)
    except (TypeError, ValueError): return None
    return a / p * 100.0 if (a is not None and p > 0) else None

def slugify(s):
    s = re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")
    return "-".join(s.split("-")[:3])

FUNDS = {"EGX30ETF", "KASABF", "EGREF", "EGX33ETF", "TMGHETF"}
# سطور حقوق الاكتتاب (CCAP_R2 و GTWL_R1 وزيها) مش أسهم: بتتداول بسعر مرجعي مختلف
# وحركتها مش حركة السهم. استبعادها في الحساب وفي الصفحات، زي ما البوت بيعمل.
RIGHTS_RE = re.compile(r"[_\-]R\d+$")
RIGHTS_NAME = ("حق اكتتاب", "حقوق اكتتاب", "حق إصدار")
def is_rights(sym, name=""):
    if RIGHTS_RE.search(str(sym or "").upper()): return True
    return any(w in (name or "") for w in RIGHTS_NAME)
STOCKS = []
OOC = []  # [site-fix-v4] رموز خارج المقصورة اللي اتشالت
CANDLE_STATE = {"updated": 0, "missing": []}
for sym, f in sorted(fmap.items()):
    ar_full = norm(f.get("ARB_NAME"))
    if not ar_full or sym in FUNDS or "صندوق" in ar_full: continue
    if is_rights(sym, ar_full): continue
    # [site-fix-v4] خارج المقصورة مش سهم سوق — نفس قاعدة egxbot/lists.py
    if str(f.get("MARKET_ID") or "").upper() == "OOTC":
        OOC.append(sym)
        continue
    path = os.path.join(CANDLES, sym + ".json")
    if not f.get("CLOSE_PRICE"):
        continue
    if os.path.exists(path):
        data = ind.load(path)
        # كل تشغيل: الشمعة الأخيرة (وكل اللي بعدها) من فيد البورصة نفسه
        if ind.apply_feed(data, f):
            ind.save(path, data); CANDLE_STATE["updated"] += 1
        m = ind.compute(data["bars"])
    else:
        # سهم من غير تاريخ شموع عندنا: الصفحة تطلع بالأسعار بس، والمؤشرات تتشال
        CANDLE_STATE["missing"].append(sym)
        m = {}
    CANDLE_STATE.setdefault("since", [])
    if data.get("since"): CANDLE_STATE["since"].append(data["since"])
    sector_ar = norm(f.get("arabic_desc")) or norm(f.get("ENG_DESC")) or "أسهم"
    sector_en = norm(f.get("ENG_DESC")) or sector_ar
    STOCKS.append({
        "sym": sym, "ar_full": ar_full, "ar_short": norm(f.get("arb_shortname")) or ar_full,
        "en": norm(f.get("ENG_NAME")), "sector_ar": sector_ar, "sector_en": sector_en,
        "sector_slug": slugify(sector_en) or "other",
        "close": f.get("CLOSE_PRICE"), "chg": chg_pct(f), "chg_abs": chg_abs(f),
        "open": f.get("OPEN_PRICE"),
        "high": max([x for x in (f.get("HIGH_PRICE"), f.get("OPEN_PRICE"), f.get("CLOSE_PRICE"), f.get("LOW_PRICE")) if x] or [0]) or None,
        "low": min([x for x in (f.get("LOW_PRICE"), f.get("OPEN_PRICE"), f.get("CLOSE_PRICE"), f.get("HIGH_PRICE")) if x] or [0]) or None,
        "prev": f.get("PREVIOUS_CLOSE"), "vol": f.get("TOTAL_VOLUME"), "value": f.get("TOTAL_VALUE"),
        "trades": f.get("TOTAL_TRADES"), "vwap": f.get("vwap"),
        "hi52": f.get("HIGH_52_WEEK"), "lo52": f.get("LOW_52_WEEk"),
        "avg5": f.get("AVG_5Day"), "avg30": f.get("AVG_30Day"), "avg90": f.get("AVG_90Day"),
        "mcap": f.get("MARKET_CAP"), "shares": f.get("LISTED_SHARES"), "free": f.get("FREE_FLOAT"),
        "eps": f.get("EPS"), "pe": f.get("PE_RATIO"), "div": f.get("DIVIDEND_YIELD_PERC"),
        "trade_date": f.get("LAST_TRADE_DATE"),
        # كل المؤشرات محسوبة عندنا من الشموع اليومية
        "nbars": m.get("n"),
        "rsi": m.get("rsi"), "sma20": m.get("sma20"), "sma50": m.get("sma50"), "sma200": m.get("sma200"),
        "atr": m.get("atr"), "hi1m": m.get("hi1m"), "lo1m": m.get("lo1m"),
        "hi3m": m.get("hi3m"), "lo3m": m.get("lo3m"),
        "perf_w": m.get("perf_w"), "perf_m": m.get("perf_m"), "perf_3m": m.get("perf_3m"), "perf_y": m.get("perf_y"),
    })
STOCKS.sort(key=lambda s: s["ar_short"].replace("ال", "", 1))
BY = {s["sym"]: s for s in STOCKS}
SECTORS = {}
for s in STOCKS: SECTORS.setdefault(s["sector_slug"], {"ar": s["sector_ar"], "en": s["sector_en"], "stocks": []})["stocks"].append(s)
for k in SECTORS: SECTORS[k]["stocks"].sort(key=lambda s: -(s["mcap"] or 0))
SECTOR_ORDER = sorted(SECTORS, key=lambda k: -len(SECTORS[k]["stocks"]))
SECTOR_OF = {s["sym"]: s["sector_slug"] for s in STOCKS}

SESSION = STOCKS[0]["trade_date"] if STOCKS else ""
# [site-fix-v4] جلسة المرجع = التاريخ الأشيع بين الأسهم، مش أول سهم في الترتيب:
# لو أول سهم في الترتيب موقوف يوم، ما يقلبش كل صفحات الموقع «متجمدة».
def _session_ref():
    c = {}
    for _s in STOCKS:
        _d = str(_s.get("trade_date") or "")[:10]
        if _d:
            c[_d] = c.get(_d, 0) + 1
    return max(c, key=c.get) if c else ""
SESSION_REF = _session_ref()
STALE_LINE = ('<p class="meta">الصفحة دي مش محدَّثة — السهم مش في تداول آخر جلسة، '
              'والأرقام اللي فوق من آخر جلسة اتداول فيها.</p>')
def is_stale(s):
    d = str(s.get("trade_date") or "")[:10]
    return bool(SESSION_REF) and bool(d) and d != SESSION_REF
def session_label():
    return dt_ar(SESSION) if SESSION else "—"

# ---------- helpers ----------
def pos52(s):
    lo, hi, c = s.get("lo52"), s.get("hi52"), s.get("close")
    try:
        lo, hi, c = float(lo), float(hi), float(c)
    except Exception: return None
    if hi <= lo: return None
    return max(0.0, min(100.0, (c - lo) / (hi - lo) * 100.0))

def dist(c, lv):
    try: return (float(c) - float(lv)) / float(lv) * 100.0
    except Exception: return None

def ma_state(s):
    c = s["close"]; out = []
    for n in (20, 50, 200):
        v = s.get(f"sma{n}")
        if v: out.append((n, v))
    above = [n for n, v in out if c > v]
    return above, [n for n, _ in out]

def summary(s):
    c = s["close"]; above, allm = ma_state(s)
    if allm and len(above) == len(allm):
        t1 = f"السهم فوق متوسطاته التلاتة ({' و'.join(str(n) for n in allm)} يوم)، يعني الحركة العامة لفوق."
    elif allm and not above:
        t1 = f"السهم تحت متوسطاته التلاتة ({' و'.join(str(n) for n in allm)} يوم)، يعني الحركة العامة لتحت."
    elif allm:
        t1 = (f"المتوسطات متضاربة: فوق متوسط {' و'.join(str(n) for n in above)} يوم، "
              f"وتحت متوسط {' و'.join(str(n) for n in allm if n not in above)} يوم، فمفيش اتجاه واحد واضح.")
    else: t1 = ""
    a30, v = s.get("avg30"), s.get("vol")
    if a30 and v:
        r = float(v) / float(a30)
        if r >= 1.5: t2 = f"الحجم النهاردة أعلى من المعتاد ({r:.1f} ضعف متوسط آخر 30 يوم)."
        elif r <= 0.6: t2 = f"التداول النهاردة هادي ({r:.1f} ضعف المعتاد في آخر 30 يوم)."
        else: t2 = f"الحجم النهاردة قريب من المعتاد ({r:.1f} ضعف متوسط آخر 30 يوم)."
    else: t2 = ""
    p = pos52(s)
    if p is None: t3 = ""
    elif p >= 80: t3 = "والسهم قريب من أعلى مستوى له في السنة."
    elif p <= 20: t3 = "والسهم قريب من أدنى مستوى له في السنة."
    else: t3 = "والسهم في وسط مدى السنة."
    rsi = s.get("rsi")
    if rsi is None: t4 = ""
    elif rsi >= 70: t4 = f"مؤشر القوة النسبية {rsi:.0f} فوق 70، يعني السهم صعد بسرعة في الفترة اللي فاتت."
    elif rsi <= 30: t4 = f"مؤشر القوة النسبية {rsi:.0f} تحت 30، يعني السهم نزل بسرعة في الفترة اللي فاتت."
    else: t4 = f"مؤشر القوة النسبية {rsi:.0f} في النطاق المحايد بين 30 و70."
    return " ".join(x for x in (t1, t2, t3, t4) if x)

def write(path, text):
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, "w", encoding="utf-8").write(text)

def head(title, desc, canonical, jsonld, noindex=False):  # [site-fix-v4]
    verify = f'<meta name="google-site-verification" content="{esc(GOOGLE_VERIFY)}">\n' if GOOGLE_VERIFY else ""
    robots = "noindex,follow" if noindex else "index,follow,max-image-preview:large"  # [site-fix-v4]
    return f"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canonical)}">
{verify}<meta name="robots" content="{robots}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{esc(BRAND)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:locale" content="ar_EG">
<meta name="theme-color" content="#0d3b2b">
<link rel="stylesheet" href="{BASE}assets/style.css">
<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>
</head>
<body>
<header class="site"><div class="wrap">
  <a class="brand" href="{BASE}">
    <span class="mark">ع</span>
    <span><b>{esc(BRAND)}</b><small>{esc(BRAND_EN)}</small></span>
  </a>
  <nav class="top"><a href="{BASE}stocks/">الأسهم</a><a href="{BASE}sectors/">القطاعات</a><a href="{esc(BOT)}">البوت</a></nav>
</div></header>
<main class="wrap">
"""

def foot():
    return f"""</main>
<footer class="site"><div class="wrap">
  <p class="legal">{esc(CFG['disclaimer'])}</p>
  <p>الموقع مش تابع للبورصة المصرية ولا لأي شركة وساطة أو تداول.</p>
  <p>{esc(BRAND)} · <a href="{esc(BOT)}">@egxmindbot</a> · <a href="{esc(CHANNEL)}">القناة</a></p>
</div></footer>
</body></html>
"""

def cta(headline, body, sym="site"):
    return f"""<div class="cta">
  <h3>{esc(headline)}</h3>
  <p>{esc(body)}</p>
  <a class="btn" href="{esc(BOT)}?start={esc(sym)}" rel="noopener">افتح البوت على تيليجرام ←</a>
  <span class="btn-sub">مجاني تبدأ بيه · من غير تحميل تطبيق</span>
</div>"""

def breadcrumb(items):
    parts = []
    for name, url in items:
        parts.append(f'<a href="{esc(url)}">{esc(name)}</a>' if url else f"<span>{esc(name)}</span>")
    return f'<nav class="crumbs">{" ‹ ".join(parts)}</nav>'

def crumb_ld(items):
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(items)]}

# ---------- stock page ----------
def stock_page(s):
    sym = s["sym"]; short = s["ar_short"]; full = s["ar_full"]
    url = f"{BASE}stocks/{sym}"
    title = f"سعر سهم {short} ({sym}) والمستويات | {BRAND}"
    desc = (f"سعر سهم {short} {sym} النهاردة {price(s['close'])} جنيه، بتغير {pct(s['chg'])}. "
            f"حجم التداول والمتوسطات ومستويات الشهر والسنة وبيانات الشركة. آخر جلسة {dt_ar(s['trade_date'], False)}. "
            f"تحليل تعليمي مش نصيحة استثمارية.")
    jl = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebPage", "@id": url + "#page", "url": url, "name": title,
         "description": desc, "inLanguage": "ar",
         "isPartOf": {"@id": BASE + "#website"},
         "about": {"@id": url + "#company"},
         "breadcrumb": {"@id": url + "#crumb"}},
        {"@type": "Corporation", "@id": url + "#company", "name": full,
         "alternateName": [x for x in (short, s["en"]) if x and x != full],
         "tickerSymbol": sym, "url": url},
        dict(crumb_ld([("الرئيسية", BASE), ("القطاعات", BASE + "sectors/"),
                       (SECTORS[s["sector_slug"]]["ar"], f"{BASE}sectors/{s['sector_slug']}"),
                       (short, url)]), **{"@context": "https://schema.org"}),
    ]}
    o = [head(title, desc, url, jl, noindex=is_stale(s))]  # [site-fix-v4]
    o.append(f"""<div class="hero">
  <p class="kicker">سهم مصري · {esc(s['sector_ar'])}</p>
  <h1>{esc(short)} <span class="sym">{sym}</span></h1>
  <p class="meta">آخر جلسة: {dt_ar(s['trade_date'])}</p>
{STALE_LINE if is_stale(s) else ""}</div>""")
    o.append(cta(f"سهم {short} عندك في البوت، مش بس هنا",
                 "البوت بيبعتلك كل يوم الساعة 9:45 قائمة الأسهم اللي عليها حركة، وقراءة السوق، وسجل إشارات منشور بالنتيجة، والتنبيهات على أسهمك.",
                 sym))
    p52 = pos52(s)
    o.append(f"""<div class="card">
  <div class="price-top">
    <div class="price">{B(price(s['close']))} <span>ج.م</span></div>
    <div class="chg {cls(s['chg'])}">{B(arrow(s['chg']) + " " + pct(s['chg']))}</div>
  </div>
  <div class="grid">
    <div>الافتتاح<b>{B(price(s['open']))}</b></div>
    <div>الإغلاق السابق<b>{B(price(s['prev']))}</b></div>
    <div>أعلى سعر اليوم<b>{B(price(s['high']))}</b></div>
    <div>أدنى سعر اليوم<b>{B(price(s['low']))}</b></div>
    <div>حجم التداول<b>{vol(s['vol'])} سهم</b></div>
    <div>قيمة التداول<b>{money(s['value'])}</b></div>
    <div>عدد الصفقات<b>{num(s['trades'])}</b></div>
    <div>متوسط السعر المرجح (VWAP)<b>{B(price(s['vwap']))} ج.م</b></div>
  </div>""")
    if p52 is not None:
        o.append(f"""  <div class="range">
    <div class="labels"><span>أدنى 52 أسبوع: {B(price(s['lo52']))}</span><span>أعلى 52 أسبوع: {B(price(s['hi52']))}</span></div>
    <div class="track"><span class="pin" style="right:{p52:.1f}%"></span></div>
    <div class="note">السهم عند {B(f'{p52:.0f}%')} من مدى السنة</div>
  </div>""")
    o.append("</div>")
    rows = []
    for n in (20, 50, 200):
        v = s.get(f"sma{n}")
        if not v: continue
        d = dist(s["close"], v)
        rows.append(f'<li><span class="k">متوسط {n} يوم</span><span class="v">{B(price(v))} <span class="{cls(d)}">{B("(" + pct(d, 1) + ")")}</span></span></li>')
    if s.get("rsi") is not None:
        r = float(s["rsi"]); zone = "تشبع شراء" if r >= 70 else ("تشبع بيع" if r <= 30 else "محايد")
        rows.append(f'<li><span class="k">مؤشر القوة النسبية RSI(14)</span><span class="v">{B(f"{r:.1f}")} <span class="badge">{zone}</span></span></li>')
    if s.get("avg30") and s.get("vol"):
        ratio = float(s["vol"]) / float(s["avg30"])
        rows.append(f'<li><span class="k">الحجم مقابل متوسط 30 يوم</span><span class="v">{B("%.2f×" % ratio)}</span></li>')
    if s.get("atr") and s.get("close"):
        atrp = float(s["atr"]) / float(s["close"]) * 100
        rows.append(f'<li><span class="k">حركة السهم اليومية المتوسطة</span><span class="v">{B("%.1f%%" % atrp)} من السعر</span></li>')
    if s.get("avg5") and s.get("avg30"):
        rows.append(f'<li><span class="k">متوسط الحجم 5 أيام / 30 يوم</span><span class="v">{vol(s["avg5"])} / {vol(s["avg30"])}</span></li>')
    if (s.get("nbars") or 0) < 15:
        rows = ['<li><span class="k">مفيش بيانات كافية لحساب المؤشرات</span><span class="v">السهم اتداول أقل من 15 جلسة</span></li>']
    o.append(f'<div class="card"><h2>قراءة الأرقام</h2><ul class="rows">{"".join(rows)}</ul></div>')

    lv = []
    for label, hi, lo in (("الشهر الماضي", s.get("hi1m"), s.get("lo1m")),
                          ("آخر 3 شهور", s.get("hi3m"), s.get("lo3m")),
                          ("السنة", s.get("hi52"), s.get("lo52"))):
        if not hi or not lo: continue
        lv.append(f'<li><span class="k">{label}</span><span class="v">من {B(price(lo))} إلى {B(price(hi))}</span></li>')
    if lv:
        o.append(f"""<div class="card"><h2>مستويات مرجعية</h2>
  <p style="font-size:13.5px;color:#5f6f69;margin-bottom:10px">أعلى وأدنى سعر وصله السهم في الفترات دي. دي أرقام حصلت فعلًا، مش أهداف ولا توقعات.</p>
  <ul class="rows">{''.join(lv)}</ul></div>""")

    perf = [(lbl, s.get(k)) for lbl, k in (("الأسبوع", "perf_w"), ("الشهر", "perf_m"), ("3 شهور", "perf_3m"), ("السنة", "perf_y")) if s.get(k) is not None]
    if perf:
        o.append('<div class="card"><h2>التغير خلال</h2><table class="perf">' +
                 "".join(f'<tr><th>{l}</th><td class="{cls(v)}">{B(pct(v, 1))}</td></tr>' for l, v in perf) + "</table></div>")

    comp = []
    comp.append(f'<li><span class="k">الاسم الكامل</span><span class="v">{esc(full)}</span></li>')
    if s["en"]: comp.append(f'<li><span class="k">الاسم بالإنجليزي</span><span class="v">{esc(s["en"])}</span></li>')
    comp.append(f'<li><span class="k">الكود في البورصة</span><span class="v">{sym}</span></li>')
    comp.append(f'<li><span class="k">القطاع</span><span class="v"><a href="{BASE}sectors/{s["sector_slug"]}">{esc(s["sector_ar"])}</a></span></li>')
    if s.get("mcap"): comp.append(f'<li><span class="k">القيمة السوقية</span><span class="v">{money(s["mcap"])}</span></li>')
    if s.get("shares"): comp.append(f'<li><span class="k">عدد الأسهم المدرجة</span><span class="v">{vol(s["shares"])} سهم</span></li>')
    if s.get("free"): comp.append('<li><span class="k">نسبة الأسهم الحرة</span><span class="v">%s</span></li>' % B("%.1f%%" % (float(s["free"])*100)))
    if s.get("eps"): comp.append(f'<li><span class="k">ربحية السهم (EPS)</span><span class="v">{B(price(s["eps"]))} ج.م</span></li>')
    if s.get("pe"): comp.append('<li><span class="k">مكرر الربحية (P/E)</span><span class="v">%s</span></li>' % B("%.1f" % float(s["pe"])))
    if s.get("div"): comp.append('<li><span class="k">عائد التوزيعات</span><span class="v">%s</span></li>' % B("%.2f%%" % float(s["div"])))
    o.append(f'<div class="card"><h2>بيانات الشركة</h2><ul class="rows">{"".join(comp)}</ul></div>')

    o.append(f"""<div class="card"><h2>بالمصري</h2>
  <p>{esc(summary(s))}</p>
  <p style="font-size:13.5px;color:#5f6f69">ده وصف للأرقام اللي فوق، مش توصية بشراء أو بيع، ومش توقع للسعر.</p></div>""")

    o.append("""<div class="card">
  <h2>اللي هتلاقيه في البوت ومش هتلاقيه هنا</h2>
  <ul class="rows">
    <li><span class="k">📋 قائمة 9:45</span><span class="v">كل يوم قبل الافتتاح</span></li>
    <li><span class="k">🔥 الناس بتشتري إيه</span><span class="v">أعلى 5 بشراء صافي</span></li>
    <li><span class="k">🧾 سجل الإشارات</span><span class="v">بنتيجتها، رابحة وخاسرة</span></li>
    <li><span class="k">🔔 تنبيهات أسهمك</span><span class="v">لما يحصل حاجة</span></li>
    <li><span class="k">🔬 تحليل أي سهم</span><span class="v">تكتب الكود ويجيب</span></li>
  </ul>
</div>""")
    o.append(cta("افتح البوت واقرأ السوق كله",
                 f"البوت شغال على {len(STOCKS)} سهم في البورصة المصرية، والصفحة دي واحدة منهم.", sym))

    rel = [x for x in SECTORS[s["sector_slug"]]["stocks"] if x["sym"] != sym][:4]
    if len(rel) < 4:
        rel += [x for x in STOCKS if x["sym"] != sym and x not in rel][:4 - len(rel)]
    links = "".join(f'<a class="scard" href="{BASE}stocks/{x["sym"]}">'
                    f'<div class="top"><span class="nm">{esc(x["ar_short"])}</span><span class="cd">{x["sym"]}</span></div>'
                    f'<div class="px">{B(price(x["close"]))} <small class="{cls(x["chg"])}">{B(arrow(x["chg"]) + " " + pct(x["chg"]))}</small></div></a>'
                    for x in rel)
    o.append(f'<h2 class="sec-h">أسهم تانية في قطاع {esc(s["sector_ar"])}</h2><div class="slist">{links}</div>')
    o.append(breadcrumb([("الرئيسية", BASE), ("القطاعات", BASE + "sectors/"),
                         (SECTORS[s["sector_slug"]]["ar"], f"{BASE}sectors/{s['sector_slug']}"), (short, None)]))
    o.append(foot())
    write(f"stocks/{sym}.html", "\n".join(o))

# ---------- sector page ----------
def sector_page(slug):
    sec = SECTORS[slug]; st = sec["stocks"]
    url = f"{BASE}sectors/{slug}"
    title = f"أسهم قطاع {sec['ar']} في البورصة المصرية | {BRAND}"
    up = sum(1 for x in st if (x["chg"] or 0) > 0); dn = sum(1 for x in st if (x["chg"] or 0) < 0)
    desc = (f"{len(st)} سهم في قطاع {sec['ar']} بالبورصة المصرية، بسعر كل سهم وتغيره النهاردة. "
            f"صفحة لكل سهم فيها المستويات والمتوسطات. آخر جلسة {dt_ar(SESSION, False)}.")
    jl = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "@id": url + "#page", "url": url, "name": title,
         "inLanguage": "ar", "isPartOf": {"@id": BASE + "#website"},
         "mainEntity": {"@type": "ItemList", "numberOfItems": len(st),
                        "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": x["ar_short"],
                                             "url": f"{BASE}stocks/{x['sym']}"} for i, x in enumerate(st)]}},
        dict(crumb_ld([("الرئيسية", BASE), ("القطاعات", BASE + "sectors/"), (sec["ar"], url)]), **{"@context": "https://schema.org"}),
    ]}
    o = [head(title, desc, url, jl)]
    o.append(f"""<div class="hero">
  <p class="kicker">قطاع</p>
  <h1>أسهم {esc(sec['ar'])}</h1>
  <p class="lead">{len(st)} سهم في البورصة المصرية · <span class="up">{up} صاعد</span> · <span class="down">{dn} هابط</span> · آخر جلسة {dt_ar(SESSION, False)}</p>
</div>""")
    o.append(cta("القطاع كله في البوت، مش سهم سهم",
                 "البوت بيرتّب الأسهم اللي عليها حركة كل يوم 9:45، وبيقرأ السوق، وبيبعت تنبيهات على اللي تختاره.",
                 "sector-" + slug))
    o.append('<div class="card"><table class="tbl"><thead><tr><th>السهم</th><th>السعر</th><th>التغير</th><th>قيمة التداول</th></tr></thead><tbody>')
    for x in st:
        o.append(f'<tr><td><a href="{BASE}stocks/{x["sym"]}">{esc(x["ar_short"])}<span class="cd2">{x["sym"]}</span></a></td>'
                 f'<td>{B(price(x["close"]))}</td>'
                 f'<td class="{cls(x["chg"])}">{B(pct(x["chg"]))}</td>'
                 f'<td>{money(x["value"])}</td></tr>')
    o.append("</tbody></table></div>")
    o.append(breadcrumb([("الرئيسية", BASE), ("القطاعات", BASE + "sectors/"), (sec["ar"], None)]))
    o.append(foot())
    write(f"sectors/{slug}.html", "\n".join(o))

# ---------- sectors index ----------
def sectors_index():
    url = f"{BASE}sectors/"
    title = f"قطاعات البورصة المصرية | {BRAND}"
    desc = f"قطاعات البورصة المصرية الـ{len(SECTORS)} وعدد الأسهم في كل قطاع، مع صفحة لكل سهم فيها السعر والمستويات."
    jl = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "@id": url + "#page", "url": url, "name": title, "inLanguage": "ar",
         "isPartOf": {"@id": BASE + "#website"}},
        dict(crumb_ld([("الرئيسية", BASE), ("القطاعات", url)]), **{"@context": "https://schema.org"})]}
    o = [head(title, desc, url, jl)]
    o.append(f"""<div class="hero"><p class="kicker">البورصة المصرية</p><h1>القطاعات</h1>
  <p class="lead">{len(SECTORS)} قطاع، و{len(STOCKS)} سهم ليهم صفحة.</p></div>""")
    o.append('<div class="card"><table class="tbl"><thead><tr><th>القطاع</th><th>عدد الأسهم</th><th>متوسط التغير</th></tr></thead><tbody>')
    for k in SECTOR_ORDER:
        sec = SECTORS[k]; st = sec["stocks"]
        ch = [float(x["chg"]) for x in st if x["chg"] is not None]
        avg = sum(ch) / len(ch) if ch else None
        o.append(f'<tr><td><a href="{BASE}sectors/{k}">{esc(sec["ar"])}</a></td><td>{len(st)}</td>'
                 f'<td class="{cls(avg)}">{B(pct(avg, 1)) if avg is not None else "—"}</td></tr>')
    o.append("</tbody></table></div>")
    o.append(breadcrumb([("الرئيسية", BASE), ("القطاعات", None)]))
    o.append(foot())
    write("sectors/index.html", "\n".join(o))

# ---------- stocks index ----------
def stocks_index():
    url = f"{BASE}stocks/"
    title = f"كل أسهم البورصة المصرية ({len(STOCKS)} سهم) بالأسعار | {BRAND}"
    desc = f"قائمة كل أسهم البورصة المصرية ({len(STOCKS)} سهم) بالاسم والكود والسعر والتغير، ولكل سهم صفحة فيها المستويات وبيانات الشركة."
    jl = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "@id": url + "#page", "url": url, "name": title, "inLanguage": "ar",
         "isPartOf": {"@id": BASE + "#website"},
         "mainEntity": {"@type": "ItemList", "numberOfItems": len(STOCKS),
                        "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": x["ar_short"],
                                             "url": f"{BASE}stocks/{x['sym']}"} for i, x in enumerate(STOCKS)]}},
        dict(crumb_ld([("الرئيسية", BASE), ("كل الأسهم", url)]), **{"@context": "https://schema.org"})]}
    o = [head(title, desc, url, jl)]
    o.append(f"""<div class="hero"><p class="kicker">البورصة المصرية</p><h1>كل الأسهم</h1>
  <p class="lead">{len(STOCKS)} سهم، مرتّبين بالاسم. آخر جلسة {dt_ar(SESSION, False)}.</p></div>""")
    o.append(cta("مش عارف تبدأ منين؟", "البوت بيختارلك الأسهم اللي عليها حركة كل يوم الصبح بدل ما تقلب في القائمة.",
                 "all-stocks"))
    o.append('<div class="card"><table class="tbl"><thead><tr><th>السهم</th><th>السعر</th><th>التغير</th></tr></thead><tbody>')
    for x in STOCKS:
        o.append(f'<tr><td><a href="{BASE}stocks/{x["sym"]}">{esc(x["ar_short"])}<span class="cd2">{x["sym"]}</span></a></td>'
                 f'<td>{B(price(x["close"]))}</td><td class="{cls(x["chg"])}">{B(pct(x["chg"]))}</td></tr>')
    o.append("</tbody></table></div>")
    o.append(breadcrumb([("الرئيسية", BASE), ("كل الأسهم", None)]))
    o.append(foot())
    write("stocks/index.html", "\n".join(o))

# ---------- home ----------
def home_page():
    url = BASE
    title = f"{BRAND}: أسعار وتحليل أسهم البورصة المصرية بالعربي"
    desc = (f"صفحة لكل سهم في البورصة المصرية: السعر النهاردة، التغير، المتوسطات، والمستويات، وبيانات الشركة. "
            f"{len(STOCKS)} سهم، بالعربي. تحليل تعليمي مش نصيحة استثمارية.")
    jl = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebSite", "@id": BASE + "#website", "url": BASE, "name": BRAND, "inLanguage": "ar",
         "publisher": {"@id": BASE + "#org"}},
        {"@type": "Organization", "@id": BASE + "#org", "name": BRAND, "url": BASE,
         "sameAs": [BOT, CHANNEL]}]}
    # الأرقام اللي على الرئيسية بتتحسب على الأسهم المتداولة النهاردة بس (قيمة تداول > 0)،
    # من غير صناديق ومن غير سطور حقوق، عشان تطابق تقرير إقفال البوت.
    TRADED = [s for s in STOCKS if float(s["value"] or 0) > 0]
    total_val = sum(float(s["value"] or 0) for s in TRADED)
    up = sum(1 for s in TRADED if (s["chg"] or 0) > 0)
    dn = sum(1 for s in TRADED if (s["chg"] or 0) < 0)
    flat = len(TRADED) - up - dn
    o = [head(title, desc, url, jl)]
    o.append(f"""<div class="hero">
  <p class="kicker">البورصة المصرية بالعربي</p>
  <h1>{esc(BRAND)}</h1>
  <p class="lead">صفحة لكل سهم مصري: السعر النهاردة، مكانه من متوسطاته، ومستوياته.</p>
</div>""")
    o.append(f"""<div class="card">
  <div class="price-top">
    <div><div style="font-size:13px;color:#5f6f69">ملخص السوق النهاردة</div>
    <div class="price" style="font-size:30px">{B(len(TRADED))} <span>سهم</span></div></div>
    <div class="chg flat"><span class="up">{B(up)} صاعد</span> · <span class="down">{B(dn)} هابط</span></div>
  </div>
  <div class="meta" style="margin:12px 0 0">قيمة التداول {money(total_val)}<span class="dot">·</span>{B(flat)} بدون تغير<span class="dot">·</span>آخر جلسة {dt_ar(SESSION, False)}</div>
</div>""")
    o.append(cta("جوه البوت فيه أكتر من الصفحة دي",
                 "قائمة 9:45 كل يوم، قراءة السوق، سجل إشارات منشور بالنتيجة، وتنبيهات على أسهمك."))
    o.append(f"""<div class="card">
  <h2>إيه ده بالظبط؟</h2>
  <ul class="rows">
    <li><span class="k">صفحة لكل سهم</span><span class="v">بالأرقام</span></li>
    <li><span class="k">المستويات</span><span class="v">أعلى وأدنى في الشهر والربع والسنة</span></li>
    <li><span class="k">القطاعات</span><span class="v">{len(SECTORS)} قطاع في البورصة</span></li>
  </ul>
  <p style="font-size:14px;color:#5f6f69;margin-top:12px">الفكرة بسيطة: اللي بيدوّر في جوجل على سهم مصري يلاقي صفحة عربية فيها أرقام حقيقية، بدل ما يلاقي منتدى. واللي عايز أكتر يفتح البوت.</p>
</div>""")
    movers = sorted(STOCKS, key=lambda s: -(float(s["value"] or 0)))[:8]
    o.append('<h2 class="sec-h">الأكثر تداولًا النهاردة</h2><div class="slist">')
    for x in movers:
        p = pos52(x)
        o.append(f"""<a class="scard" href="{BASE}stocks/{x['sym']}">
  <div class="top"><span class="nm">{esc(x['ar_short'])}</span><span class="cd">{x['sym']}</span></div>
  <div class="px">{B(price(x['close']))} <small class="{cls(x['chg'])}">{B(arrow(x['chg']) + " " + pct(x['chg']))}</small></div>
  <div class="bar"><i style="right:{(p or 0):.1f}%"></i></div>
  <div class="foot"><span>{esc(x['sector_ar'])}</span><span>{B(f"{p:.0f}%")} من مدى السنة</span></div>
</a>""")
    o.append("</div>")
    o.append('<h2 class="sec-h">القطاعات</h2><div class="chips">')
    for k in SECTOR_ORDER:
        sec = SECTORS[k]
        o.append(f'<a class="chip" href="{BASE}sectors/{k}">{esc(sec["ar"])} <b>{len(sec["stocks"])}</b></a>')
    o.append("</div>")
    o.append(f'<p style="margin:18px 0"><a class="more" href="{BASE}stocks/">شوف كل الـ{len(STOCKS)} سهم ←</a></p>')
    o.append(foot())
    write("index.html", "\n".join(o))

def extras():
    urls = [(BASE, 1.0), (BASE + "stocks/", 0.9), (BASE + "sectors/", 0.8)]
    urls += [(f"{BASE}sectors/{k}", 0.7) for k in SECTOR_ORDER]
    urls += [(f"{BASE}stocks/{s['sym']}", 0.8) for s in STOCKS if not is_stale(s)]  # [site-fix-v4]
    lastmod = (SESSION or "")[:10]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u, p in urls:
        sm.append(f"<url><loc>{u}</loc><lastmod>{lastmod}</lastmod><changefreq>daily</changefreq><priority>{p}</priority></url>")
    sm.append("</urlset>")
    write("sitemap.xml", "\n".join(sm))
    write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {BASE}sitemap.xml\n")
    write("404.html", head("الصفحة مش موجودة | " + BRAND, "الصفحة دي مش موجودة.",
                           BASE, {"@context": "https://schema.org", "@type": "WebPage", "name": "404"}) +
          f'<div class="hero"><h1>الصفحة مش موجودة</h1><p class="lead">يمكن السهم ده لسه مله صفحة. '
          f'<a href="{BASE}stocks/">ارجع لكل الأسهم</a>.</p></div>' + foot())

if __name__ == "__main__":
    for s in STOCKS: stock_page(s)
    for k in SECTORS: sector_page(k)
    sectors_index(); stocks_index(); home_page(); extras()
    # تنضيف: صفحات سطور الحقوق القديمة (لو كانت اتولّدت قبل الفلتر) مش تتساب منشورة
    sdir = os.path.join(OUT, "stocks")
    if os.path.isdir(sdir):
        for f in os.listdir(sdir):
            if f.endswith(".html") and is_rights(f[:-5]):
                os.remove(os.path.join(sdir, f))
    # [site-fix-v4] صفحات أسهم مش في فيد آخر جلسة: تفضل منشورة (مش بنمسحها)، بس تخرج
    # من جوجل ومن sitemap، ويتحط تحتها سطر يوضّح إنها مش محدَّثة. لو السهم رجع للفيد،
    # البناء بيكتب صفحته من جديد في نفس التشغيل.
    noidx = 0
    if os.path.isdir(sdir):
        for fn in sorted(os.listdir(sdir)):
            if not fn.endswith(".html") or fn[:-5] in BY:
                continue
            p = os.path.join(sdir, fn)
            with open(p, encoding="utf-8") as fh:
                t = fh.read()
            if 'content="noindex,follow"' in t:
                continue
            # صفحات مش صفحات سهم (زي stocks/index.html) مش بنلمسها
            if '<p class="meta">آخر جلسة:' not in t:
                continue
            t2 = t.replace('content="index,follow,max-image-preview:large"',
                           'content="noindex,follow"', 1)
            if t2 == t:
                continue
            m = re.search(r'<p class="meta">آخر جلسة:[^<]*</p>', t2)
            if m and STALE_LINE not in t2:
                t2 = t2[:m.end()] + "\n" + STALE_LINE + t2[m.end():]
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(t2)
            noidx += 1
    print(f"stocks={len(STOCKS)} sectors={len(SECTORS)} ooc={len(OOC)} noindex={noidx} out={OUT}")
