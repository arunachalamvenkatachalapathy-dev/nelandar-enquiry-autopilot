#!/usr/bin/env python3
"""Pre-open screen for an NSE watchlist.

Numbers: Yahoo Finance daily chart API (query1.finance.yahoo.com), 2 years of
daily closes. EMAs are computed here, seeded with the simple average of the
first N closes and then applied recursively with k = 2/(N+1).

News and filings: Google News RSS, one query per stock, last 24 hours, each
item carrying its own source link.

Output: preopen.html (the page) and output.txt (the plain-text morning brief).
Zone labels only. No buy, sell, hold, target or forecast anywhere.
"""
import datetime
import html
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
WATCH = ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "SBIN.NS", "LT.NS", "ITC.NS"]
if len(sys.argv) > 1 and sys.argv[1].endswith(".json"):
    WATCH = json.load(open(sys.argv[1]))["tickers"]
NAMES = {
    "RELIANCE": ["reliance", "ril"],
    "TCS": ["tcs", "tata consultancy"],
    "INFY": ["infosys", "infy"],
    "HDFCBANK": ["hdfc bank", "hdfcbank"],
    "SBIN": ["state bank", "sbi"],
    "LT": ["larsen", "l&t"],
    "ITC": ["itc ltd", "itc hotels", "itc shares", "itc stock", "itc q", "itc results", "itc dividend", "itc board", "itc cigarette"],
}
# a headline that carries someone else's rating or call does not belong in a zone-only brief
STOCK_WORDS = ["share", "stock", "nse", "bse", "result", "q2", "q3", "q4", "dividend", "board",
               "filing", "announce", "earnings", "revenue", "profit", "order", "deal", "acquisition",
               "stake", "ipo", "buyback", "merger", "capex", "plant", "contract"]
EXCLUDE = {
    "RELIANCE": ["chemotex", "reliance chemotex", "reliance jio financial", "reliance power"],
    "ITC": ["itc limited hotel", "input tax credit", "itc eligibility", "itc under section"],
    "LT": ["lt group", "lt foods", "lt technology"],
    "SBIN": ["sbin "],
}
BLOCK = ["rated buy", "rated sell", "rated hold", "buy or sell", "should you buy", "should you sell",
         "target price", "price target", "brokerage", "recommend", "multibagger", "top picks",
         "stocks to buy", "best stocks", "shares to buy", "stocks to watch", "in focus", "top stocks", "market movers"]


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "ignore")


def closes(sym):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=2y&interval=1d"
    d = json.loads(fetch(url))["chart"]["result"][0]
    ts = d["timestamp"]
    cl = d["indicators"]["quote"][0]["close"]
    rows = [(datetime.datetime.utcfromtimestamp(t).strftime("%Y-%m-%d"), c) for t, c in zip(ts, cl) if c]
    return rows


def ema(vals, n):
    k = 2.0 / (n + 1)
    e = sum(vals[:n]) / n
    for v in vals[n:]:
        e = v * k + e * (1 - k)
    return e


def zone(price, e21, e50, e200):
    if price > max(e21, e50, e200):
        return "bull zone"
    if price < min(e21, e50, e200):
        return "bear zone"
    return "mixed"


def news(name, hours=24):
    q = f'"{name}" (NSE OR stock OR announcement OR "exchange filing") when:{hours}h'
    url = "https://news.google.com/rss/search?q=" + urllib.parse.quote(q) + "&hl=en-IN&gl=IN&ceid=IN:en"
    out = []
    try:
        root = ET.fromstring(fetch(url))
        for item in root.iter("item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()
            src = item.findtext("source") or ""
            low = title.lower()
            keys = NAMES.get(name, [name.lower()])
            if not any(k in low for k in keys):
                continue
            if not any(w in low for w in STOCK_WORDS):
                continue
            if any(b in low for b in BLOCK):
                continue
            if any(x in low for x in EXCLUDE.get(name, [])):
                continue
            out.append({"title": title, "link": link, "published": pub, "source": src})
            if len(out) >= 4:
                break
    except Exception as exc:  # a dead feed must not sink the screen
        out.append({"title": f"(news feed unavailable: {type(exc).__name__})", "link": "", "published": "", "source": ""})
    return out


def main():
    rows = []
    for sym in WATCH:
        try:
            data = closes(sym)
        except Exception as exc:
            rows.append({"symbol": sym, "error": f"{type(exc).__name__}"})
            continue
        vals = [c for _, c in data]
        if len(vals) < 210:
            rows.append({"symbol": sym, "error": f"only {len(vals)} closes"})
            continue
        price = vals[-1]
        e21, e50, e200 = ema(vals, 21), ema(vals, 50), ema(vals, 200)
        rows.append({
            "symbol": sym.replace(".NS", ""),
            "date": data[-1][0],
            "close": round(price, 2),
            "ema21": round(e21, 2),
            "ema50": round(e50, 2),
            "ema200": round(e200, 2),
            "zone": zone(price, e21, e50, e200),
            "closes_used": len(vals),
        })
    for r in rows:
        if "error" not in r:
            r["news"] = news(r["symbol"])

    stamp = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
    meta = {
        "generated_ist": stamp.strftime("%d %b %Y, %H:%M IST"),
        "price_source": "Yahoo Finance daily chart API (query1.finance.yahoo.com), 2 years of daily closes; EMAs computed in screen.py",
        "news_source": "Google News RSS, last 24 hours, per stock, each item linked to its publisher",
        "last_close_date": next((r["date"] for r in rows if "date" in r), ""),
    }
    json.dump({"meta": meta, "rows": rows}, open("screen.json", "w"), indent=1)

    # plain text brief
    lines = [f"Pre-open screen - {meta['generated_ist']}",
             f"Last close in the data: {meta['last_close_date']}",
             "Zone labels only. No buy, sell or hold call, no target, no forecast.", ""]
    for r in rows:
        if "error" in r:
            lines.append(f"{r['symbol']}: data unavailable ({r['error']})")
            continue
        lines.append(f"{r['symbol']}: close {r['close']:,.2f} | EMA21 {r['ema21']:,.2f} | EMA50 {r['ema50']:,.2f} | EMA200 {r['ema200']:,.2f} | {r['zone'].upper()}")
        for n in r.get("news", [])[:3]:
            lines.append(f"   - {n['title']} ({n['source']}) {n['link']}")
        if not r.get("news"):
            lines.append("   - No news or filings in the last 24 hours.")
        lines.append("")
    lines += [f"Prices: {meta['price_source']}", f"News: {meta['news_source']}"]

    # html version of the same brief, for the email body
    def esc2(x):
        return html.escape(str(x))
    mrows = []
    for r in rows:
        if "error" in r:
            mrows.append(f'<tr><td><b>{esc2(r["symbol"])}</b></td><td colspan="4">data unavailable ({esc2(r["error"])})</td></tr>')
            continue
        zc = {"bull zone": "#1d5c46", "bear zone": "#a02c2c"}.get(r["zone"], "#4a5560")
        bg = {"bull zone": "#e7f4ec", "bear zone": "#fdeaea"}.get(r["zone"], "#eef0f2")
        items = "".join(f'<li style="margin:4px 0"><a href="{esc2(n["link"])}" style="color:#0f1b16">{esc2(n["title"])}</a> <span style="color:#5d6b64;font-size:12px">{esc2(n["source"])}</span></li>' for n in r.get("news", [])[:3]) or '<li style="color:#5d6b64;list-style:none;margin-left:-18px">No news or filings in the last 24 hours.</li>'
        mrows.append(
            f'<tr><td style="padding:10px 8px;border-bottom:1px solid #e6ece7;vertical-align:top"><b>{esc2(r["symbol"])}</b>'
            f'<div style="display:inline-block;margin-left:8px;background:{bg};color:{zc};font-size:11px;font-weight:700;'
            f'text-transform:uppercase;letter-spacing:.04em;border-radius:999px;padding:2px 8px">{esc2(r["zone"])}</div></td>'
            f'<td style="padding:10px 8px;border-bottom:1px solid #e6ece7;text-align:right">{r["close"]:,.2f}</td>'
            f'<td style="padding:10px 8px;border-bottom:1px solid #e6ece7;text-align:right">{r["ema21"]:,.2f}</td>'
            f'<td style="padding:10px 8px;border-bottom:1px solid #e6ece7;text-align:right">{r["ema50"]:,.2f}</td>'
            f'<td style="padding:10px 8px;border-bottom:1px solid #e6ece7;text-align:right">{r["ema200"]:,.2f}</td></tr>'
            f'<tr><td colspan="5" style="padding:0 8px 12px;border-bottom:1px solid #e6ece7"><ul style="margin:6px 0 0;padding-left:18px;font-size:13px">{items}</ul></td></tr>')
    mail = f"""<div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:680px;color:#0f1b16">
<h2 style="margin:0 0 4px;font-size:20px">Pre-open screen - {esc2(meta['generated_ist'])}</h2>
<p style="margin:0 0 12px;color:#5d6b64;font-size:13px">Last close in the data: {esc2(meta['last_close_date'])}. Zone labels only: no buy, sell or hold call, no target, no forecast, not investment advice.</p>
<table style="border-collapse:collapse;width:100%;font-size:14px">
<tr><th align="left" style="padding:6px 8px;border-bottom:1px solid #dfe6e1;font-size:11px;color:#5d6b64">STOCK</th>
<th align="right" style="padding:6px 8px;border-bottom:1px solid #dfe6e1;font-size:11px;color:#5d6b64">CLOSE</th>
<th align="right" style="padding:6px 8px;border-bottom:1px solid #dfe6e1;font-size:11px;color:#5d6b64">EMA 21</th>
<th align="right" style="padding:6px 8px;border-bottom:1px solid #dfe6e1;font-size:11px;color:#5d6b64">EMA 50</th>
<th align="right" style="padding:6px 8px;border-bottom:1px solid #dfe6e1;font-size:11px;color:#5d6b64">EMA 200</th></tr>
{''.join(mrows)}
</table>
<p style="color:#5d6b64;font-size:12px;margin-top:14px">Prices: {esc2(meta['price_source'])}.<br>News: {esc2(meta['news_source'])}.</p>
</div>"""
    open("brief_email.html", "w").write(mail)
    open("output.txt", "w").write("\n".join(lines))

    # the page
    def esc(x):
        return html.escape(str(x))

    cards = []
    for r in rows:
        if "error" in r:
            cards.append(f'<div class="row err"><div class="sym">{esc(r["symbol"])}</div><div class="note">data unavailable ({esc(r["error"])})</div></div>')
            continue
        z = r["zone"]
        items = "".join(
            f'<li><a href="{esc(n["link"])}" target="_blank" rel="noopener">{esc(n["title"])}</a>'
            f'<span class="src">{esc(n["source"])}</span></li>'
            for n in r.get("news", [])[:4]
        ) or '<li class="none">No news or filings in the last 24 hours.</li>'
        cards.append(f"""
      <div class="row">
        <div class="head"><span class="sym">{esc(r["symbol"])}</span><span class="zone {z.split()[0]}">{esc(z)}</span></div>
        <div class="nums">
          <div><b>{r["close"]:,.2f}</b><span>close</span></div>
          <div><b>{r["ema21"]:,.2f}</b><span>EMA 21</span></div>
          <div><b>{r["ema50"]:,.2f}</b><span>EMA 50</span></div>
          <div><b>{r["ema200"]:,.2f}</b><span>EMA 200</span></div>
        </div>
        <ul class="news">{items}</ul>
      </div>""")

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pre-open screen - NSE watchlist</title>
<style>
 :root{{--ink:#0f1b16;--muted:#5d6b64;--line:#dfe6e1;--ground:#f6f8f6;--accent:#1d5c46}}
 *{{box-sizing:border-box}}
 body{{margin:0;font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:var(--ink);background:#fff}}
 .wrap{{max-width:880px;margin:0 auto;padding:0 20px}}
 header{{border-bottom:1px solid var(--line);position:sticky;top:0;background:#fff}}
 .bar{{display:flex;align-items:center;justify-content:space-between;height:62px}}
 .brand{{font-weight:700;letter-spacing:-.02em}}
 .brand span{{color:var(--accent)}}
 .stamp{{font-size:13px;color:var(--muted)}}
 h1{{font-size:30px;letter-spacing:-.02em;margin:26px 0 6px}}
 .lede{{color:var(--muted);margin:0 0 8px}}
 .rule{{background:#fff8e6;border:1px solid #f0e0b0;border-radius:10px;padding:12px 14px;font-size:14px;margin:18px 0 26px}}
 .row{{border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:0 0 14px;background:#fff}}
 .head{{display:flex;justify-content:space-between;align-items:center}}
 .sym{{font-weight:700;font-size:17px;letter-spacing:-.01em}}
 .zone{{font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.05em;border-radius:999px;padding:4px 10px}}
 .zone.bull{{background:#e7f4ec;color:#1d5c46}}
 .zone.bear{{background:#fdeaea;color:#a02c2c}}
 .zone.mixed{{background:#eef0f2;color:#4a5560}}
 .nums{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:12px 0 6px}}
 .nums div{{background:var(--ground);border-radius:8px;padding:8px 10px}}
 .nums b{{display:block;font-size:15px}}
 .nums span{{font-size:11.5px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}}
 .news{{margin:10px 0 0;padding-left:18px;font-size:14px}}
 .news li{{margin:6px 0}}
 .news a{{color:var(--ink);text-decoration:none;border-bottom:1px solid var(--line)}}
 .src{{display:block;font-size:11.5px;color:var(--muted)}}
 .news .none{{color:var(--muted);list-style:none;margin-left:-18px}}
 .err .note{{color:var(--muted);font-size:14px}}
 footer{{border-top:1px solid var(--line);margin-top:26px;padding:18px 0 40px;color:var(--muted);font-size:13px}}
 @media(max-width:560px){{.nums{{grid-template-columns:repeat(2,1fr)}}h1{{font-size:24px}}}}
</style></head>
<body>
<header><div class="wrap bar"><div class="brand">Pre-open <span>screen</span></div><div class="stamp">{esc(meta["generated_ist"])}</div></div></header>
<main class="wrap">
  <h1>Your watchlist, before the bell</h1>
  <p class="lede">Last close, three EMAs and one zone label per stock, with the overnight news and filings that mention it. Data as of the close on {esc(meta["last_close_date"])}.</p>
  <div class="rule"><b>Zone labels only.</b> This page names where the price sits against its own averages. It contains no buy, sell or hold call, no target and no forecast, and nothing here is investment advice.</div>
  {''.join(cards)}
  <footer>
    Prices: {esc(meta["price_source"])}.<br>
    News and filings: {esc(meta["news_source"])}.<br>
    EMA 21/50/200 seeded with the simple average of the first N closes, then recursive with k = 2/(N+1), computed in screen.py from the same daily closes.
  </footer>
</main>
</body></html>"""
    open("preopen.html", "w").write(page)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
