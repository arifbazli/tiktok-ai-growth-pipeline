"""Approved script -> voice -> captions -> visuals (option B) -> final.mp4 + checklist.

Visual plan, timed to the voice-over:
- Product: [hook card: AI background (or blurred photo) + REAL product photo] then your photos/clips.
- Topic:   [hook: AI background or title card] then per segment: your media, else AI image, else fact card.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from .checklist import build_checklist
from .images import ai_dir, load_manifest
from .qa import rule_check
from .schemas import FactSheet as Product, Script, check_script_against_product
from .speech import normalize_for_speech
from .tts import (TTSFn, WordCue, cues_to_dicts, edge_tts_synthesize, group_cues, speech_text, to_ass, to_srt)
from .video import (IMAGE_EXT, MediaError, assert_tiktok_spec, concat, fact_card, final_mux, find_visuals,
                    frame_from_clip, hook_card, kenburns, make_placeholders, phone_clip, plan_slots,
                    probe_duration, probe_video, require_tools)

TAIL_S = 0.6          # visual time after the last word
MAX_AUDIO_S = 60.0
MIN_SECTION_S = 1.0


class RenderError(RuntimeError):
    pass


@dataclass
class RenderResult:
    final: Path
    script_json: Path
    checklist: Path
    duration_s: float
    video_info: dict


def load_approved_script(path: Path) -> Script:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return Script.model_validate(data.get("script", data))


def section_bounds(script: Script, words: list[WordCue], total_s: float) -> list[float]:
    """Start times of [hook, seg0..segN] (CTA joins the last segment) + end, from word timings.
    Uses word-count proportions so it tolerates small tokenisation differences in the TTS."""
    texts = [script.hook, *(s.text for s in script.segments), script.cta]
    counts = [len(normalize_for_speech(t).split()) for t in texts]
    total_words, n = sum(counts), len(words)
    starts, cum = [0.0], 0
    for c in counts[:-2]:            # boundaries after hook and after each segment except the last
        cum += c
        idx = min(n - 1, round(cum / total_words * n))
        starts.append(words[idx].start)
    starts.append(total_s)
    # enforce a minimum length per section
    for i in range(1, len(starts) - 1):
        starts[i] = max(starts[i], starts[i - 1] + MIN_SECTION_S)
    if starts[-2] > total_s - MIN_SECTION_S:
        raise RenderError("voice too short for the number of sections")
    return starts


def _still_of(src: Path, work: Path) -> Path:
    return src if src.suffix.lower() in IMAGE_EXT else frame_from_clip(src, work / "hook_frame.png")


def _part(src: Path, out: Path, seconds: float, index: int) -> Path:
    return kenburns(src, out, seconds, index) if src.suffix.lower() in IMAGE_EXT else phone_clip(src, out, seconds)


def render(
    script: Script,
    product: Product,
    *,
    input_root: Path,
    out_root: Path,
    voice: str,
    tts: TTSFn = edge_tts_synthesize,
    placeholders: bool = False,
) -> RenderResult:
    require_tools()
    check_script_against_product(script, product)
    issues = rule_check(script, product)
    if issues:
        raise RenderError("script fails deterministic QA; regenerate it:\n" +
                          "\n".join(f"- [{i.rule}] {i.location}: {i.quote}" for i in issues))

    out = Path(out_root) / product.slug / "release"
    parts_dir = out / "parts"
    if parts_dir.exists():
        shutil.rmtree(parts_dir)
    parts_dir.mkdir(parents=True)

    # 1) voice + timings
    mp3 = out / "voice.mp3"
    words = tts(speech_text(script), voice, mp3)
    audio_s = probe_duration(mp3)
    if audio_s > MAX_AUDIO_S:
        raise RenderError(f"voice is {audio_s:.1f}s (> {MAX_AUDIO_S}s); shorten the script")
    if words[-1].end > audio_s + 0.5:
        raise RenderError(f"word timings ({words[-1].end:.2f}s) exceed audio length ({audio_s:.2f}s)")
    (out / "words.json").write_text(json.dumps(cues_to_dicts(words), ensure_ascii=False, indent=1), "utf-8")

    # 2) captions
    cues = group_cues(words)
    (out / "captions.srt").write_text(to_srt(cues), encoding="utf-8")
    (out / "captions.ass").write_text(to_ass(cues, script.on_screen_keyword), encoding="utf-8")

    # 3) visuals
    total_s = audio_s + TAIL_S
    bounds = section_bounds(script, words, total_s)
    hook_s = bounds[1]
    own = find_visuals(product.slug, Path(input_root))
    used_placeholders = False
    if not own and product.kind == "product":
        if not placeholders:
            raise RenderError(f"no images/clips in {input_root}/images/{product.slug}/ or "
                              f"{input_root}/clips/{product.slug}/ (product videos need your real media; "
                              "--placeholders only for tests)")
        own = make_placeholders(parts_dir / "placeholders", 3)
        used_placeholders = True

    ai = ai_dir(Path(input_root), product.slug)
    manifest = load_manifest(Path(input_root), product.slug)
    ai_hook = ai / "ai_hook.png" if manifest and (ai / "ai_hook.png").exists() else None
    ai_used: list[str] = []
    parts: list[Path] = []

    if product.kind == "product":
        hook_png = hook_card(parts_dir / "hook.png", photo=_still_of(own[0], parts_dir), background=ai_hook)
        if ai_hook:
            ai_used.append(ai_hook.name)
        parts.append(kenburns(hook_png, parts_dir / "00.mp4", hook_s, 0))
        n, slot = plan_slots(len(own), total_s - hook_s)
        for i, src in enumerate(own[:n], start=1):
            parts.append(_part(src, parts_dir / f"{i:02d}.mp4", slot, i))
    else:  # topic
        if ai_hook:
            hook_still = ai_hook
            ai_used.append(ai_hook.name)
        else:
            hook_still = fact_card(parts_dir / "hook.png", text=product.title, label="JUJUR KE TAK?")
        parts.append(kenburns(hook_still, parts_dir / "00.mp4", hook_s, 0))
        own_iter = iter(own)
        for i, seg in enumerate(script.segments):
            seconds = bounds[i + 2] - bounds[i + 1]
            src = next(own_iter, None)
            ai_seg = ai / f"ai_seg_{i:02d}.png"
            if src is None and manifest and ai_seg.exists():
                src = ai_seg
                ai_used.append(ai_seg.name)
            if src is None:
                src = fact_card(parts_dir / f"card_{i:02d}.png", text=seg.text, label=f"TIP {i + 1}")
            parts.append(_part(src, parts_dir / f"{i + 1:02d}.mp4", seconds, i + 1))
    joined = concat(parts, parts_dir / "joined.mp4")

    # 4) final
    final = final_mux(joined, mp3, "captions.ass", out / "final.mp4", total_s, workdir=out)
    info = probe_video(final)
    assert_tiktok_spec(info)

    script_json = out / "script.json"
    script_json.write_text(json.dumps({"facts": product.model_dump(), "script": script.model_dump()},
                                      ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ai_info = None
    (out / "ai_images.json").unlink(missing_ok=True)
    if ai_used and manifest:
        ai_info = {**manifest, "used_in_video": ai_used}
        (out / "ai_images.json").write_text(json.dumps(ai_info, ensure_ascii=False, indent=2) + "\n", "utf-8")
    checklist = out / "post_checklist.md"
    checklist.write_text(build_checklist(script, product, duration_s=info["duration"], n_visuals=len(parts),
                                         used_placeholders=used_placeholders, voice=voice, ai_images=ai_info),
                         encoding="utf-8")
    shutil.rmtree(parts_dir)
    return RenderResult(final, script_json, checklist, info["duration"], info)


__all__ = ["render", "RenderError", "RenderResult", "load_approved_script", "MediaError", "section_bounds"]
