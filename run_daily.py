#!/usr/bin/env python3
"""Build one brief per subscriber from the day's screen.

Input: subscribers.json in this directory
  [{"name": "Asha", "email": "asha@example.com", "tickers": ["RELIANCE", "TCS"]}]

Run: python3 run_daily.py
Writes: screen.json, preopen.html (whole universe), and per subscriber
        mail_<n>.txt / mail_<n>.html, plus manifest.tsv for the send step.
Zone labels only. No buy, sell, hold, target or forecast anywhere.
"""
import html
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("screen", os.path.join(HERE, "screen.py"))
screen = importlib.util.module_from_spec(spec)
sys.argv = ["screen.py"]  # screen.py reads argv[1] as a watchlist file; keep it default
spec.loader.exec_module(screen)

BASE = "https://arunachalamvenkatachalapathy-dev.github.io/nelandar-enquiry-autopilot/"


def load_subs():
    p = os.path.join(HERE, "subscribers.json")
    if not os.path.exists(p):
        return []
    return json.load(open(p))


def main():
    subs = load_subs()
    tickers = []
    for s in subs:
        for t in s.get("tickers", []):
            t = t.strip().upper().replace(".NS", "")
            if t and t not in tickers:
                tickers.append(t)
    if not tickers:
        print("no subscribers or no tickers; nothing to do")
        return
    watch = [t + ".NS" for t in tickers]
    json.dump({"tickers": watch}, open(os.path.join(HERE, "_watch.json"), "w"))

    rows = []
    for sym in watch:
        try:
            data = screen.closes(sym)
        except Exception as exc:
            rows.append({"symbol": sym.replace(".NS", ""), "error": type(exc).__name__})
            continue
        vals = [c for _, c in data]
        if len(vals) < 210:
            rows.append({"symbol": sym.replace(".NS", ""), "error": f"only {len(vals)} closes"})
            continue
        price = vals[-1]
        e21, e50, e200 = screen.ema(vals, 21), screen.ema(vals, 50), screen.ema(vals, 200)
        r = {"symbol": sym.replace(".NS", ""), "date": data[-1][0], "close": round(price, 2),
             "ema21": round(e21, 2), "ema50": round(e50, 2), "ema200": round(e200, 2),
             "zone": screen.zone(price, e21, e50, e200), "closes_used": len(vals)}
        r["news"] = screen.news(r["symbol"])
        rows.append(r)

    import datetime
    stamp = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
    meta = {
        "generated_ist": stamp.strftime("%d %b %Y, %H:%M IST"),
        "price_source": "Yahoo Finance daily chart API (query1.finance.yahoo.com), 2 years of daily closes; EMAs computed in screen.py",
        "news_source": "Google News RSS, last 24 hours, per stock, each item linked to its publisher",
        "last_close_date": next((r["date"] for r in rows if "date" in r), ""),
    }
    json.dump({"meta": meta, "rows": rows}, open(os.path.join(HERE, "screen.json"), "w"), indent=1)

    manifest = []
    for i, s in enumerate(subs, 1):
        name = s.get("name", "").strip() or "there"
        email = s["email"].strip()
        want = [t.strip().upper().replace(".NS", "") for t in s.get("tickers", [])]
        mine = [r for r in rows if r["symbol"] in want]
        link = BASE + "brief.html?w=" + ",".join(want)
        lines = [f"Pre-open screen - {meta['generated_ist']}",
                 f"Hello {name},",
                 "",
                 f"Your {len(want)} names, before the bell. Data as of the close on {meta['last_close_date']}.",
                 "Zone labels only: no buy, sell or hold call, no target, no forecast, not investment advice.",
                 ""]
        for r in mine:
            if "error" in r:
                lines.append(f"{r['symbol']}: data unavailable today ({r['error']}).")
                continue
            lines.append(f"{r['symbol']}: close {r['close']:,.2f} | EMA21 {r['ema21']:,.2f} | EMA50 {r['ema50']:,.2f} | EMA200 {r['ema200']:,.2f} | {r['zone'].upper()}")
            for n in r.get("news", [])[:3]:
                lines.append(f"   - {n['title']} ({n['source']}) {n['link']}")
            if not r.get("news"):
                lines.append("   - No news or filings in the last 24 hours.")
            lines.append("")
        lines += [f"Your private link for today: {link}",
                  "",
                  f"Prices: {meta['price_source']}",
                  f"News: {meta['news_source']}"]
        txt = "\n".join(lines)
        open(os.path.join(HERE, f"mail_{i}.txt"), "w").write(txt)

        def esc(x):
            return html.escape(str(x))
        blocks = []
        for r in mine:
            if "error" in r:
                blocks.append(f'<tr><td><b>{esc(r["symbol"])}</b></td><td colspan="4">data unavailable today</td></tr>')
                continue
            zc = {"bull zone": "#1d5c46", "bear zone": "#a02c2c"}.get(r["zone"], "#4a5560")
            bg = {"bull zone": "#e7f4ec", "bear zone": "#fdeaea"}.get(r["zone"], "#eef0f2")
            items = "".join(f'<li style="margin:4px 0"><a href="{esc(n["link"])}" style="color:#0f1b16">{esc(n["title"])}</a> <span style="color:#5d6b64;font-size:12px">{esc(n["source"])}</span></li>' for n in r.get("news", [])[:3]) or '<li style="color:#5d6b64;list-style:none;margin-left:-18px">No news or filings in the last 24 hours.</li>'
            blocks.append(
                f'<tr><td style="padding:10px 8px;border-bottom:1px solid #e6ece7;vertical-align:top"><b>{esc(r["symbol"])}</b>'
                f'<div style="display:inline-block;margin-left:8px;background:{bg};color:{zc};font-size:11px;font-weight:700;'
                f'text-transform:uppercase;letter-spacing:.04em;border-radius:999px;padding:2px 8px">{esc(r["zone"])}</div></td>'
                f'<td style="padding:10px 8px;border-bottom:1px solid #e6ece7;text-align:right">{r["close"]:,.2f}</td>'
                f'<td style="padding:10px 8px;border-bottom:1px solid #e6ece7;text-align:right">{r["ema21"]:,.2f}</td>'
                f'<td style="padding:10px 8px;border-bottom:1px solid #e6ece7;text-align:right">{r["ema50"]:,.2f}</td>'
                f'<td style="padding:10px 8px;border-bottom:1px solid #e6ece7;text-align:right">{r["ema200"]:,.2f}</td></tr>'
                f'<tr><td colspan="5" style="padding:0 8px 12px;border-bottom:1px solid #e6ece7"><ul style="margin:6px 0 0;padding-left:18px;font-size:13px">{items}</ul></td></tr>')
        mail = f"""<div style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;max-width:680px;color:#0f1b16">
<h2 style="margin:0 0 4px;font-size:20px">Pre-open screen - {esc(meta['generated_ist'])}</h2>
<p style="margin:0 0 6px">Hello {esc(name)},</p>
<p style="margin:0 0 12px;color:#5d6b64;font-size:13px">Your {len(want)} names, data as of the close on {esc(meta['last_close_date'])}. Zone labels only: no buy, sell or hold call, no target, no forecast, not investment advice.</p>
<table style="border-collapse:collapse;width:100%;font-size:14px">
<tr><th align="left" style="padding:6px 8px;border-bottom:1px solid #dfe6e1;font-size:11px;color:#5d6b64">STOCK</th>
<th align="right" style="padding:6px 8px;border-bottom:1px solid #dfe6e1;font-size:11px;color:#5d6b64">CLOSE</th>
<th align="right" style="padding:6px 8px;border-bottom:1px solid #dfe6e1;font-size:11px;color:#5d6b64">EMA 21</th>
<th align="right" style="padding:6px 8px;border-bottom:1px solid #dfe6e1;font-size:11px;color:#5d6b64">EMA 50</th>
<th align="right" style="padding:6px 8px;border-bottom:1px solid #dfe6e1;font-size:11px;color:#5d6b64">EMA 200</th></tr>
{''.join(blocks)}
</table>
<p style="font-size:13px;margin-top:14px">Your private link for today: <a href="{esc(link)}">{esc(link)}</a></p>
<p style="color:#5d6b64;font-size:12px">Prices: {esc(meta['price_source'])}.<br>News and filings: {esc(meta['news_source'])}.</p>
</div>"""
        open(os.path.join(HERE, f"mail_{i}.html"), "w").write(mail)
        manifest.append("\t".join([str(i), email, name, f"Pre-open screen - {stamp.strftime('%d %b %Y')}",
                                   os.path.join(HERE, f"mail_{i}.txt"), os.path.join(HERE, f"mail_{i}.html")]))
    open(os.path.join(HERE, "manifest.tsv"), "w").write("\n".join(manifest) + "\n")
    print(f"{len(subs)} subscriber(s), {len(rows)} names screened, last close {meta['last_close_date']}")
    print(open(os.path.join(HERE, "manifest.tsv")).read())


if __name__ == "__main__":
    main()
