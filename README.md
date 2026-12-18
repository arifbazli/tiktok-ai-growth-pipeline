<div align="center">

# tiktok-pipeline

**Facts in, short-form video out.** A Malay-first, facts-only pipeline that turns a product or topic
fact sheet into a ready-to-post 1080×1920 TikTok video, with an AI voice-over, burned-in captions and a
compliance checklist. Posting stays **100% manual**.

[![render](https://github.com/arifbazli/tiktok-pipeline/actions/workflows/render.yml/badge.svg)](https://github.com/arifbazli/tiktok-pipeline/actions/workflows/render.yml)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![uv](https://img.shields.io/badge/uv-managed-DE5FE9?logo=uv&logoColor=white)
![Pydantic](https://img.shields.io/badge/pydantic-v2-E92063?logo=pydantic&logoColor=white)
![FFmpeg](https://img.shields.io/badge/ffmpeg-libx264%20%C2%B7%20libass-007808?logo=ffmpeg&logoColor=white)
![edge-tts](https://img.shields.io/badge/voice-edge--tts-0078D4)
![GitHub Actions](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)

<img src="docs/assets/architecture.svg" alt="Architecture: local facts → LLM script → QA gate → approve → render; optional GitHub Actions test renders to draft releases; manual posting, tracker and weekly review feed back into the prompts" width="100%">

</div>

---

## Why

Most product videos on TikTok over-hype their products. This pipeline does the opposite: **every spoken line has to trace back to a
fact you supplied**, a guardrail layer blocks invented claims, and a human approves each script before anything is rendered.

| | |
|---|---|
| 🧾 **Grounded generation** | LLM output is strict JSON validated by Pydantic; every segment cites fact IDs (`f0`, `price`, …). |
| 🛡️ **Two-layer QA gate** | Deterministic rules (ms + en) for health claims, guarantees, fake testimonials, superlatives, competitor bashing, prices or numbers not in the facts, fake urgency, then an LLM reviewer. Two failed rounds write `qa_report.json` and stop the render. |
| 🔁 **Self-correcting retries** | Validation errors are sent back to the model (max 3 attempts). Rate-limit, 5xx and empty-reasoning replies are retried with backoff. |
| 🗣️ **Natural Malay voice** | `ms-MY` neural voices via edge-tts, word-level timings, prices spoken as *"39 ringgit 90 sen"*. |
| 🎬 **Broadcast-correct output** | Ken Burns stills or your phone clips → 1080×1920 · 25 fps · H.264 · yuv420p · AAC, verified with ffprobe on every render. |
| 💬 **Readable captions** | Short TikTok-style chunks, safe-zone placement, number + unit never split, keyword banner for the first 3 s. |
| ✅ **Compliance checklist** | `post_checklist.md` per video: AI-content label, Commercial Music Library, image rights, disclosure. |
| 🔐 **Zero secrets in CI** | LLM runs locally through OmniRoute. GitHub Actions only renders and publishes **draft** releases with `contents: write`. |
| 📈 **Built-in growth loop** | `tracker.csv` → weekly review → keep the top formats → tune prompts. |

## Quick start

```bash
git clone https://github.com/arifbazli/tiktok-pipeline && cd tiktok-pipeline
sudo apt-get install -y --no-install-recommends ffmpeg   # or a static ffmpeg in ~/.local/bin
uv sync
cp .env.example .env                                     # OmniRoute key + models, POST_DIR
uv run pytest -q                                         # 91 tests, no network needed
```

Try a full render without any API key, using the committed example script and generated placeholder images:

```bash
uv run tiktok-pipeline render example-rak-rempah --placeholders
```

## Daily workflow

```bash
scripts/new_product.sh                              # 1  facts → products/<slug>.json
scripts/new_topic.sh                                #    or sourced tips → topics/<slug>.json
#  drop YOUR photos / clips in input/images/<slug>/ or input/clips/<slug>/  (01_, 02_ … order)
uv run tiktok-pipeline script products/<slug>.json  # 2  LLM script + QA gate
uv run tiktok-pipeline approve <slug>               # 3  human review → content/scripts/
uv run tiktok-pipeline render <slug>                # 4  → output/<slug>/release/
scripts/fetch_latest.sh                             # 5  copy to POST_DIR, print caption
#  6  post manually in TikTok, tick post_checklist.md
#  7  next day: log the numbers in content/tracker.csv
```

## CLI

| Command | Does | Exit codes |
|---|---|---|
| `script <facts.json>` | Generate + QA → `output/<slug>/script.json` (with `qa_history`) | `1` config · `2` QA failed · `3` LLM failed |
| `approve <slug>` | Copy the passed script → `content/scripts/<slug>.<lang>.json` | `1` not found |
| `render <slug> [--lang ms\|en] [--placeholders]` | Voice + captions + video → `output/<slug>/release/` | `4` TTS failed · `5` render failed |

## Configuration (`.env`, gitignored)

| Variable | Example | Notes |
|---|---|---|
| `LLM_PROVIDER` | `omniroute` | `omniroute` · `ollama` |
| `OMNIROUTE_BASE_URL` | `http://localhost:20128/v1` | OpenAI-compatible endpoint |
| `OMNIROUTE_API_KEY` | — | never commit |
| `SCRIPT_MODEL` | `openrouter/z-ai/glm-5.3:free-low` | pin a model; avoid `auto` |
| `QA_MODEL` | `openrouter/nvidia/nemotron-3-ultra-550b-a55b:free` | different from the script model |
| `TTS_VOICE_MS` / `TTS_VOICE_EN` | `ms-MY-YasminNeural` / `en-SG-LunaNeural` | `ms-MY-OsmanNeural`, `en-SG-WayneNeural` |
| `TTS_RATE` | `+10%` | speaking speed |
| `POST_DIR` | `/mnt/c/Users/<you>/Videos/TikTok` | where `fetch_latest.sh` copies videos |

## GitHub Actions

```bash
gh workflow run render.yml -f product=products/<slug>.json -f lang=ms -f placeholders=true
gh workflow run batch.yml  -f lang=ms -f placeholders=true    # all approved scripts, max-parallel 2
gh run watch "$(gh run list -L 1 --json databaseId --jq '.[0].databaseId')" --exit-status
gh release list -L 5 && gh release download <tag> -D /tmp/rel
```

Real footage is rendered **locally**. CI is for reproducible test renders, which are published as **draft** releases titled
`[PLACEHOLDER - DO NOT POST]` when placeholder images were used.

## Project layout

```
src/tiktok_pipeline/   schemas · llm · script · qa · pipeline · tts · video · render · checklist · cli
prompts/               script.md (products) · topic.md (informational) · qa.md
products/ topics/      fact sheets (JSON)
content/               scripts/ (approved) · tracker.csv
input/                 images/<slug>/ · clips/<slug>/   (gitignored: your media)
output/                renders (gitignored)
assets/fonts/          Poppins Bold (SIL OFL 1.1) for captions
docs/                  growth-plan.md · ramadan-2027.md · assets/architecture.svg
scripts/               new_product.sh · new_topic.sh · fetch_latest.sh
.github/workflows/     render.yml · batch.yml
```

## Guardrails

- **Facts only:** no invented features, reviews, results, "used for 30 days" stories, or prices.
- **Blocked by QA:** health/medical claims · "guaranteed/dijamin" · fake testimonials · unverifiable superlatives ·
  competitor bashing · prices/numbers not in the facts · fake urgency.
- **Platform-honest:** label AI content, use only the Commercial Music Library, use only media you own or have a licence for.
- **Growth without tricks:** no bots, fake followers, follow/unfollow or engagement bait. **No auto-posting, ever.**
- **No secrets in git:** `.env` is gitignored; `gh secret set` if ever needed.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `CONFIG ERROR: missing settings` | Fill `OMNIROUTE_API_KEY`, `SCRIPT_MODEL`, `QA_MODEL` in `.env`. |
| `HTTP 401 invalid_api_key` | Rotate the key in OmniRoute → Dashboard → Endpoints. |
| `HTTP 410 model_shutdown` | Upstream retired the model. List models at `/v1/models`, test one, update `.env`. |
| `model_cooldown` / 429 / slow | Free-tier rate limit; retries are automatic. Wait or switch to another `:free` model. |
| `empty content (reasoning model…)` | Use a non-thinking variant, e.g. `glm-5.3:free-low`. |
| `QA FAILED … qa_report.json` | Read the issues. Usually the facts are too thin, so add verified facts. |
| `Connection refused :20128` | OmniRoute isn't running. |
| `TTS FAILED … NoAudioReceived` | Edge TTS overload or throttling. Retry later or switch voice. |
| `ffmpeg, ffprobe not found` | Install ffmpeg; check `which ffmpeg`. |
| `no images/clips in input/…` | Add your own media. `--placeholders` is for tests only. |
| Duration warning > 35 s | Regenerate (35–55 spoken words) or raise `TTS_RATE`. |
| `fetch_latest.sh` refuses | That render used placeholders. Add real visuals and re-render. |
| Actions: `content/scripts/… not found` | Approve locally, commit and push the script first. |

## Roadmap

- [x] **Stage 1 pipeline:** grounded scripts, QA gate, TTS, video, checklist, CI, daily ops
- [x] Topic fact sheets for informational videos · Ramadan 2027 content plan
- [ ] **Stage 1 growth:** 0 → 1,000 followers ([growth plan](docs/growth-plan.md) · [Ramadan 2027](docs/ramadan-2027.md))
- [ ] **Stage 2 (locked):** TikTok Shop Affiliate. Re-verify Malaysian eligibility, add affiliate schema, CSV import, disclosure rules

<sub>Caption font: Poppins Bold © The Poppins Project Authors, SIL Open Font License 1.1 (`assets/fonts/OFL.txt`).</sub>
