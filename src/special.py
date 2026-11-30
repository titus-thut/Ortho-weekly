"""Special Editions: fertige Audioskripte an festen Tagen vertonen und veröffentlichen.

python -m src.special                    # heute fällige Folge (Datum Zürich), sonst nichts zu tun
python -m src.special --edition sems-2   # bestimmte Folge sofort
python -m src.special --test             # nur MP3s erzeugen (alle Folgen), nichts veröffentlichen
"""
from __future__ import annotations

import argparse
import gzip
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from . import config, publish

ZURICH = ZoneInfo("Europe/Zurich")


def _date(value) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def read_script(edition: dict) -> str:
    return gzip.decompress((config.ROOT / edition["file"]).read_bytes()).decode("utf-8")


def sections(text: str, spec: dict) -> list[str | float]:
    """Absätze vorlesen, nach jedem 'Denk kurz nach.' eine stille Denkpause einfügen."""
    marker = spec.get("think_marker", "Denk kurz nach").lower()
    out: list[str | float] = []
    for para in text.split("\n\n"):
        para = " ".join(para.split())
        if not para:
            continue
        out.append(para)
        if marker in para.lower():
            out.append(float(spec.get("think_pause_seconds", 10)))
    return out


def already_published(edition: dict) -> bool:
    return (publish.specials_dir() / f"{edition['id']}.json").exists()


def produce(edition: dict, spec: dict):
    from . import tts
    secs = sections(read_script(edition), spec)
    pauses = sum(1 for s in secs if not isinstance(s, str))
    words = sum(len(s.split()) for s in secs if isinstance(s, str))
    print(f"[special] {edition['id']}: {len(secs) - pauses} Absätze, {words} Wörter, {pauses} Denkpausen")
    config.OUT.mkdir(exist_ok=True)
    mp3 = config.OUT / f"ortho-weekly-special-{edition['id']}.mp3"
    voice = spec.get("voice", {})
    duration = tts.synthesize(secs, mp3, voices=voice.get("names"), rate=voice.get("rate"),
                              fallback_voice=voice.get("fallback_voice"),
                              gap=float(spec.get("paragraph_pause_seconds", 0.8)))
    print(f"[special] {mp3.name}: {duration / 60:.1f} Min., {mp3.stat().st_size / 1e6:.1f} MB")
    return mp3, duration


def publish_edition(edition: dict, spec: dict, send_mail: bool = True) -> None:
    mp3, duration = produce(edition, spec)
    ep = {
        "id": edition["id"],
        "special": True,
        "title": edition["title"],
        "description": edition.get("description", ""),
        "published": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "duration": duration,
        "audio_bytes": mp3.stat().st_size,
    }
    ep["audio_url"] = publish.release_mp3(mp3, f"special-{edition['id']}", edition["title"],
                                          edition.get("description", ""))
    publish.save_special(ep)
    publish.build_feed()
    print(f"[publish] {ep['audio_url']}")
    if send_mail and config.load("settings")["email"].get("enabled", True):
        from . import emailer
        emailer.send_special(ep, mp3)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--edition", help="id aus config/specials.yaml, z.B. sems-1")
    ap.add_argument("--test", action="store_true", help="nur MP3 erzeugen, nichts veröffentlichen")
    ap.add_argument("--force", action="store_true", help="auch wenn schon veröffentlicht")
    ap.add_argument("--date", help="Stichtag YYYY-MM-DD (Standard: heute in Zürich)")
    ap.add_argument("--no-email", action="store_true")
    args = ap.parse_args()

    spec = config.load("specials")
    editions = spec["editions"]
    if args.edition:
        chosen = [e for e in editions if e["id"] == args.edition]
        if not chosen:
            raise SystemExit(f"Unbekannte Special Edition: {args.edition}")
    elif args.test:
        chosen = editions
    elif not spec.get("active", True):
        print("[special] Special Editions sind abgeschaltet (config/specials.yaml: active: false) – nichts zu tun.")
        return
    else:
        today = date.fromisoformat(args.date) if args.date else datetime.now(ZURICH).date()
        chosen = [e for e in editions if _date(e["date"]) == today]
        if not chosen:
            print(f"[special] {today}: heute ist keine Special Edition fällig.")
            return

    for edition in chosen:
        if args.test:
            produce(edition, spec)
        elif already_published(edition) and not args.force:
            print(f"[special] {edition['id']} ist schon veröffentlicht, übersprungen.")
        else:
            publish_edition(edition, spec, send_mail=not args.no_email)


if __name__ == "__main__":
    main()
