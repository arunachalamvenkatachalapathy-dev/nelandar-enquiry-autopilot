#!/usr/bin/env python3
"""Send each row of manifest.tsv over SMTP.

Needs two repository secrets: SMTP_USER (the sending Gmail address) and
SMTP_PASS (a Gmail app password for that account). Without them it prints a
clear skip line and exits 0, so the screen still runs and still publishes.
"""
import os
import smtplib
import sys
from email.message import EmailMessage

user = os.environ.get("SMTP_USER", "").strip()
pw = os.environ.get("SMTP_PASS", "").strip()
if not (user and pw):
    print("SKIP: SMTP_USER / SMTP_PASS not set, no email sent. The screen and the page still published.")
    sys.exit(0)

rows = [l.rstrip("\n").split("\t") for l in open("manifest.tsv") if l.strip()]
if not rows:
    print("SKIP: no subscribers")
    sys.exit(0)

sent = 0
with smtplib.SMTP("smtp.gmail.com", 587, timeout=60) as s:
    s.starttls()
    s.login(user, pw)
    for _, to, name, subject, txt_path, html_path in rows:
        msg = EmailMessage()
        msg["From"] = f"Pre-open screen <{user}>"
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(open(txt_path).read())
        msg.add_alternative(open(html_path).read(), subtype="html")
        s.send_message(msg)
        sent += 1
        print("sent", to)
print(f"done, {sent} sent")
