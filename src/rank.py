"""Vorfiltern (Heuristik) und KI-Auswahl der wichtigsten Papers."""
from __future__ import annotations

from . import config, llm

TYPE_SCORE = {
    "Randomized Controlled Trial": 5,
    "Meta-Analysis": 4,
    "Systematic Review": 2.5,
    "Multicenter Study": 1.5,
    "Clinical Trial": 2,
    "Comparative Study": 0.5,
    "Practice Guideline": 3,
    "Guideline": 3,
    "Review": -1,
}
TIER_SCORE = {0: 4, 1: 3, 2: 2, 3: 1}
KEYWORDS = {"randomi": 2, "registry": 1, "multicent": 1, "prospective": 1, "long-term": 1,
            "minimum follow-up": 1, "propensity": 0.5}


def heuristic(art: dict) -> float:
    s = TIER_SCORE.get(art.get("tier", 3), 1)
    s += sum(TYPE_SCORE.get(t, 0) for t in art["pub_types"])
    text = (art["title"] + " " + art["abstract"]).lower()
    s += sum(v for k, v in KEYWORDS.items() if k in text)
    return s


def preselect(by_cat: dict[str, list[dict]]) -> list[dict]:
    caps = config.load("settings")["selection"]["candidates_per_category"]
    if llm.provider() == "github":  # kleinere Limits beim Fallback
        caps = {k: max(6, v // 4) for k, v in caps.items()}
    out = []
    for cat, arts in by_cat.items():
        arts = sorted(arts, key=heuristic, reverse=True)[: caps.get(cat, 30)]
        out.extend(arts)
    return out


def select(candidates: list[dict]) -> list[dict]:
    if not candidates:
        return []
    settings = config.load("settings")["selection"]
    topics = config.load("topics")
    abstract_chars = 1100 if llm.provider() == "gemini" else 350
    lines = []
    for a in candidates:
        lines.append(
            f"PMID {a['pmid']} | category: {a['category']} | journal: {a['journal']} | "
            f"types: {', '.join(a['pub_types'])}\nTITLE: {a['title']}\n"
            f"ABSTRACT: {a['abstract'][:abstract_chars]}\n"
        )
    weights = ", ".join(f"{topics[k]['label']} ({k}) ≈ {int(v * 100)}%"
                        for k, v in settings["weights"].items())
    prompt = (config.prompt("rank")
              .replace("{{N}}", str(settings["total_papers"]))
              .replace("{{WEIGHTS}}", weights)
              .replace("{{CANDIDATES}}", "\n".join(lines)))
    try:
        result = llm.complete_json(prompt, max_tokens=8000)
        picks = result.get("selected", result) if isinstance(result, dict) else result
    except Exception as e:
        print(f"[rank] KI-Auswahl fehlgeschlagen ({str(e)[:200]}) -> Heuristik-Auswahl")
        picks = []
    by_id = {a["pmid"]: a for a in candidates}
    chosen = []
    for p in picks:
        pmid = str(p.get("pmid", "")).strip()
        if pmid in by_id and by_id[pmid] not in chosen:
            art = dict(by_id[pmid])
            art["why"] = p.get("why", "")
            art["category"] = p.get("category", art["category"])
            chosen.append(art)
    if not chosen:  # Notfall: Heuristik
        chosen = sorted(candidates, key=heuristic, reverse=True)[: settings["total_papers"]]
    return chosen[: settings["total_papers"] + 1]
