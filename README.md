<div align="center">

# tiktok-ai-growth-pipeline

**AI-generated Malay TikTok videos to grow to 1,000 followers, then TikTok Shop affiliate.**<br>
Facts-only guardrails · AI voice, captions & backgrounds · manual posting

[![render](https://github.com/arifbazli/tiktok-ai-growth-pipeline/actions/workflows/render.yml/badge.svg)](https://github.com/arifbazli/tiktok-ai-growth-pipeline/actions/workflows/render.yml)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![FFmpeg](https://img.shields.io/badge/ffmpeg-1080×1920-007808?logo=ffmpeg&logoColor=white)
![Pydantic](https://img.shields.io/badge/pydantic-v2-E92063?logo=pydantic&logoColor=white)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)

</div>

<p align="center">
  <img src="docs/assets/flow-horizontal.svg" width="100%"
       alt="1 Facts → 2 AI script → 3 QA check → 4 Approve → 5 Render → 6 Post by hand in TikTok → 7 Track → 8 Review → back to 1 every week">
</p>

**Stage 1 (now):** grow to 1,000 followers, no affiliate links. **Stage 2:** TikTok Shop affiliate, unlocks at 1,000 followers.

## Features

| | |
|---|---|
| ✍️ **Facts-only scripts** | An LLM (via OmniRoute) writes a 20–30 s Malay script. Every line must cite a fact you supplied. |
| 🛡️ **QA gate** | Blocks health claims, "dijamin", fake reviews, "terbaik", invented numbers or prices. Rules + an LLM check, 2 rounds max. |
| 🎙️ **Voice & captions** | `ms-MY` neural voice (edge-tts) with large burned-in captions and a keyword banner. |
| 🖼️ **AI backgrounds** *(optional)* | Behind your **real** product photo in the hook; scenes or fact cards in tips videos. The product is never AI-made. |
| 🎬 **TikTok-ready MP4** | 1080×1920 · 25 fps · H.264, checked on every render. Comes with a post checklist. |
| ✋ **Manual posting** | You post in the TikTok app. No auto-posting, no bots. |

## Quick start

```bash
uv sync && cp .env.example .env     # needs ffmpeg; add OmniRoute key + models
uv run pytest -q                    # all tests, no network needed
uv run tiktok-pipeline render example-rak-rempah --placeholders   # demo video, no API key
```

## Daily use

```bash
scripts/new_product.sh                               # or scripts/new_topic.sh
uv run tiktok-pipeline script products/<slug>.json   # 1–3  facts → script → QA
uv run tiktok-pipeline approve <slug>                # 4    after you read it
uv run tiktok-pipeline images <slug>                 #      optional AI backgrounds
uv run tiktok-pipeline render <slug>                 # 5    your media in input/images|clips/<slug>/
scripts/fetch_latest.sh                              # 6    copy to POST_DIR, then post in TikTok
```

Steps 7–8: log results in `content/tracker.csv` and review them weekly.

## Configuration

Set these in `.env` (gitignored). The full list is in [`.env.example`](.env.example).

| Key | Purpose |
|---|---|
| `OMNIROUTE_API_KEY` | LLM + image gateway key |
| `SCRIPT_MODEL` / `QA_MODEL` | two different text models |
| `IMAGE_MODEL` | optional; must allow publishing (evaluation-only models are blocked) |
| `POST_DIR` | folder for videos to post |

## Docs

[Growth plan](docs/growth-plan.md) · [Ramadan 2027](docs/ramadan-2027.md) · [Troubleshooting](docs/troubleshooting.md)
