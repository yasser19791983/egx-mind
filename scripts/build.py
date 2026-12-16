#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the static EGX site from data/snapshot.json + data/stocks.json.
No server, no database: every page is a file that gets committed."""
import json, os, datetime, html, re
from string import Template

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAP = json.load(open(os.path.join(ROOT, "data/snapshot.json"), encoding="utf-8"))
META = json.load(open(os.path.join(ROOT, "data/stocks.json"), encoding="utf-8"))
SITE = META["site"]
OUT = os.path.abspath(os.environ.get("OUT_DIR", os.path.join(ROOT, "site")))
BY = {s["symbol"]: s for s in SNAP["stocks"]}

DISCLAIMER = ("تحليل تعليمي وليس نصيحة استثمارية. مفيش في الصفحة دي أي توصية بشراء أو بيع، "
              "والأرقام دي وصف للي حصل، مش توقع للي هيحصل. البيانات من TradingView ومتأخرة حوالي 15 دقيقة، "
              "ومش بديل عن بيانات وسيطك أو عن إفصاحات البورصة.")

def esc(t): return html.escape(str(t), quote=True)

AR = re.compile(r"[\u0600-\u06FF]")
def B(x):
    """Wrap pure-numeric strings in <bdi> so RTL layout doesn't reorder signs/percent."""
    t = str(x)
    return t if AR.search(t) else f"<bdi>{t}</bdi>"

def price(x):
    if x is None: return "—"
    return f"{x:,.2f}" if abs(x) >= 1 else f"{x:,.3f}"

def pct(x, sign=True, dec=2):
    if x is None: return "—"
    return (f"{x:+.{dec}f}%" if sign else f"{x:.{dec}f}%")

def vol(x):
    if not x: return "—"
    if x >= 1e6: return f"{x/1e6:.2f} مليون"
    if x >= 1e3: return f"{x/1e3:.0f} ألف"
    return f"{x:,.0f}"

def egp_m(x):
    if not x: return "—"
    if x >= 1e9: return f"{x/1e9:.2f} مليار ج.م"
    if x >= 1e6: return f"{x/1e6:.1f} مليون ج.م"
    return f"{x/1e3:.0f} ألف ج.م"

def cap(x):
    if not x: return "—"
    if x >= 1e9: return f"{x/1e9:.0f} مليار ج.م"
    return f"{x/1e6:.0f} مليون ج.م"

def dt_ar(iso):
    d = datetime.datetime.fromisoformat(iso)
    months = ["يناير","فبراير","مارس","أبريل","مايو","يونيو","يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"]
    h12 = d.hour % 12 or 12
    ap = "ص" if d.hour < 12 else "م"
    return f"{d.day} {months[d.month-1]} {d.year}، {h12}:{d.minute:02d} {ap}"

def cls(x):
    if x is None: return "flat"
    return "up" if x > 0 else ("down" if x < 0 else "flat")

def arrow(x):
    if x is None: return ""
    return "▲" if x > 0 else ("▼" if x < 0 else "■")

def dist(price_v, level):
    if not level or not price_v: return None
    return (price_v - level) / level * 100.0

def pos52(s):
    lo, hi = s.get("price_52_week_low"), s.get("price_52_week_high")
    if not lo or not hi or hi <= lo: return None
    return max(0.0, min(100.0, (s["close"] - lo) / (hi - lo) * 100.0))

def ma_state(s):
    c = s["close"]
    names = []
    if s.get("SMA20"): names.append((20, s["SMA20"]))
    if s.get("SMA50"): names.append((50, s["SMA50"]))
    if s.get("SMA200"): names.append((200, s["SMA200"]))
    above = [n for n, v in names if c > v]
    return above, [n for n, _ in names]

def summary(s):
    c = s["close"]
    above, allm = ma_state(s)
    if len(above) == len(allm) and allm:
        t1 = f"السهم فوق متوسطاته التلاتة ({' و'.join(str(n) for n in allm)} يوم)، يعني الحركة العامة لفوق."
    elif not above and allm:
        t1 = f"السهم تحت متوسطاته التلاتة ({' و'.join(str(n) for n in allm)} يوم)، يعني الحركة العامة لتحت."
    else:
        t1 = (f"المتوسطات متضاربة: فوق متوسط {' و'.join(str(n) for n in above)} يوم، "
              f"وتحت متوسط {' و'.join(str(n) for n in allm if n not in above)} يوم — مفيش اتجاه واحد واضح.")
    r = s.get("relative_volume_10d_calc")
    if r is None: t2 = "مفيش رقم للحجم النهاردة."
    elif r >= 1.5: t2 = f"الحجم النهاردة أعلى من المعتاد ({r:.1f}× متوسط آخر 10 أيام)."
    elif r <= 0.6: t2 = f"التداول النهاردة هادي ({r:.1f}× المعتاد في آخر 10 أيام)."
    else: t2 = f"الحجم النهاردة قريب من المعتاد ({r:.1f}× متوسط آخر 10 أيام)."
    p = pos52(s)
    if p is None: t3 = ""
    elif p >= 80: t3 = "والسهم قريب من أعلى مستوى له في السنة."
    elif p <= 20: t3 = "والسهم قريب من أدنى مستوى له في السنة."
    else: t3 = "والسهم في وسط مدى السنة."
    rsi = s.get("RSI")
    if rsi is None: t4 = ""
    elif rsi >= 70: t4 = f"مؤشر القوة النسبية {rsi:.0f} — فوق 70، يعني السهم صعد بسرعة في الفترة اللي فاتت."
    elif rsi <= 30: t4 = f"مؤشر القوة النسبية {rsi:.0f} — تحت 30، يعني السهم نزل بسرعة في الفترة اللي فاتت."
    else: t4 = f"مؤشر القوة النسبية {rsi:.0f} — في النطاق المحايد (30–70)."
    return " ".join(x for x in (t1, t2, t3, t4) if x)

# ---------------- templates ----------------
HEAD = Template("""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>$title</title>
<meta name="description" content="$desc">
<link rel="canonical" href="$canonical">
<meta property="og:type" content="website">
<meta property="og:site_name" content="عقل البورصة المصرية">
<meta property="og:title" content="$title">
<meta property="og:description" content="$desc">
<meta property="og:url" content="$canonical">
<meta property="og:locale" content="ar_EG">
<meta name="theme-color" content="#0d3b2b">
<link rel="stylesheet" href="$rootassets">
<script type="application/ld+json">$jsonld</script>
</head>
<body>
<header class="site"><div class="wrap">
  <a class="brand" href="$roothome">
    <span class="mark">ع</span>
    <span><b>عقل البورصة المصرية</b><small>EGX MIND</small></span>
  </a>
  <nav class="top"><a href="$roothome">الأسهم</a><a href="$bot">البوت</a></nav>
</div></header>
<main class="wrap">
""")

FOOT = Template("""</main>
<footer class="site"><div class="wrap">
  <p class="legal">$disclaimer</p>
  <p>البيانات: TradingView (EGX) — متأخرة حوالي 15 دقيقة · آخر تحديث: $updated</p>
  <p>عقل البورصة المصرية — <a href="$bot">@egxmindbot</a> · <a href="$channel">القناة</a></p>
</div></footer>
</body></html>
""")

CTA = Template("""<div class="cta">
  <h3>$head</h3>
  <p>$body</p>
  <a class="btn" href="$link" rel="noopener">افتح البوت على تيليجرام ←</a>
  <span class="btn-sub">مجاني تبدأ بيه · من غير تحميل تطبيق</span>
</div>""")

def write(path, text):
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(text)

def page_head(title, desc, canonical, depth):
    prefix = "../" * depth
    jsonld = json.dumps({
        "@context": "https://schema.org", "@type": "WebPage",
        "name": title, "inLanguage": "ar", "url": canonical,
        "isPartOf": {"@type": "WebSite", "name": "عقل البورصة المصرية", "url": SITE["base_url"]}
    }, ensure_ascii=False)
    return HEAD.substitute(title=esc(title), desc=esc(desc), canonical=esc(canonical),
                           rootassets=prefix + "assets/style.css", roothome=prefix + "index.html",
                           bot=esc(SITE["bot"]), jsonld=jsonld)

def page_foot(depth):
    return FOOT.substitute(disclaimer=esc(DISCLAIMER), updated=dt_ar(SNAP["generated_at"]),
                           bot=esc(SITE["bot"]), channel=esc(SITE["channel"]))

def stock_page(meta):
    sym = meta["symbol"]
    s = BY.get(sym)
    if not s:
        raise SystemExit("missing symbol in snapshot: " + sym)
    c = s["close"]; ch = s.get("change")
    p52 = pos52(s)
    above, allm = ma_state(s)
    name = meta["name_ar"]
    url = SITE["base_url"] + "stocks/" + sym + ".html"
    title = f"سهم {name} ({sym}) — السعر والمستويات | عقل البورصة المصرية"
    desc = (f"{name} {sym}: السعر {price(c)} ج.م، التغير {pct(ch)}، حجم التداول، المتوسطات، "
            f"ومستويات الشهر والسنة. بيانات متأخرة 15 دقيقة — تحليل تعليمي مش نصيحة استثمارية.")
    o = [page_head(title, desc, url, 1)]
    o.append(f"""<div class="hero">
  <p class="kicker">سهم مصري · {esc(meta['sector_ar'])}</p>
  <h1>{esc(name)} <span class="sym">{sym}</span></h1>
  <p class="meta">آخر تحديث للصفحة: {dt_ar(SNAP['generated_at'])}<span class="dot">·</span>بيانات متأخرة حوالي 15 دقيقة<span class="dot">·</span>المصدر: TradingView</p>
</div>""")
    # CTA at the very top
    o.append(CTA.substitute(
        head=f"سهم {name} عندك في البوت، مش بس هنا",
        body="البوت بيبعتلك كل يوم الساعة 9:45 قائمة الأسهم اللي عليها حركة، وقراءة السوق، وسجل إشارات منشور بالنتيجة — والتنبيهات على أسهمك.",
        link=esc(f"{SITE['bot']}?start={sym}")))
    # price card
    o.append(f"""<div class="card">
  <div class="price-top">
    <div class="price"><bdi>{price(c)}</bdi> <span>ج.م</span></div>
    <div class="chg {cls(ch)}"><bdi>{arrow(ch)} {pct(ch)}</bdi></div>
  </div>
  <div class="grid">
    <div>الافتتاح<b><bdi>{price(s.get('open'))}</bdi></b></div>
    <div>الإغلاق السابق<b><bdi>{price(c - (s.get('change_abs') or 0))}</bdi></b></div>
    <div>أعلى سعر اليوم<b><bdi>{price(s.get('high'))}</bdi></b></div>
    <div>أدنى سعر اليوم<b><bdi>{price(s.get('low'))}</bdi></b></div>
    <div>حجم التداول<b>{vol(s.get('volume'))} سهم</b></div>
    <div>قيمة التداول التقريبية<b>{egp_m((s.get('volume') or 0) * c)}</b></div>
    <div>القيمة السوقية<b>{cap(s.get('market_cap_basic'))}</b></div>
    <div>الحركة اليومية المتوسطة (ATR)<b><bdi>{price(s.get('ATR'))}</bdi> ج.م</b></div>
  </div>
  <div class="range">
    <div class="labels"><span>أدنى 52 أسبوع: <bdi>{price(s.get('price_52_week_low'))}</bdi></span><span>أعلى 52 أسبوع: <bdi>{price(s.get('price_52_week_high'))}</bdi></span></div>
    <div class="track"><span class="pin" style="right:{p52:.1f}%"></span></div>
    <div class="note">السهم عند <bdi>{p52:.0f}%</bdi> من مدى السنة — {esc(meta['about_ar'])}</div>
  </div>
</div>""")
    # readings
    rows = []
    for n in (20, 50, 200):
        v = s.get(f"SMA{n}")
        if not v: continue
        d = dist(c, v)
        word = "أعلى من" if d >= 0 else "أقل من"
        rows.append(f'<li><span class="k">متوسط {n} يوم</span><span class="v"><bdi>{price(v)}</bdi> <span class="{cls(d)}"><bdi>({pct(d, dec=1)})</bdi></span></span></li>')
    if s.get("RSI") is not None:
        r = s["RSI"]
        zone = "تشبع شراء" if r >= 70 else ("تشبع بيع" if r <= 30 else "محايد")
        rows.append(f'<li><span class="k">مؤشر القوة النسبية RSI(14)</span><span class="v"><bdi>{r:.1f}</bdi> <span class="badge">{zone}</span></span></li>')
    if s.get("relative_volume_10d_calc") is not None:
        rows.append(f'<li><span class="k">الحجم مقابل متوسط 10 أيام</span><span class="v"><bdi>{s["relative_volume_10d_calc"]:.2f}×</bdi></span></li>')
    if s.get("ATR") and c:
        rows.append(f'<li><span class="k">حركة السهم اليومية المتوسطة</span><span class="v"><bdi>{s["ATR"]/c*100:.1f}%</bdi> من السعر</span></li>')
    o.append(f"""<div class="card">
  <h2>قراءة الأرقام</h2>
  <ul class="rows">{''.join(rows)}</ul>
</div>""")
    # levels
    lv = []
    for label, hi_k, lo_k in (("الشهر الماضي", "High.1M", "Low.1M"), ("آخر 3 شهور", "High.3M", "Low.3M"), ("السنة", "price_52_week_high", "price_52_week_low")):
        hi, lo = s.get(hi_k), s.get(lo_k)
        if not hi or not lo: continue
        dh, dl = dist(c, hi), dist(c, lo)
        lv.append(f'<li><span class="k">{label}</span><span class="v">من <bdi>{price(lo)}</bdi> إلى <bdi>{price(hi)}</bdi></span></li>')
        lv.append(f'<li style="padding-top:2px"><span class="k" style="font-size:13px">المسافة من السعر الحالي</span><span class="v" style="font-size:13.5px"><bdi>{pct(dh, dec=1)}</bdi> من الأعلى · <bdi>{pct(dl, dec=1)}</bdi> من الأدنى</span></li>')
    o.append(f"""<div class="card">
  <h2>مستويات مرجعية</h2>
  <p style="font-size:13.5px;color:#5f6f69;margin-bottom:10px">أعلى وأدنى سعر وصله السهم في الفترات دي، والمسافة بينهم وبين سعره النهاردة. دي أرقام حصلت فعلًا — مش أهداف ولا توقعات.</p>
  <ul class="rows">{''.join(lv)}</ul>
</div>""")
    # performance
    perf = []
    for label, k in (("الأسبوع", "Perf.W"), ("الشهر", "Perf.1M"), ("3 شهور", "Perf.3M"), ("السنة", "Perf.Y")):
        v = s.get(k)
        if v is None: continue
        perf.append(f'<tr><th>{label}</th><td class="{cls(v)}"><bdi>{pct(v, dec=1)}</bdi></td></tr>')
    if perf:
        o.append(f"""<div class="card"><h2>التغير خلال</h2>
  <table class="perf">{''.join(perf)}</table></div>""")
    # plain
    o.append(f"""<div class="card">
  <h2>بالمصري</h2>
  <p>{esc(summary(s))}</p>
  <p style="font-size:13.5px;color:#5f6f69">ده وصف للأرقام اللي فوق — مش توصية بشراء أو بيع، ومش توقع للسعر.</p>
</div>""")
    # what stays in the bot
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
    o.append(CTA.substitute(
        head="افتح البوت واقرأ السوق كله",
        body="الصفحة دي بتتحدّث مرة كل يوم بعد القفل. البوت شغال طول اليوم على 298 سهم.",
        link=esc(f"{SITE['bot']}?start={sym}")))
    o.append(page_foot(1))
    write(f"stocks/{sym}.html", "\n".join(o))
    return {"sym": sym, "name": name, "url": url}

def home_page(cards):
    url = SITE["base_url"]
    title = "عقل البورصة المصرية — أسعار وتحليل أسهم البورصة المصرية بالعربي"
    desc = ("صفحة لكل سهم في البورصة المصرية: السعر، التغير، المتوسطات، والمستويات — بالعربي، "
            "وتتحدّث كل يوم بعد قفل السوق. تحليل تعليمي مش نصيحة استثمارية.")
    o = [page_head(title, desc, url, 0)]
    eg = SNAP.get("egx30") or {}
    o.append(f"""<div class="hero">
  <p class="kicker">البورصة المصرية بالعربي</p>
  <h1>عقل البورصة المصرية</h1>
  <p class="lead">صفحة لكل سهم مصري: السعر النهاردة، مكانه من متوسطاته، ومستوياته — تتحدّث كل يوم بعد قفل السوق.</p>
</div>""")
    if eg:
        o.append(f"""<div class="card">
  <div class="price-top">
    <div><div style="font-size:13px;color:#5f6f69">مؤشر EGX30</div>
    <div class="price" style="font-size:32px"><bdi>{eg['close']:,.0f}</bdi></div></div>
    <div class="chg {cls(eg.get('change'))}"><bdi>{arrow(eg.get('change'))} {pct(eg.get('change'))}</bdi></div>
  </div>
  <div class="meta" style="margin:12px 0 0"><bdi>{SNAP['stock_count']}</bdi> سهم مدرج<span class="dot">·</span>آخر تحديث: {dt_ar(SNAP['generated_at'])}<span class="dot">·</span>متأخر 15 دقيقة</div>
</div>""")
    o.append(CTA.substitute(
        head="جوه البوت فيه أكتر من الصفحة دي",
        body="جوه تيليجرام: قائمة 9:45 كل يوم، قراءة السوق، سجل إشارات منشور بالنتيجة، وتنبيهات على أسهمك.",
        link=esc(f"{SITE['bot']}?start=site")))
    o.append("""<div class="card">
  <h2>إيه ده بالظبط؟</h2>
  <ul class="rows">
    <li><span class="k">صفحة لكل سهم</span><span class="v">بالأرقام</span></li>
    <li><span class="k">تتحدّث أوتوماتيك</span><span class="v">كل يوم بعد القفل</span></li>
    <li><span class="k">مصدر البيانات</span><span class="v">TradingView · متأخرة 15 دقيقة</span></li>
  </ul>
  <p style="font-size:14px;color:#5f6f69;margin-top:12px">الفكرة بسيطة: اللي بيدوّر في جوجل على سهم مصري يلاقي صفحة عربية فيها أرقام حقيقية — بدل ما يلاقي منتدى. واللي عايز أكتر يفتح البوت.</p>
</div>""")
    o.append('<h2 style="font-size:17px;margin:22px 0 12px">الأسهم</h2><div class="slist">')
    for m in META["stocks"]:
        s = BY[m["symbol"]]; c = s["close"]; ch = s.get("change"); p = pos52(s)
        o.append(f"""<a class="scard" href="stocks/{m['symbol']}.html">
  <div class="top"><span class="nm">{esc(m['name_ar'])}</span><span class="cd">{m['symbol']}</span></div>
  <div class="px"><bdi>{price(c)}</bdi> <small class="{cls(ch)}"><bdi>{arrow(ch)} {pct(ch)}</bdi></small></div>
  <div class="bar"><i style="right:{p:.1f}%"></i></div>
  <div class="foot"><span>{esc(m['sector_ar'])}</span><span><bdi>{p:.0f}%</bdi> من مدى السنة</span></div>
</a>""")
    o.append("</div>")
    o.append("""<div class="note-box" style="margin-top:16px">
  <b>دي عيّنة مبدئية.</b> الموقع الكامل بيبقى فيه صفحة لكل سهم من 298 سهم مدرج، وتتولد أوتوماتيك من نفس أرقام البوت.
</div>""")
    o.append(page_foot(0))
    write("index.html", "\n".join(o))
    return url

def extras(cards):
    urls = [(SITE["base_url"], 1.0)] + [(c["url"], 0.8) for c in cards]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u, p in urls:
        sm.append(f"<url><loc>{u}</loc><changefreq>daily</changefreq><priority>{p}</priority></url>")
    sm.append("</urlset>")
    write("sitemap.xml", "\n".join(sm))
    write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {SITE['base_url']}sitemap.xml\n")
    write("404.html", page_head("الصفحة مش موجودة | عقل البورصة المصرية", "الصفحة دي مش موجودة.",
                                SITE["base_url"], 0) +
          '<div class="hero"><h1>الصفحة مش موجودة</h1><p class="lead">يمكن السهم ده لسه مله صفحة. '
          f'<a href="index.html">ارجع للأسهم</a>.</p></div>' + page_foot(0))

if __name__ == "__main__":
    cards = [stock_page(m) for m in META["stocks"]]
    home = home_page(cards)
    extras(cards)
    print("built:", home, [c["sym"] for c in cards])
