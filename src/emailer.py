"""E-Mail-Versand über Gmail-SMTP (gratis, App-Passwort)."""
from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from html import escape
from pathlib import Path

from . import config
from .publish import pages_url


def _html(ep: dict) -> str:
    rows = []
    for i, p in enumerate(ep["papers"], 1):
        au = (p["authors"][0] + (" et al." if len(p["authors"]) > 1 else "")) if p["authors"] else ""
        links = [f'<a href="https://pubmed.ncbi.nlm.nih.gov/{p["pmid"]}/">PubMed</a>']
        if p.get("doi"):
            links.append(f'<a href="https://doi.org/{escape(p["doi"])}">DOI {escape(p["doi"])}</a>')
        rows.append(
            f"<li style='margin-bottom:12px'><b>{escape(p['title'])}</b><br>"
            f"{escape(au)} · <i>{escape(p['journal'])}</i> · {' · '.join(links)}<br>"
            f"<span style='color:#444'>Take-home: {escape(p.get('take_home', ''))}</span></li>")
    audio = (f"<p>🎧 <a href='{ep['audio_url']}'>Episode anhören (MP3)</a> · "
             f"Podcast-Feed: <a href='{pages_url()}/feed.xml'>{pages_url()}/feed.xml</a></p>"
             if ep.get("audio_url") else "")
    return (f"<div style='font-family:Arial,sans-serif;max-width:680px'>"
            f"<h2>Ortho Weekly – {escape(ep['week'])}</h2><p><b>{escape(ep.get('title', ''))}</b></p>"
            f"{audio}<ol>{''.join(rows)}</ol>"
            f"<p style='color:#888;font-size:12px'>Automatisch erstellt aus PubMed-Abstracts. "
            f"Zusammenfassungen können Fehler enthalten. Für klinische Entscheide bitte das Original lesen.</p></div>")


def send(ep: dict, mp3: Path | None) -> None:
    user = os.environ.get("GMAIL_USER")
    pw = os.environ.get("GMAIL_APP_PASSWORD")
    to = os.environ.get("MAIL_TO") or user
    if not (user and pw):
        print("[email] GMAIL_USER/GMAIL_APP_PASSWORD fehlen, E-Mail übersprungen.")
        return
    msg = EmailMessage()
    msg["Subject"] = f"Ortho Weekly – {ep['week']}: {ep.get('title', '')}"
    msg["From"] = user
    msg["To"] = to
    from .publish import shownotes_text
    msg.set_content(shownotes_text(ep))
    msg.add_alternative(_html(ep), subtype="html")
    settings = config.load("settings")["email"]
    if mp3 and settings.get("attach_mp3") and mp3.stat().st_size < 20 * 1024 * 1024:
        msg.add_attachment(mp3.read_bytes(), maintype="audio", subtype="mpeg", filename=mp3.name)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
        s.login(user, pw)
        s.send_message(msg)
    print(f"[email] gesendet an {to}")
