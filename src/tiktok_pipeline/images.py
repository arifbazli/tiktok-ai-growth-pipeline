"""AI background images via an OpenAI-compatible /images/generations endpoint (OmniRoute).

Rules (Stage 1, option B):
- Product videos: ONE AI background behind the hook; the real product photo is composited on top.
- Topic videos: AI backgrounds for the hook and segments; fact cards fill any gaps.
- Never an AI image of the product. Prompts are checked by qa.visual_check before generation.
- Models whose terms forbid production use are "evaluation-only": allowed for tests, never for posting.
"""

from __future__ import annotations

import base64
import json
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import httpx

from .qa import visual_check
from .schemas import FactSheet, Script

ImageFn = Callable[[str, str, str], bytes]  # (prompt, model, size) -> image bytes

STYLE = ("photorealistic, natural soft light, vertical composition, shallow depth of field, "
         "no people, no hands, no text, no logos, no watermark")

# Verified 18 Dec 2026. Matching is by substring of the model id (lower-case).
EVAL_ONLY: list[tuple[str, str]] = [
    ("nvidia/", "NVIDIA API Trial Terms §1.2/§1.4: internal testing and evaluation only, not production"),
    ("flux.1-dev", "FLUX.1-dev licence is non-commercial"),
    ("aihorde/", "AI Horde usage rights for generated images not verified"),
]
RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_TRIES = 3


class ImageError(RuntimeError):
    pass


def eval_only_reason(model: str) -> str | None:
    m = model.lower()
    return next((reason for key, reason in EVAL_ONLY if key in m), None)


def _looks_like_image(data: bytes) -> bool:
    return data[:8] == b"\x89PNG\r\n\x1a\n" or data[:3] == b"\xff\xd8\xff" or data[:4] == b"RIFF"


def make_image_fn(base_url: str, api_key: str, *, transport: httpx.BaseTransport | None = None,
                  sleep: Callable[[float], None] = time.sleep, timeout_s: float = 180.0) -> ImageFn:
    client = httpx.Client(timeout=timeout_s, transport=transport, follow_redirects=True)
    url = f"{base_url.rstrip('/')}/images/generations"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    def generate(prompt: str, model: str, size: str) -> bytes:
        last = ""
        for attempt in range(MAX_TRIES):
            try:
                r = client.post(url, headers=headers, json={"model": model, "prompt": prompt, "size": size, "n": 1})
            except httpx.TransportError as e:
                last = f"transport error: {e!r}"
            else:
                if r.status_code == 200:
                    try:
                        item = r.json()["data"][0]
                    except (ValueError, KeyError, IndexError, TypeError) as e:
                        raise ImageError(f"{model}: unexpected response {r.text[:300]}") from e
                    if item.get("b64_json"):
                        data = base64.b64decode(item["b64_json"])
                    elif item.get("url"):
                        data = client.get(item["url"]).content
                    else:
                        raise ImageError(f"{model}: response has neither b64_json nor url")
                    if not _looks_like_image(data):
                        raise ImageError(f"{model}: returned data is not a PNG/JPEG/WEBP image")
                    return data
                last = f"HTTP {r.status_code}: {r.text[:300]}"
                if r.status_code not in RETRY_STATUS:
                    raise ImageError(f"{model}: {last}")
            if attempt < MAX_TRIES - 1:
                sleep(min(5.0 * 2 ** attempt, 30.0))
        raise ImageError(f"{model}: gave up after {MAX_TRIES} tries; last error {last}")

    return generate


def ai_dir(input_root: Path, slug: str) -> Path:
    """AI images live in a subfolder so they are never mistaken for your own media."""
    return Path(input_root) / "images" / slug / "ai"


def generate_for_script(script: Script, facts: FactSheet, *, out_dir: Path, image_fn: ImageFn, model: str,
                        size: str = "768x1344", allow_eval: bool = False) -> dict:
    reason = eval_only_reason(model)
    if reason and not allow_eval:
        raise ImageError(f"{model} is not allowed for videos you post ({reason}). "
                         "Set IMAGE_MODEL to a production-licensed model, or use --allow-eval for internal tests.")
    issues = visual_check(script, facts)
    if issues:
        raise ImageError("image prompts fail QA; regenerate the script:\n" +
                         "\n".join(f"- {i.location}: {i.quote} ({i.reason})" for i in issues))
    jobs = [("ai_hook.png", script.hook_visual)]
    if facts.kind == "topic":
        jobs += [(f"ai_seg_{i:02d}.png", s.visual) for i, s in enumerate(script.segments)]
    jobs = [(name, prompt) for name, prompt in jobs if prompt]
    if not jobs:
        raise ImageError("script has no hook_visual / visual prompts; regenerate it with the current prompts")

    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("ai_*.png"):
        old.unlink()
    images = []
    for name, prompt in jobs:
        data = image_fn(f"{prompt}. {STYLE}", model, size)
        (out_dir / name).write_bytes(data)
        images.append({"file": name, "prompt": prompt})
    manifest = {
        "model": model, "size": size, "eval_only": bool(reason), "eval_reason": reason,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "slug": facts.slug, "kind": facts.kind, "images": images,
        "rule": "AI images are backgrounds only; the product is never AI-generated.",
    }
    (out_dir / "ai_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", "utf-8")
    return manifest


def load_manifest(input_root: Path, slug: str) -> dict | None:
    p = ai_dir(input_root, slug) / "ai_manifest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
