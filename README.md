# tiktok-pipeline

Personal pipeline that turns a factual `product.json` into a 1080x1920 TikTok video
(Malay-first). **Posting is always manual in the TikTok app.**

```
products/*.json -> script (LLM via OmniRoute, local) -> QA -> human review
  -> content/scripts/*.json (committed) -> edge-tts -> Ken Burns + captions
  -> final.mp4 -> GitHub Release (final.mp4, script.json, post_checklist.md)
```

## Status
| Phase | What | State |
|---|---|---|
| 1 | Growth plan (`docs/growth-plan.md`) | done |
| 2 | Scaffold | done |
| 3 | LLM + QA + tests | todo |
| 4 | TTS + video + checklist | todo |
| 5 | Actions + Releases | todo |
| 6 | Daily ops scripts + tracker | todo |

## Setup (Debian/WSL)
```bash
sudo apt-get install -y --no-install-recommends ffmpeg
uv sync
cp .env.example .env   # fill OMNIROUTE_API_KEY, SCRIPT_MODEL, QA_MODEL
```

## Layout
- `src/tiktok_pipeline/` code (plain functions)
- `prompts/` LLM prompts · `products/` product facts JSON · `content/` approved scripts + tracker
- `input/images/` local images (gitignored unless owned/licensed) · `output/` renders (gitignored)
- `tests/` · `scripts/` · `.github/workflows/` · `.devcontainer/` · `docs/`

## Rules
- No secrets / tracking links in git. Use `.env` (gitignored) or `gh secret set`.
- Scripts use ONLY facts in the product JSON. QA blocks invented claims.
- Label AI content in TikTok; use only the Commercial Music Library and rights-cleared images.

## Usage / Troubleshooting
_Filled in Phases 3–6._
