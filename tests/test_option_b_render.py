"""Option B renders with ffmpeg: product hook card over AI background, topic fact cards / AI images."""

import json
import shutil
import subprocess

import pytest

from conftest import VALID_SCRIPT
from test_render_integration import fake_tts
from test_topic import SCRIPT as TOPIC_SCRIPT, TOPIC
from tiktok_pipeline.images import generate_for_script
from tiktok_pipeline.render import render, section_bounds
from tiktok_pipeline.schemas import Script, Topic
from tiktok_pipeline.tts import WordCue
from tiktok_pipeline.video import fact_card, hook_card, make_placeholders, probe_video

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def png_image_fn(tmp_path):
    """Fake AI provider: returns a real PNG made by ffmpeg."""
    src = tmp_path / "fake_ai.png"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "gradients=s=768x1344:n=3",
                    "-frames:v", "1", str(src)], check=True)
    data = src.read_bytes()
    return lambda prompt, model, size: data


def test_section_bounds_follow_word_counts():
    s = Script.model_validate(VALID_SCRIPT)
    words = [WordCue(f"w{i}", i * 0.4, i * 0.4 + 0.3) for i in range(55)]
    b = section_bounds(s, words, 23.0)
    assert len(b) == len(s.segments) + 2 and b[0] == 0 and b[-1] == 23.0
    assert all(b2 - b1 >= 1.0 for b1, b2 in zip(b, b[1:]))


@needs_ffmpeg
def test_cards_are_full_frame(tmp_path):
    ph = make_placeholders(tmp_path, 1)[0]
    for p in [hook_card(tmp_path / "h.png", photo=ph, background=None),
              fact_card(tmp_path / "f.png", text="Label setiap bekas dengan nama isi.", label="TIP 1")]:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0",
                              str(p)], capture_output=True, text=True).stdout.strip()
        assert out == "1080,1920"


@needs_ffmpeg
def test_product_with_ai_hook_background(product, tmp_path):
    inp = tmp_path / "input"
    make_placeholders(inp / "images" / product.slug, 2)
    script = Script.model_validate({**VALID_SCRIPT, "hook_visual": "tidy small kitchen counter, warm light"})
    generate_for_script(script, product, out_dir=inp / "images" / product.slug / "ai",
                        image_fn=png_image_fn(tmp_path), model="cf/flux-1-schnell")
    res = render(script, product, input_root=inp, out_root=tmp_path / "out", voice="fake", tts=fake_tts)
    info = probe_video(res.final)
    assert (info["width"], info["height"], info["fps"]) == (1080, 1920, "25/1")
    md = res.checklist.read_text()
    assert "AI-generated images used" in md and "No AI image shows the product" in md and "do NOT post" not in md
    used = json.loads((res.final.parent / "ai_images.json").read_text())["used_in_video"]
    assert used == ["ai_hook.png"]


@needs_ffmpeg
def test_product_without_ai_uses_blur_fill(product, tmp_path):
    inp = tmp_path / "input"
    make_placeholders(inp / "images" / product.slug, 2)
    res = render(Script.model_validate(VALID_SCRIPT), product, input_root=inp, out_root=tmp_path / "out",
                 voice="fake", tts=fake_tts)
    assert "AI-generated images used" not in res.checklist.read_text()
    assert not (res.final.parent / "ai_images.json").exists()


@needs_ffmpeg
def test_topic_with_no_media_uses_fact_cards(tmp_path):
    res = render(Script.model_validate(TOPIC_SCRIPT), Topic.model_validate(TOPIC), input_root=tmp_path / "in",
                 out_root=tmp_path / "out", voice="fake", tts=fake_tts)
    assert probe_video(res.final)["height"] == 1920
    assert "No price or product claim" in res.checklist.read_text()


@needs_ffmpeg
def test_topic_eval_only_images_marked_do_not_post(tmp_path):
    d = json.loads(json.dumps(TOPIC_SCRIPT))
    d["hook_visual"] = "organised open fridge shelves, soft light"
    d["segments"][1]["visual"] = "glass containers in neat rows"
    script, topic = Script.model_validate(d), Topic.model_validate(TOPIC)
    inp = tmp_path / "in"
    generate_for_script(script, topic, out_dir=inp / "images" / topic.slug / "ai", image_fn=png_image_fn(tmp_path),
                        model="nvidia/black-forest-labs/flux.2-klein-4b", allow_eval=True)
    res = render(script, topic, input_root=inp, out_root=tmp_path / "out", voice="fake", tts=fake_tts)
    md = res.checklist.read_text()
    assert "evaluation-only" in md and "do NOT post" in md
    used = json.loads((res.final.parent / "ai_images.json").read_text())["used_in_video"]
    assert used == ["ai_hook.png", "ai_seg_01.png"]


@needs_ffmpeg
def test_jpeg_full_range_input_still_yuv420p(product, tmp_path):
    """AI providers often return full-range JPEGs (yuvj420p); output must stay yuv420p."""
    inp = tmp_path / "input" / "images" / product.slug
    inp.mkdir(parents=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=900x1200", "-frames:v", "1",
                    "-pix_fmt", "yuvj420p", str(inp / "01_photo.jpg")], check=True)
    res = render(Script.model_validate(VALID_SCRIPT), product, input_root=tmp_path / "input",
                 out_root=tmp_path / "out", voice="fake", tts=fake_tts)
    assert probe_video(res.final)["pix_fmt"] == "yuv420p"
