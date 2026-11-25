"""Podcast-Skript erzeugen (inkl. Rückblick auf die Vorwoche)."""
from __future__ import annotations

import json
from datetime import date

from . import config, llm


def previous_episode(week_id: str) -> dict | None:
    files = sorted(p for p in config.EPISODES.glob("*.json") if p.stem < week_id)
    if not files:
        return None
    return json.loads(files[-1].read_text(encoding="utf-8"))


def _previous_text(prev: dict | None) -> str:
    if not prev:
        return "None, this is the first episode."
    lines = [f"Week {prev['week']} – {prev.get('title', '')}"]
    for p in prev["papers"]:
        lines.append(f"- {p['journal']}: {p['title']} → take-home: {p.get('take_home', '')}")
    return "\n".join(lines)


def write(papers: list[dict], week_id: str, today: date) -> dict:
    settings = config.load("settings")["podcast"]
    prev = previous_episode(week_id)
    paper_txt = []
    for i, a in enumerate(papers, 1):
        first = a["authors"][0] if a["authors"] else "unknown"
        paper_txt.append(
            f"[{i}] PMID {a['pmid']} | {a['journal']} | first author: {first} | "
            f"category: {a['category']} | types: {', '.join(a['pub_types'])}\n"
            f"TITLE: {a['title']}\nABSTRACT:\n{a['abstract']}\n"
        )
    prompt = (config.prompt("script")
              .replace("{{TITLE}}", settings["title"])
              .replace("{{DATE}}", today.strftime("%d %B %Y"))
              .replace("{{WEEK}}", week_id)
              .replace("{{WORDS}}", str(settings["target_words"]))
              .replace("{{PREVIOUS}}", _previous_text(prev))
              .replace("{{PAPERS}}", "\n".join(paper_txt)))
    data = llm.complete_json(prompt, max_tokens=32000)
    take = {str(t.get("pmid")): t.get("take_home", "") for t in data.get("take_homes", [])}
    for a in papers:
        a["take_home"] = take.get(a["pmid"], a.get("why", ""))
    return data


def full_text(data: dict) -> list[str]:
    """Skript als Liste von Abschnitten (für TTS)."""
    parts = [data.get("intro", ""), data.get("recap", "")]
    parts += [s.get("text", "") for s in data.get("segments", [])]
    parts.append(data.get("outro", ""))
    return [p.strip() for p in parts if p and p.strip()]
