# Ortho Weekly 🎧

Jeden **Sonntag** automatisch: die wichtigsten neuen Publikationen der führenden orthopädischen Journals in den Bereichen **gelenkerhaltende Hüftchirurgie** (PAO, chirurgische Hüftluxation, FAI, Dysplasie), **Hüfte allgemein** und **Traumatologie**. Du bekommst sie als **englische Podcast-Folge (~15 Min.)**, inklusive **Rückblick auf die Vorwoche**, als Podcast-Feed und per E-Mail mit MP3 und Literaturliste.

**Kosten: 0 CHF.** Das Projekt nutzt PubMed, Google Gemini (Free Tier), Gratis-Stimmen (edge-tts) sowie GitHub Actions und Pages.

## So funktioniert es
1. **PubMed**: alle neuen Artikel der letzten 7 Tage aus ca. 30 Journals (`config/journals.yaml`) zu den Themen in `config/topics.yaml`
2. **Vorfilter**: Editorials, Briefe und Case Reports fallen weg. Danach Ranking nach Evidenz (RCT, Meta-Analyse, Register) und Journal
3. **KI-Auswahl** (Gemini): die 7 wichtigsten Papers
4. **Skript**: Intro → Rückblick Vorwoche → Papers (Frage, Design, Resultate, Limitation, Take-home) → Outro. Die Inhalte stammen nur aus den Abstracts.
5. **Audio**: Gratis-Neural-Stimme, als MP3 auf GitHub Releases
6. **Feed** (`docs/feed.xml`, GitHub Pages) und **E-Mail** mit MP3-Anhang, PubMed- und DOI-Links

## Einrichtung (einmalig, ca. 15 Minuten)

### 1. Gratis-Schlüssel für die KI (Google Gemini)
1. https://aistudio.google.com/apikey öffnen und mit dem Google-Konto anmelden
2. **Create API key** wählen und den Schlüssel kopieren (gratis, keine Kreditkarte nötig)

### 2. Gmail-App-Passwort für den E-Mail-Versand
1. Im Google-Konto muss die **2-Faktor-Authentifizierung** aktiv sein
2. https://myaccount.google.com/apppasswords öffnen, Name „Ortho Weekly“ eingeben und das 16-stellige Passwort kopieren

### 3. Secrets im Repo hinterlegen
GitHub → dieses Repo → **Settings → Secrets and variables → Actions → New repository secret**:

| Name | Wert |
|---|---|
| `GEMINI_API_KEY` | Schlüssel aus Schritt 1 |
| `GMAIL_USER` | deine Gmail-Adresse (Absender) |
| `GMAIL_APP_PASSWORD` | App-Passwort aus Schritt 2 |
| `MAIL_TO` | *(optional)* Empfänger, z.B. Spital-Adresse. Standard: `GMAIL_USER` |

> Ohne `GEMINI_API_KEY` nutzt das Tool automatisch **GitHub Models** (ebenfalls gratis, aber mit kleineren Limits und deshalb etwas weniger Kandidaten).

### 4. GitHub Pages einschalten (für den Podcast-Feed)
**Settings → Pages → Source: Deploy from a branch → Branch: `main`, Ordner `/docs` → Save**

### 5. Ersten Testlauf starten
**Actions → Ortho Weekly → Run workflow**. Mit dem Häkchen *dry_run* entsteht nur das Skript (als Artefakt herunterladbar), ohne Audio und E-Mail.

### 6. Podcast abonnieren
Feed-URL: **`https://titus-thut.github.io/ortho-weekly/feed.xml`**
- **Apple Podcasts**: Mediathek → `…` oben rechts → *Sendung per URL folgen*
- **Overcast / Pocket Casts**: *Add URL*

> Hinweis: Das Repo ist öffentlich (sonst wäre GitHub Pages kostenpflichtig). Der Feed ist nicht gelistet (`itunes:block`), aber technisch für jeden mit Link abrufbar. Er enthält nur Zusammenfassungen öffentlicher Literatur.

## Anpassen
- **Länge, Anzahl Papers, Gewichtung, Stimme**: `config/settings.yaml`
  (andere Stimmen: `en-US-AndrewNeural`, `en-US-EmmaNeural`, `en-GB-SoniaNeural`, …)
- **Journals**: `config/journals.yaml`
- **Suchbegriffe**: `config/topics.yaml`
- **Stil des Podcasts**: `prompts/script.md`, **Auswahlkriterien**: `prompts/rank.md`

## Lokal testen
```bash
pip install -r requirements.txt
GEMINI_API_KEY=... python -m src.main --dry-run      # Skript nach out/
```

⚠️ Automatisch erstellte Zusammenfassungen können Fehler enthalten. Für klinische Entscheide immer das Original lesen.
