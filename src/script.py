"""Podcast-Skript erzeugen (inkl. Rückblick auf die Vorwoche)."""
from __future__ import annotations

import json
import re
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
    try:
        data = llm.complete_json(prompt, max_tokens=32000)
        if not isinstance(data, dict) or not data.get("segments"):
            raise ValueError("Skript ohne Abschnitte")
    except Exception as e:
        print(f"[script] KI-Skript fehlgeschlagen ({str(e)[:200]}) -> Kurzfassung aus den Abstracts")
        data = fallback(papers, prev, today)
    take = {str(t.get("pmid")): t.get("take_home", "") for t in data.get("take_homes", [])}
    for a in papers:
        a["take_home"] = take.get(a["pmid"], a.get("why", ""))
    return data


def conclusion(abstract: str, max_sentences: int = 3) -> str:
    """Schlussfolgerung der Autoren aus dem Abstract (Abschnitt CONCLUSION, sonst letzte Sätze)."""
    lines = [ln.strip() for ln in abstract.split("\n") if ln.strip()]
    for ln in lines:
        head, sep, rest = ln.partition(":")
        if sep and head.strip().upper().startswith(("CONCLUSION", "INTERPRETATION")):
            sents = re.split(r"(?<=[.!?])\s+", rest.strip())
            return " ".join(sents[:max_sentences])
    sents = re.split(r"(?<=[.!?])\s+", " ".join(lines))
    sents = [s for s in sents if not s.upper().startswith(("LEVEL OF EVIDENCE", "TRIAL REGISTRATION"))]
    return " ".join(sents[-2:])


def fallback(papers: list[dict], prev: dict | None, today: date) -> dict:
    """Notfall-Skript ohne KI: Titel + Schlussfolgerung der Autoren (wörtlich aus dem Abstract)."""
    intro = (f"Welcome to Ortho Weekly for {today.strftime('%d %B %Y')}. This week is a short edition: "
             f"for each of the {len(papers)} selected papers you will hear the title and the authors' own "
             f"conclusion from the abstract.")
    if prev and prev.get("papers"):
        recap = "First, a quick recap of last week's take-home messages. " + " ".join(
            f"{p.get('take_home', '')}" for p in prev["papers"] if p.get("take_home"))
    else:
        recap = "This is the first episode, so there is no recap of last week."
    segments, takes = [], []
    for i, a in enumerate(papers, 1):
        first = a["authors"][0].split()[0] if a["authors"] else ""
        concl = conclusion(a.get("abstract", ""))
        segments.append({"pmid": a["pmid"], "text": (
            f"Paper {i}. From {a['journal']}" + (f", first author {first}" if first else "") + ". "
            f"{a['title']} The authors conclude: {concl}")})
        takes.append({"pmid": a["pmid"], "take_home": re.split(r"(?<=[.!?])\s+", concl)[0] if concl else ""})
    return {
        "episode_title": "Short edition: the authors' conclusions",
        "intro": intro,
        "recap": recap,
        "segments": segments,
        "outro": "That's it for this week. All references with D.O.I.s are in the show notes and the email. "
                 "See you next Sunday.",
        "take_homes": takes,
    }


def full_text(data: dict) -> list[str]:
    """Skript als Liste von Abschnitten (für TTS)."""
    parts = [data.get("intro", ""), data.get("recap", "")]
    parts += [s.get("text", "") for s in data.get("segments", [])]
    parts.append(data.get("outro", ""))
    return [p.strip() for p in parts if p and p.strip()]
