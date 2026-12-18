# tiktok-pipeline

Personal, Malay-first pipeline that turns a **factual** `product.json` into a 1080x1920 TikTok video
with an AI voice and burned captions. **Posting is always manual in the TikTok app.** No auto-posting.

```
products/<slug>.json ──(LLM via local OmniRoute)──> script ──> QA (rules + LLM, max 2 rounds)
   ──> you review ──> approve ──> content/scripts/<slug>.<lang>.json
   ──> edge-tts voice + word timings ──> captions (srt/ass)
   ──> Ken Burns photos / your phone clips ──> final.mp4 + script.json + post_checklist.md
   ──> scripts/fetch_latest.sh ──> your phone ──> TikTok app (manual)
```

Real videos are rendered **locally** (your photos/clips stay off GitHub). GitHub Actions
(`render.yml`, `batch.yml`) renders placeholder/test videos to **draft** Releases.

## Status
| Phase | What | State |
|---|---|---|
| 1 | Growth plan (`docs/growth-plan.md`) | done |
| 2 | Scaffold | done |
| 3 | LLM + QA + tests | done |
| 4 | TTS + video + checklist | done |
| 5 | Actions + Releases | done |
| 6 | Daily ops scripts + tracker | done |
| 7 | Weekly growth loop (`docs/ramadan-2027.md`) | ongoing |
| 8 | Stage 2 (affiliate) | locked until 1,000 followers |

## Setup (Debian/WSL)
```bash
sudo apt-get install -y --no-install-recommends ffmpeg   # or a static ffmpeg in ~/.local/bin
uv sync
cp .env.example .env   # OMNIROUTE_API_KEY, SCRIPT_MODEL, QA_MODEL, POST_DIR
uv run pytest -q
```

## Daily workflow
```bash
scripts/new_product.sh                                   # 1. type in verifiable facts -> products/<slug>.json
scripts/new_topic.sh                                     #    or an informational topic (facts + sources) -> topics/<slug>.json
#   put YOUR photos/clips in input/images/<slug>/ or input/clips/<slug>/ (01_, 02_ ... order)
uv run tiktok-pipeline script products/<slug>.json       # 2. LLM script + QA  (1-4 min on free models)
uv run tiktok-pipeline approve <slug>                    # 3. after reading it -> content/scripts/
uv run tiktok-pipeline render <slug>                     # 4. -> output/<slug>/release/
scripts/fetch_latest.sh                                  # 5. copy to POST_DIR, prints caption
#   6. post manually; tick post_checklist.md (AI label ON, commercial music only, ...)
#   7. next day: add a row to content/tracker.csv
git add products content && git commit -m "content: <slug>" && git push
```
`scripts/fetch_latest.sh release [tag]` downloads from GitHub Releases instead (drafts included).

**Tracker** `content/tracker.csv`: `date,video_id,topic,hook,views,avg_watch_time,completion_pct,follows_gained,notes`
(`avg_watch_time` in seconds, `completion_pct` 0–100, one row per video, fill it in ~24h after posting.)

## CLI
| Command | Output | Exit codes |
|---|---|---|
| `script <product.json>` | `output/<slug>/script.json` (+ `qa_history`) | 1 usage/config · 2 QA failed · 3 LLM failed |
| `approve <slug>` | `content/scripts/<slug>.<lang>.json` | 1 not found |
| `render <slug> [--lang ms] [--placeholders]` | `output/<slug>/release/` | 4 TTS failed · 5 render failed |

## GitHub Actions
```bash
gh workflow run render.yml -f product=products/<slug>.json -f lang=ms -f placeholders=true   # draft by default
gh workflow run batch.yml -f lang=ms -f placeholders=true     # all approved scripts, max 2 in parallel
gh run watch "$(gh run list -L 1 --json databaseId --jq '.[0].databaseId')" --exit-status
gh release list -L 5 && gh release download <tag> -D /tmp/rel
```
No secrets are needed (no LLM in CI). Permissions: `contents: write` only.

## Troubleshooting
| Symptom | Cause / fix |
|---|---|
| `CONFIG ERROR: missing settings in .env` | Fill `OMNIROUTE_API_KEY`, `SCRIPT_MODEL`, `QA_MODEL` in `.env`. |
| `HTTP 401 invalid_api_key` | OmniRoute key wrong/rotated. Copy a new one from OmniRoute Dashboard → Endpoints. |
| `HTTP 410 ... model_shutdown` | That model was retired upstream. List working ones: `curl -s -H "Authorization: Bearer $KEY" localhost:20128/v1/models` and test before switching. |
| `model_cooldown` / 429, slow runs | Free-tier rate limit; the client waits and retries. Try later or pick another `:free` model. |
| `empty content (reasoning model...)` | Reasoning model spent its budget thinking. Use a `-low`/non-thinking variant (e.g. `glm-5.3:free-low`). |
| `GENERATION FAILED ... after 3 attempts` | Model can't produce valid JSON for the schema; errors per attempt are printed. Try again or change `SCRIPT_MODEL`. |
| `QA FAILED ... qa_report.json` | Two QA rounds failed; nothing is rendered. Read the issues; usually the facts are too thin — add real facts to the product JSON. |
| Connection refused on `localhost:20128` | OmniRoute isn't running. Start it the way you installed it, then retry. |
| `TTS FAILED: ... NoAudioReceived / ConnectionClosedBeforeAudio` | Microsoft service dropped the request (overload or IP throttling). Wait a few minutes, or try the other voice (`TTS_VOICE_MS=ms-MY-OsmanNeural`). |
| `ffmpeg, ffprobe not found` | Install ffmpeg (see Setup); check `which ffmpeg`. |
| `no images/clips in input/images/<slug>/` | Add your own photos/clips. `--placeholders` is for tests only (checklist says DO NOT POST). |
| `script fails deterministic QA` on render | The approved script was edited or rules changed; regenerate with `script`. |
| Captions show boxes / wrong font | `assets/fonts/Poppins-Bold.ttf` missing; restore it from git. |
| Duration warning (> 35s) | Script too long; regenerate (limit is 35–55 spoken words) or set `TTS_RATE=+15%`. |
| `fetch_latest.sh` refuses: PLACEHOLDER | The render used generated images; add real visuals and re-render. |
| Actions: `content/scripts/<slug>.<lang>.json not found` | Approve locally, commit and push the script first. |

## Rules (non-negotiable)
- No secrets / tracking links in git (`.env` is gitignored; `gh secret set` if ever needed).
- Scripts use ONLY facts in the product JSON; every segment cites its fact ids (`refs`).
- QA blocks health claims, guarantees, fake testimonials, unverifiable superlatives, competitor bashing,
  prices/numbers not in the facts, fake urgency.
- Label AI content in TikTok; music only from the Commercial Music Library; only images/clips you own or licensed.
- No fake followers, bots, follow/unfollow or engagement tricks.

Fonts: `assets/fonts/Poppins-Bold.ttf` — SIL Open Font License 1.1 (`assets/fonts/OFL.txt`).
