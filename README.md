<div align="center">

# tiktok-pipeline

**Facts in → TikTok video out.** Malay-first · facts-only · manual posting.

[![render](https://github.com/arifbazli/tiktok-pipeline/actions/workflows/render.yml/badge.svg)](https://github.com/arifbazli/tiktok-pipeline/actions/workflows/render.yml)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![FFmpeg](https://img.shields.io/badge/ffmpeg-1080×1920-007808?logo=ffmpeg&logoColor=white)
![Pydantic](https://img.shields.io/badge/pydantic-v2-E92063?logo=pydantic&logoColor=white)

</div>

## What it does

- **Writes** a 20–30 s Malay script from your facts (LLM via OmniRoute, strict JSON).
- **Blocks** health claims, guarantees, fake reviews, superlatives and invented numbers or prices (rules + LLM check).
- **Renders** an AI voice (edge-tts) with burned captions over your photos or clips: 1080×1920 MP4.
- **Adds AI backgrounds** (optional): behind your real product photo in the hook, and as scenes or fact cards in tips videos. The product itself is never AI-generated.
- **Hands you** the video plus a post checklist. **You post manually.** No auto-posting.

## How it works

<p align="center">
  <img src="docs/assets/architecture.svg" alt="1 Facts, 2 AI script, 3 QA check, 4 You approve, 5 Render, 6 Post by hand in TikTok, 7 Track, 8 Review, then back to 1 every week" width="560">
</p>

## Quick start

```bash
uv sync && cp .env.example .env        # needs ffmpeg; add OmniRoute key + models
uv run pytest -q                       # 91 tests
uv run tiktok-pipeline render example-rak-rempah --placeholders   # demo, no API key
```

## Daily use

```bash
scripts/new_product.sh                                # or scripts/new_topic.sh
uv run tiktok-pipeline script products/<slug>.json    # script + QA
uv run tiktok-pipeline approve <slug>                 # after you read it
uv run tiktok-pipeline images <slug>                  # optional AI backgrounds (IMAGE_MODEL)
uv run tiktok-pipeline render <slug>                  # your media in input/images|clips/<slug>/
scripts/fetch_latest.sh                               # copy to POST_DIR → post in TikTok
```

Log results in `content/tracker.csv` and review them weekly.

## Docs

[Growth plan](docs/growth-plan.md) · [Ramadan 2027](docs/ramadan-2027.md) · [Troubleshooting](docs/troubleshooting.md) · [`.env.example`](.env.example)

<sub>Caption font: Poppins Bold, SIL OFL 1.1 (`assets/fonts/OFL.txt`). Stage 2 (TikTok Shop Affiliate) unlocks at 1,000 followers.</sub>
