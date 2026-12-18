"""Approved script -> voice -> captions -> Ken Burns/phone clips -> final.mp4 + checklist."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from .checklist import build_checklist
from .qa import rule_check
from .schemas import FactSheet as Product, Script, check_script_against_product
from .tts import (TTSFn, cues_to_dicts, edge_tts_synthesize, group_cues, speech_text, to_ass, to_srt)
from .video import (IMAGE_EXT, MediaError, assert_tiktok_spec, concat, final_mux, find_visuals, kenburns,
                    make_placeholders, phone_clip, plan_slots, probe_duration, probe_video, require_tools)

TAIL_S = 0.6          # visual time after the last word
MAX_AUDIO_S = 60.0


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
    # Safety gate: never render a script that doesn't match its product or trips deterministic QA.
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
    visuals = find_visuals(product.slug, Path(input_root))
    if not visuals:
        if not placeholders:
            raise RenderError(f"no images/clips in {input_root}/images/{product.slug}/ or "
                              f"{input_root}/clips/{product.slug}/ (use --placeholders only for tests)")
        visuals = make_placeholders(parts_dir / "placeholders", 3)
    total_s = audio_s + TAIL_S
    n, slot = plan_slots(len(visuals), total_s)
    parts = []
    for i, src in enumerate(visuals[:n]):
        part = parts_dir / f"{i:02d}.mp4"
        if src.suffix.lower() in IMAGE_EXT:
            kenburns(src, part, slot, i)
        else:
            phone_clip(src, part, slot)
        parts.append(part)
    joined = concat(parts, parts_dir / "joined.mp4")

    # 4) final
    final = final_mux(joined, mp3, "captions.ass", out / "final.mp4", total_s, workdir=out)
    info = probe_video(final)
    assert_tiktok_spec(info)

    script_json = out / "script.json"
    script_json.write_text(json.dumps({"product": product.model_dump(), "script": script.model_dump()},
                                      ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checklist = out / "post_checklist.md"
    checklist.write_text(build_checklist(script, product, duration_s=info["duration"], n_visuals=n,
                                         used_placeholders=placeholders and not find_visuals(
                                             product.slug, Path(input_root)), voice=voice), encoding="utf-8")
    shutil.rmtree(parts_dir)
    return RenderResult(final, script_json, checklist, info["duration"], info)


__all__ = ["render", "RenderError", "RenderResult", "load_approved_script", "MediaError"]
