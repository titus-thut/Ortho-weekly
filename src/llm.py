"""Gratis-LLM-Zugang: Google Gemini (Free Tier) oder Fallback GitHub Models."""
from __future__ import annotations

import json
import os
import re
import time

import requests

from . import config


def provider() -> str:
    return "gemini" if os.environ.get("GEMINI_API_KEY") else "github"


def _gemini(prompt: str, max_tokens: int) -> str:
    key = os.environ["GEMINI_API_KEY"]
    models = config.load("settings")["llm"]["gemini_models"]
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.4,
            "maxOutputTokens": max_tokens,
            "responseMimeType": "application/json",
        },
    }
    last_err = None
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for attempt in range(3):
            try:
                r = requests.post(url, params={"key": key}, json=body, timeout=240)
            except requests.RequestException as e:
                # Zeitüberschreitung/Verbindungsfehler: Modell hängt -> nächstes Modell
                last_err = f"{model}: {e.__class__.__name__}"
                print(f"[llm] {last_err}")
                break
            if r.status_code == 200:
                try:
                    parts = r.json()["candidates"][0]["content"]["parts"]
                    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                    if text.strip():
                        return text
                    last_err = f"{model}: leere Antwort"
                except (ValueError, KeyError, IndexError) as e:
                    last_err = f"{model}: ungültige Antwort ({e.__class__.__name__})"
                print(f"[llm] {last_err}")
                continue
            last_err = f"{model}: HTTP {r.status_code} {r.text[:300]}"
            print(f"[llm] {last_err}")
            if r.status_code in (400, 403, 404):
                break  # Modell nicht verfügbar -> nächstes probieren
            if attempt < 2:
                time.sleep(30 * (attempt + 1))  # 503/429: überlastet -> warten
    raise RuntimeError(f"Gemini fehlgeschlagen: {last_err}")


def _github(prompt: str, max_tokens: int) -> str:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        raise RuntimeError("Weder GEMINI_API_KEY noch GITHUB_TOKEN gesetzt.")
    model = config.load("settings")["llm"]["github_model"]
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.4,
        "max_tokens": min(max_tokens, 4000),
        "response_format": {"type": "json_object"},
    }
    for attempt in range(3):
        try:
            r = requests.post(
                "https://models.github.ai/inference/chat/completions",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json=body, timeout=240,
            )
            if r.status_code == 200:
                text = r.json()["choices"][0]["message"]["content"]
                if text and text.strip():
                    return text
                print("[llm] GitHub Models: leere Antwort")
            else:
                print(f"[llm] GitHub Models HTTP {r.status_code} {r.text[:300]}")
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as e:
            print(f"[llm] GitHub Models Fehler: {e.__class__.__name__}: {str(e)[:200]}")
        if attempt < 2:
            time.sleep(30 * (attempt + 1))
    raise RuntimeError("GitHub Models fehlgeschlagen")


def parse_json(text: str):
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=0)
    return json.loads(text[start:])


def _call(prompt: str, max_tokens: int) -> str:
    """Gemini zuerst; wenn alle Gemini-Modelle scheitern, GitHub Models als Fallback."""
    if provider() == "gemini":
        try:
            return _gemini(prompt, max_tokens)
        except Exception as e:
            print(f"[llm] Gemini nicht verfügbar ({str(e)[:200]}) -> Fallback GitHub Models")
    return _github(prompt, max_tokens)


def complete_json(prompt: str, max_tokens: int = 16000):
    raw = _call(prompt, max_tokens)
    try:
        return parse_json(raw)
    except json.JSONDecodeError:
        print("[llm] Ungültiges JSON, zweiter Versuch …")
        return parse_json(_call(prompt + "\n\nReturn ONLY valid JSON.", max_tokens))
