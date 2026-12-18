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
| 3 | LLM + QA + tests | done |
| 4 | TTS + video + checklist | done |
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

## Usage
```bash
uv run tiktok-pipeline script products/<slug>.json   # LLM script + QA -> output/<slug>/script.json
uv run tiktok-pipeline approve <slug>                # -> content/scripts/<slug>.<lang>.json (commit)
# put your own photos/clips in input/images/<slug>/ or input/clips/<slug>/ (01_, 02_ ... order)
uv run tiktok-pipeline render <slug>                 # -> output/<slug>/release/{final.mp4,script.json,post_checklist.md}
uv run pytest -q                                     # RUN_NETWORK_TESTS=1 for live edge-tts
```
Exit codes: 1 usage/config · 2 QA failed (see qa_report.json) · 3 LLM failed · 4 TTS failed · 5 render failed.

Fonts: `assets/fonts/Poppins-Bold.ttf` (SIL OFL 1.1, see `assets/fonts/OFL.txt`) is used for burned captions.

## Troubleshooting
_Filled in Phase 6._
