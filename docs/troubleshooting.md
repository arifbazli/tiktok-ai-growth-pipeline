# Troubleshooting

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

| Captions show boxes / wrong font | `assets/fonts/Poppins-Bold.ttf` missing; restore it from git. |
| Script copies the hook template word for word | Fine to post; or tune `prompts/script.md` in the weekly review. |

| `IMAGES FAILED: ... not allowed for videos you post` | `IMAGE_MODEL` is evaluation-only (NVIDIA trial, FLUX.1-dev, AI Horde). Use a production-licensed model; `--allow-eval` only for tests (video is marked DO NOT POST). |
| `IMAGES FAILED: image prompts fail QA` | `hook_visual`/`visual` mentions people, text, logos or the product. Regenerate the script. |
| `IMAGES FAILED: no hook_visual` | Script was made before option B. Run `script` again, then `approve`. |
| `CONFIG ERROR: missing ... IMAGE_MODEL` | Set `IMAGE_MODEL` in `.env` (see `.env.example`). Without it, hooks use a blurred copy of your photo instead. |

## Exit codes
`1` usage/config · `2` QA failed (see `output/<slug>/qa_report.json`) · `3` LLM failed · `4` TTS failed · `5` render failed · `6` AI images failed

## GitHub Actions
```bash
gh workflow run render.yml -f product=products/<slug>.json -f lang=ms -f placeholders=true
gh workflow run batch.yml  -f lang=ms -f placeholders=true    # all approved scripts, max-parallel 2
gh run watch "$(gh run list -L 1 --json databaseId --jq '.[0].databaseId')" --exit-status
gh release list -L 5 && gh release download <tag> -D /tmp/rel
```
Releases are drafts by default. Placeholder renders are titled `[PLACEHOLDER - DO NOT POST]`.
