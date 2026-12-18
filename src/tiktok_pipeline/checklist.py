"""post_checklist.md: everything to tick before posting manually in the TikTok app."""

from __future__ import annotations

from .schemas import FactSheet as Product, Script


def build_checklist(script: Script, product: Product, *, duration_s: float, n_visuals: int,
                    used_placeholders: bool, voice: str, ai_images: dict | None = None) -> str:
    caption_block = script.caption.strip() + "\n\n" + " ".join(script.hashtags)
    warn = []
    if used_placeholders:
        warn.append("> ⚠️ **Rendered with PLACEHOLDER images — do NOT post this video.** "
                    "Add your own photos/clips to `input/images/<slug>/` or `input/clips/<slug>/` and re-render.")
    if ai_images and ai_images.get("eval_only"):
        warn.append(f"> ⚠️ **AI images from `{ai_images['model']}` are evaluation-only "
                    f"({ai_images.get('eval_reason')}) — do NOT post this video.** "
                    "Set IMAGE_MODEL to a production-licensed model, run `images` again and re-render.")
    if not 15 <= duration_s <= 35:
        warn.append(f"> ⚠️ Duration {duration_s:.1f}s is outside the 15–35s target.")
    if n_visuals < 3:
        warn.append(f"> ⚠️ Only {n_visuals} visual(s). 4–8 shots (ideally real phone clips) hold attention better.")
    warnings = ("\n".join(warn) + "\n\n") if warn else ""
    ai_lines = ""
    if ai_images:
        ai_lines = (f"- [ ] **AI-generated images used** ({', '.join(ai_images.get('used_in_video', []))}, "
                    f"model `{ai_images['model']}`): AI-generated content label ON.\n"
                    "- [ ] No AI image shows the product; the product appears only in your real photo/clip.\n")
    price_line = (f"- [ ] Price said (RM{product.price:.2f}) is still the current price; if not, regenerate.\n"
                  if product.price is not None else
                  "- [ ] No price or product claim is said (topic video); every tip matches its source.\n")

    return f"""# Post checklist — {product.name}

{warnings}**Video:** `final.mp4` · {duration_s:.1f}s · 1080x1920 · voice `{voice}` (AI-generated)
**Language:** {script.lang} · **Keyword on screen (first 3s):** {script.on_screen_keyword}

## Caption (copy-paste)
```
{caption_block}
```

## Before you tap Post
- [ ] Watched the whole video once: audio, captions and visuals match the facts.
- [ ] **AI-generated content label ON** in the post settings (the voice-over is synthetic).
      Confirm where the setting is in your current app version.
{ai_lines}- [ ] Caption pasted exactly; line 1 contains the search keyword; 3–5 hashtags.
- [ ] Music (optional): only from TikTok's **Commercial Music Library**, low volume under the voice.
- [ ] Every image/clip is **mine or licensed** (no seller/marketplace photos without permission).
- [ ] Every spoken claim is in `script.json` and traceable to the facts (`refs`).
{price_line}- [ ] **Disclosure:** no affiliate link in Stage 1. If the product was gifted or you were paid,
      turn on TikTok's content disclosure / branded content setting before posting.
- [ ] No follow-for-follow, no engagement bait in caption or comments.
- [ ] Cover frame shows the keyword text.

## After posting
- [ ] Reply to every comment in the first 60 minutes (facts only; say "saya tak pasti" if unknown).
- [ ] Next day: log views, avg watch time, completion %, follows gained in `content/tracker.csv`.
"""
