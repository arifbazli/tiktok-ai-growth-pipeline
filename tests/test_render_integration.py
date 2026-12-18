"""End-to-end render with ffmpeg placeholder images and a fake TTS (no network)."""

import shutil
import subprocess

import pytest

from tiktok_pipeline.render import RenderError, render
from tiktok_pipeline.schemas import Script
from tiktok_pipeline.tts import WordCue
from tiktok_pipeline.video import make_placeholders, probe_video

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def fake_tts(text, voice, mp3_path):
    words = text.split()
    dur = len(words) * 0.35 + 0.3
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency=440:duration={dur}",
                    "-c:a", "libmp3lame", "-b:a", "64k", str(mp3_path)], check=True)
    return [WordCue(w, 0.1 + i * 0.35, 0.1 + i * 0.35 + 0.3) for i, w in enumerate(words)]


def test_render_with_placeholder_images(product, script_dict, tmp_path):
    make_placeholders(tmp_path / "input/images" / product.slug, 3)
    res = render(Script.model_validate(script_dict), product, input_root=tmp_path / "input",
                 out_root=tmp_path / "out", voice="fake", tts=fake_tts)
    info = probe_video(res.final)
    assert (info["width"], info["height"], info["codec"], info["pix_fmt"], info["fps"]) == \
        (1080, 1920, "h264", "yuv420p", "25/1")
    assert info["has_audio"] and 15 < info["duration"] < 35
    rel = tmp_path / "out" / product.slug / "release"
    assert {p.name for p in rel.iterdir()} >= {"final.mp4", "script.json", "post_checklist.md",
                                                "voice.mp3", "captions.srt", "captions.ass"}
    assert not (rel / "parts").exists()
    assert "PLACEHOLDER" not in res.checklist.read_text()  # images existed in input/


def test_placeholders_flag_marks_checklist(product, script_dict, tmp_path):
    res = render(Script.model_validate(script_dict), product, input_root=tmp_path / "empty",
                 out_root=tmp_path / "out", voice="fake", tts=fake_tts, placeholders=True)
    assert "do NOT post" in res.checklist.read_text()


def test_no_visuals_fails_clearly(product, script_dict, tmp_path):
    with pytest.raises(RenderError, match="no images/clips"):
        render(Script.model_validate(script_dict), product, input_root=tmp_path / "empty",
               out_root=tmp_path / "out", voice="fake", tts=fake_tts)


def test_render_refuses_script_failing_rules(product, script_dict, tmp_path):
    script_dict["hook"] = "Rak rempah ni dijamin terbaik, RM39.90!"
    with pytest.raises(RenderError, match="deterministic QA"):
        render(Script.model_validate(script_dict), product, input_root=tmp_path, out_root=tmp_path,
               voice="fake", tts=fake_tts)
