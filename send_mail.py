#!/usr/bin/env python3
"""Send each row of manifest.tsv.

Three interchangeable paths, chosen by which environment variable is set:
  1. RESEND_API_KEY  -> Resend HTTP API (free tier, no 2FA change)
  2. BREVO_API_KEY   -> Brevo HTTP API (free tier, no 2FA change)
  3. SMTP_USER + SMTP_PASS -> plain SMTP (Gmail app password, needs 2FA)

MAIL_FROM sets the sender address; it defaults to the studio address.
With no credentials set, it prints one clear SKIP line and exits 0, so the
screen and the page still publish. --dry-run prints the exact request each
path would make, with the key redacted, and sends nothing.
"""
import json
import os
import smtplib
import sys
import urllib.error
import urllib.request
from email.message import EmailMessage

DRY = "--dry-run" in sys.argv
FROM = os.environ.get("MAIL_FROM", "Pre-open screen <nelandar.studio@gmail.com>")
RESEND = os.environ.get("RESEND_API_KEY", "").strip()
BREVO = os.environ.get("BREVO_API_KEY", "").strip()
SMTP_USER = os.environ.get("SMTP_USER", "").strip()
SMTP_PASS = os.environ.get("SMTP_PASS", "").strip()

if os.path.exists("manifest.tsv"):
    rows = [l.rstrip("\n").split("\t") for l in open("manifest.tsv") if l.strip()]
else:
    rows = []
if not rows:
    print("SKIP: no subscribers")
    sys.exit(0)


def payload(to, subject, txt, html):
    return {"from": FROM, "to": [to], "subject": subject, "text": txt, "html": html}


def post_json(url, body, headers):
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status, r.read().decode()[:200]


def send_resend(to, subject, txt, html):
    return post_json("https://api.resend.com/emails", payload(to, subject, txt, html),
                     {"Authorization": f"Bearer {RESEND}"})


def send_brevo(to, subject, txt, html):
    body = {"sender": {"email": FROM.split("<")[-1].rstrip(">") if "<" in FROM else FROM,
                       "name": "Pre-open screen"},
            "to": [{"email": to}], "subject": subject, "textContent": txt, "htmlContent": html}
    return post_json("https://api.brevo.com/v3/smtp/email", body, {"api-key": BREVO})


def send_smtp(to, subject, txt, html):
    msg = EmailMessage()
    msg["From"] = FROM
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(txt)
    msg.add_alternative(html, subtype="html")
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=60) as s:
        s.starttls()
        s.login(SMTP_USER, SMTP_PASS)
        s.send_message(msg)
    return 250, "smtp ok"


if DRY and not (RESEND or BREVO or (SMTP_USER and SMTP_PASS)):
    print("dry run with no credentials: showing the Brevo payload shape")
    print(json.dumps({"sender": {"email": "nelandar.studio@gmail.com", "name": "Pre-open screen"},
                      "to": [{"email": rows[0][1]}], "subject": rows[0][3],
                      "textContent": open(rows[0][4]).read()[:160] + "...",
                      "htmlContent": open(rows[0][5]).read()[:160] + "..."}, indent=1)[:700])
    sys.exit(0)

if RESEND:
    mode, send = "resend", send_resend
elif BREVO:
    mode, send = "brevo", send_brevo
elif SMTP_USER and SMTP_PASS:
    mode, send = "smtp", send_smtp
else:
    print("SKIP: no sender configured (RESEND_API_KEY, BREVO_API_KEY or SMTP_USER+SMTP_PASS). "
          "No email sent. The screen and the page still published.")
    sys.exit(0)

print(f"sender: {mode}")
if DRY:
    _, to, name, subject, txt_path, html_path = rows[0]
    print("dry run, would POST:")
    print(json.dumps(payload(to, subject, open(txt_path).read()[:200] + "...",
                             open(html_path).read()[:200] + "..."), indent=1)[:800])
    sys.exit(0)

sent, failed = 0, 0
for _, to, name, subject, txt_path, html_path in rows:
    try:
        status, body = send(to, subject, open(txt_path).read(), open(html_path).read())
        print("sent", to, status)
        sent += 1
    except urllib.error.HTTPError as exc:
        print("FAILED", to, exc.code, exc.read().decode()[:200])
        failed += 1
    except Exception as exc:
        print("FAILED", to, type(exc).__name__, str(exc)[:200])
        failed += 1
print(f"done, {sent} sent, {failed} failed")
sys.exit(1 if failed else 0)
