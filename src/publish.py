"""MP3 als GitHub-Release hochladen und Podcast-RSS-Feed (GitHub Pages) aktualisieren."""
from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape

from . import config


def repo() -> str:
    return os.environ.get("GITHUB_REPOSITORY", "titus-thut/ortho-weekly")


def pages_url() -> str:
    owner, name = repo().split("/")
    return f"https://{owner.lower()}.github.io/{name}"


def release_mp3(mp3: Path, tag: str, title: str, notes: str) -> str:
    """Lädt das MP3 als Release-Asset hoch und gibt die Download-URL zurück."""
    exists = subprocess.run(["gh", "release", "view", tag, "-R", repo()],
                            capture_output=True).returncode == 0
    if exists:
        subprocess.run(["gh", "release", "upload", tag, str(mp3), "--clobber", "-R", repo()], check=True)
    else:
        subprocess.run(["gh", "release", "create", tag, str(mp3), "-R", repo(),
                        "--title", title, "--notes", notes], check=True)
    return f"https://github.com/{repo()}/releases/download/{tag}/{mp3.name}"


def save_episode(ep: dict) -> Path:
    config.EPISODES.mkdir(exist_ok=True)
    path = config.EPISODES / f"{ep['week']}.json"
    path.write_text(json.dumps(ep, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def specials_dir() -> Path:
    # Unterordner: wird vom Wochen-Rückblick (episodes/*.json) bewusst nicht erfasst
    return config.EPISODES / "specials"


def save_special(ep: dict) -> Path:
    specials_dir().mkdir(parents=True, exist_ok=True)
    path = specials_dir() / f"{ep['id']}.json"
    path.write_text(json.dumps(ep, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def shownotes_text(ep: dict) -> str:
    lines = []
    for i, p in enumerate(ep["papers"], 1):
        au = p["authors"][0] + (" et al." if len(p["authors"]) > 1 else "") if p["authors"] else ""
        lines.append(f"{i}. {au} {p['title']} {p['journal']}. PMID {p['pmid']}"
                     + (f". doi:{p['doi']}" if p.get("doi") else ""))
        if p.get("take_home"):
            lines.append(f"   Take-home: {p['take_home']}")
    return "\n".join(lines)


def _hms(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def build_feed() -> Path:
    pod = config.load("settings")["podcast"]
    eps = []
    files = list(config.EPISODES.glob("*.json")) + list(specials_dir().glob("*.json"))
    for f in files:
        ep = json.loads(f.read_text(encoding="utf-8"))
        if ep.get("audio_url"):
            eps.append(ep)
    eps.sort(key=lambda e: e["published"], reverse=True)
    items = []
    for ep in eps[:100]:
        pub = datetime.fromisoformat(ep["published"])
        if pub.tzinfo is None:
            pub = pub.replace(tzinfo=timezone.utc)
        if ep.get("special"):
            title = ep["title"]
            desc = escape(ep.get("description", ""))
            guid = f"ortho-weekly-special-{ep['id']}"
        else:
            title = ep["week"] + " – " + ep.get("title", "")
            desc = escape(shownotes_text(ep))
            # Datum in der guid: eine neu erstellte Wochenfolge gilt in Podcast-Apps sicher als neu
            guid = f"ortho-weekly-{ep['week']}-{ep['published'][:10]}"
        items.append(f"""    <item>
      <title>{escape(title)}</title>
      <description>{desc}</description>
      <content:encoded><![CDATA[<pre>{desc}</pre>]]></content:encoded>
      <enclosure url="{escape(ep['audio_url'])}" length="{ep.get('audio_bytes', 0)}" type="audio/mpeg"/>
      <guid isPermaLink="false">{guid}</guid>
      <pubDate>{format_datetime(pub)}</pubDate>
      <itunes:duration>{_hms(ep.get('duration', 0))}</itunes:duration>
      <itunes:explicit>false</itunes:explicit>
    </item>""")
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:content="http://purl.org/rss/1.0/modules/content/">
  <channel>
    <title>{escape(pod['title'])}</title>
    <link>{pages_url()}/</link>
    <description>{escape(pod['description'])}</description>
    <language>{pod['language']}</language>
    <itunes:author>{escape(pod['author'])}</itunes:author>
    <itunes:image href="{pages_url()}/cover.png"/>
    <itunes:category text="Science"><itunes:category text="Medicine"/></itunes:category>
    <itunes:explicit>false</itunes:explicit>
    <itunes:block>Yes</itunes:block>
{chr(10).join(items)}
  </channel>
</rss>
"""
    config.DOCS.mkdir(exist_ok=True)
    path = config.DOCS / "feed.xml"
    path.write_text(feed, encoding="utf-8")
    return path
