"""Neue Publikationen der letzten Tage aus PubMed holen (gratis, E-utilities)."""
from __future__ import annotations

import os
import time
import xml.etree.ElementTree as ET
from datetime import date, timedelta

import requests

from . import config

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
EXCLUDED_TYPES = {
    "Comment", "Editorial", "Letter", "Erratum", "Published Erratum", "Case Reports",
    "Retraction of Publication", "Retracted Publication", "News", "Biography", "Interview",
    "Expression of Concern",
}


def _params(**kw) -> dict:
    p = {"db": "pubmed", "tool": "ortho-weekly", **kw}
    if os.environ.get("NCBI_API_KEY"):
        p["api_key"] = os.environ["NCBI_API_KEY"]
    return p


def _get(endpoint: str, **kw) -> requests.Response:
    for attempt in range(4):
        r = requests.get(f"{EUTILS}/{endpoint}", params=_params(**kw), timeout=60)
        if r.status_code == 200:
            time.sleep(0.4)  # NCBI: max. 3 Anfragen/Sekunde ohne Key
            return r
        time.sleep(2 * (attempt + 1))
    r.raise_for_status()
    return r


def _journal_clause(journals: list[dict]) -> str:
    return "(" + " OR ".join(f'"{j["ta"]}"[ta]' for j in journals) + ")"


def search(query: str, start: date, end: date, retmax: int = 400) -> list[str]:
    term = f'{query} AND ("{start:%Y/%m/%d}"[edat] : "{end:%Y/%m/%d}"[edat]) AND english[la]'
    r = _get("esearch.fcgi", term=term, retmax=retmax, retmode="json")
    return r.json()["esearchresult"]["idlist"]


def _text(el) -> str:
    return "".join(el.itertext()).strip() if el is not None else ""


def parse_articles(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    out = []
    for art in root.findall(".//PubmedArticle"):
        mc = art.find("MedlineCitation")
        a = mc.find("Article")
        abstract_parts = []
        for ab in a.findall("Abstract/AbstractText"):
            label = ab.get("Label")
            txt = _text(ab)
            abstract_parts.append(f"{label}: {txt}" if label else txt)
        authors = []
        for au in a.findall("AuthorList/Author"):
            last = _text(au.find("LastName")) or _text(au.find("CollectiveName"))
            ini = _text(au.find("Initials"))
            if last:
                authors.append(f"{last} {ini}".strip())
        doi = ""
        for aid in art.findall("PubmedData/ArticleIdList/ArticleId"):
            if aid.get("IdType") == "doi":
                doi = _text(aid)
        if not doi:
            for eid in a.findall("ELocationID"):
                if eid.get("EIdType") == "doi":
                    doi = _text(eid)
        out.append({
            "pmid": _text(mc.find("PMID")),
            "title": _text(a.find("ArticleTitle")),
            "abstract": "\n".join(abstract_parts),
            "journal": _text(mc.find("MedlineJournalInfo/MedlineTA")) or _text(a.find("Journal/ISOAbbreviation")),
            "authors": authors,
            "doi": doi,
            "pub_types": [_text(pt) for pt in a.findall("PublicationTypeList/PublicationType")],
        })
    return out


def fetch_details(pmids: list[str]) -> list[dict]:
    articles = []
    for i in range(0, len(pmids), 150):
        r = _get("efetch.fcgi", id=",".join(pmids[i:i + 150]), retmode="xml")
        articles.extend(parse_articles(r.text))
    return articles


def collect(end: date | None = None) -> dict[str, list[dict]]:
    """Gibt {kategorie: [artikel, ...]} zurück, ohne Duplikate über Kategorien."""
    settings = config.load("settings")
    journals = config.load("journals")
    topics = config.load("topics")
    end = end or date.today()
    start = end - timedelta(days=settings["selection"]["lookback_days"])
    tier_of = {j["ta"]: j["tier"] for grp in journals.values() for j in grp}
    seen: set[str] = set()
    result: dict[str, list[dict]] = {}
    for cat, spec in topics.items():
        q_ortho = f'{_journal_clause(journals["orthopaedic"])} AND {spec["query"]}'
        q_general = f'{_journal_clause(journals["general"])} AND {spec.get("general_query", spec["query"])}'
        ids = list(dict.fromkeys(search(q_ortho, start, end) + search(q_general, start, end, retmax=50)))
        ids = [i for i in ids if i not in seen]
        print(f"[fetch] {cat}: {len(ids)} Treffer ({start} bis {end})")
        arts = fetch_details(ids) if ids else []
        kept = []
        for art in arts:
            if set(art["pub_types"]) & EXCLUDED_TYPES or not art["abstract"]:
                continue
            art["category"] = cat
            art["tier"] = tier_of.get(art["journal"], 3)
            kept.append(art)
            seen.add(art["pmid"])
        result[cat] = kept
    return result
