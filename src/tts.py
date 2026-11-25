"""Gratis Text-to-Speech mit edge-tts (Microsoft-Neural-Stimmen, kein Key nötig)."""
from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

import edge_tts

from . import config


PIPER_DIR = Path.home() / ".cache" / "piper-voices"


async def _speak(text: str, path: Path, voice: str, rate: str) -> None:
    for attempt in range(4):
        try:
            await edge_tts.Communicate(text, voice, rate=rate).save(str(path))
            if path.exists() and path.stat().st_size > 0:
                return
        except Exception as e:  # Netzwerkfehler -> erneut versuchen
            print(f"[tts] Versuch {attempt + 1} fehlgeschlagen: {e}")
        await asyncio.sleep(5 * (attempt + 1))
    raise RuntimeError(f"TTS fehlgeschlagen für {path.name}")


def _piper(text: str, path: Path, voice: str) -> None:
    """Fallback: Open-Source-TTS Piper, läuft offline im Runner (gratis)."""
    import sys
    PIPER_DIR.mkdir(parents=True, exist_ok=True)
    model = PIPER_DIR / f"{voice}.onnx"
    if not model.exists():
        subprocess.run([sys.executable, "-m", "piper.download_voices", voice,
                        "--data-dir", str(PIPER_DIR)], check=True)
    wav = path.with_suffix(".wav")
    subprocess.run([sys.executable, "-m", "piper", "-m", str(model), "-f", str(wav)],
                   input=text, text=True, check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-ar", "24000",
                    "-ac", "1", "-c:a", "libmp3lame", "-b:a", "48k", str(path)], check=True)
    wav.unlink()


def synthesize(sections: list[str], out_mp3: Path) -> float:
    """Erzeugt ein MP3 aus den Abschnitten, gibt die Dauer in Sekunden zurück."""
    v = config.load("settings")["voice"]
    work = out_mp3.parent / "tts_parts"
    work.mkdir(parents=True, exist_ok=True)
    parts = [work / f"part_{i:02d}.mp3" for i in range(len(sections))]
    try:
        for text, p in zip(sections, parts):
            asyncio.run(_speak(text, p, v["name"], v.get("rate", "+0%")))
    except RuntimeError as e:
        # Einheitliche Stimme: dann die ganze Folge mit Piper erzeugen
        print(f"[tts] edge-tts nicht verfügbar ({e}) -> Fallback Piper")
        for text, p in zip(sections, parts):
            _piper(text, p, v.get("fallback_voice", "en_US-ryan-high"))
    # Kurze Pause zwischen den Abschnitten
    pause = work / "pause.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "anullsrc=r=24000:cl=mono", "-t", "1.2", "-c:a", "libmp3lame",
                    "-b:a", "48k", str(pause)], check=True)
    listfile = work / "list.txt"
    entries = []
    for i, p in enumerate(parts):
        if i:
            entries.append(f"file '{pause.resolve()}'")
        entries.append(f"file '{p.resolve()}'")
    listfile.write_text("\n".join(entries), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(listfile), "-ar", "24000", "-ac", "1", "-c:a", "libmp3lame",
                    "-b:a", "64k", str(out_mp3)], check=True)
    dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(out_mp3)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return float(dur)
