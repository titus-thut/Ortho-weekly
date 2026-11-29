"""Ortho Weekly – wöchentliche Pipeline.

python -m src.main             # voller Lauf (GitHub Actions)
python -m src.main --dry-run   # nur Auswahl + Skript nach out/, kein Audio/Release/E-Mail
python -m src.main --no-email  # alles ausser E-Mail
"""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta, timezone

from . import config, fetch, publish, rank, script


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-email", action="store_true")
    ap.add_argument("--date", help="Stichtag YYYY-MM-DD (Standard: heute)")
    ap.add_argument("--skip-if-done", action="store_true",
                    help="nichts tun, wenn die Folge dieser Woche in den letzten 20 h erschienen ist (Ersatzlauf)")
    args = ap.parse_args()

    today = date.fromisoformat(args.date) if args.date else date.today()
    iso = today.isocalendar()
    week_id = f"{iso.year}-W{iso.week:02d}"
    config.OUT.mkdir(exist_ok=True)

    existing = config.EPISODES / f"{week_id}.json"
    if args.skip_if_done and existing.exists():
        published = datetime.fromisoformat(json.loads(existing.read_text(encoding="utf-8"))["published"])
        if datetime.now(timezone.utc) - published < timedelta(hours=20):
            print(f"[main] Folge {week_id} ist bereits erschienen ({published:%d.%m. %H:%M} UTC) – nichts zu tun.")
            return

    by_cat = fetch.collect(today)
    # Papers, die schon in einer früheren Folge vorkamen, nicht nochmals bringen
    covered = {p["pmid"] for f in config.EPISODES.glob("*.json")
               for p in json.loads(f.read_text(encoding="utf-8")).get("papers", [])}
    if covered:
        before = sum(len(v) for v in by_cat.values())
        by_cat = {k: [a for a in v if a["pmid"] not in covered] for k, v in by_cat.items()}
        print(f"[fetch] {before - sum(len(v) for v in by_cat.values())} schon besprochene Papers ausgeschlossen")
    candidates = rank.preselect(by_cat)
    print(f"[rank] {len(candidates)} Vorkandidaten an die KI")
    papers = rank.select(candidates)
    if not papers:
        print("Keine Papers gefunden – Abbruch.")
        return
    for p in papers:
        print(f"  ✓ [{p['category']}] {p['journal']}: {p['title'][:100]}")

    data = script.write(papers, week_id, today)
    sections = script.full_text(data)
    (config.OUT / f"{week_id}-script.txt").write_text("\n\n".join(sections), encoding="utf-8")
    words = sum(len(s.split()) for s in sections)
    print(f"[script] {words} Wörter (~{words / 140:.0f} Min.)")

    ep = {
        "week": week_id,
        "title": data.get("episode_title", ""),
        "published": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "words": words,
        "papers": [{k: p.get(k) for k in ("pmid", "title", "journal", "authors", "doi",
                                          "category", "pub_types", "why", "take_home")}
                   for p in papers],
    }
    if args.dry_run:
        (config.OUT / f"{week_id}.json").write_text(json.dumps(ep, indent=2, ensure_ascii=False))
        print(f"[dry-run] Ergebnisse in {config.OUT}")
        return

    from . import tts
    mp3 = config.OUT / f"ortho-weekly-{week_id}.mp3"
    ep["duration"] = tts.synthesize(sections, mp3)
    ep["audio_bytes"] = mp3.stat().st_size
    ep["audio_url"] = publish.release_mp3(mp3, f"episode-{week_id}",
                                          f"Ortho Weekly {week_id}: {ep['title']}",
                                          publish.shownotes_text(ep))
    publish.save_episode(ep)
    publish.build_feed()
    print(f"[publish] {ep['audio_url']} ({ep['duration'] / 60:.1f} Min.)")

    if not args.no_email and config.load("settings")["email"].get("enabled", True):
        from . import emailer
        emailer.send(ep, mp3)


if __name__ == "__main__":
    main()
