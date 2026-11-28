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


def _silence(work: Path, seconds: float) -> Path:
    path = work / f"silence_{seconds:.2f}.mp3"
    if not path.exists():
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        "anullsrc=r=24000:cl=mono", "-t", f"{seconds:.2f}", "-c:a", "libmp3lame",
                        "-b:a", "48k", str(path)], check=True)
    return path


def synthesize(sections: list[str | float], out_mp3: Path, voices: list[str] | None = None,
               rate: str | None = None, fallback_voice: str | None = None,
               gap: float = 1.2) -> float:
    """Erzeugt ein MP3 aus den Abschnitten und gibt die Dauer in Sekunden zurück.

    Ein Text-Abschnitt wird vorgelesen, eine Zahl bedeutet Stille in Sekunden (z.B. Denkpause).
    Zwischen zwei Text-Abschnitten kommt automatisch eine kurze Pause (`gap`).
    Die Stimmen in `voices` werden der Reihe nach probiert, zuletzt Piper (offline).
    """
    v = config.load("settings")["voice"]
    voices = voices or [v["name"]]
    rate = rate or v.get("rate", "+0%")
    fallback_voice = fallback_voice or v.get("fallback_voice", "en_US-ryan-high")
    work = out_mp3.parent / f"tts_{out_mp3.stem}"
    work.mkdir(parents=True, exist_ok=True)
    texts = [(i, s) for i, s in enumerate(sections) if isinstance(s, str)]
    part = {i: work / f"part_{i:03d}.mp3" for i, _ in texts}

    used = None
    for voice in voices:  # einheitliche Stimme: bei einem Fehler die ganze Folge mit der nächsten
        try:
            for i, text in texts:
                asyncio.run(_speak(text, part[i], voice, rate))
            used = voice
            break
        except RuntimeError as e:
            print(f"[tts] Stimme {voice} nicht verfügbar ({e})")
    if used is None:
        print(f"[tts] edge-tts nicht verfügbar -> Fallback Piper ({fallback_voice})")
        for i, text in texts:
            _piper(text, part[i], fallback_voice)
        used = f"piper:{fallback_voice}"
    print(f"[tts] Stimme: {used}, {len(texts)} Abschnitte")

    entries: list[Path] = []
    prev_text = False
    for i, s in enumerate(sections):
        if isinstance(s, str):
            if prev_text and gap > 0:
                entries.append(_silence(work, gap))
            entries.append(part[i])
            prev_text = True
        else:
            entries.append(_silence(work, float(s)))
            prev_text = False
    listfile = work / "list.txt"
    listfile.write_text("\n".join(f"file '{p.resolve()}'" for p in entries), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(listfile), "-ar", "24000", "-ac", "1", "-c:a", "libmp3lame",
                    "-b:a", "48k", str(out_mp3)], check=True)
    dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(out_mp3)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return float(dur)
