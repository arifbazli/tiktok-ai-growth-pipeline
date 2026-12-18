import base64
import json

import httpx
import pytest

from conftest import VALID_SCRIPT
from test_topic import SCRIPT as TOPIC_SCRIPT, TOPIC
from tiktok_pipeline.images import (ImageError, eval_only_reason, generate_for_script, load_manifest,
                                    make_image_fn)
from tiktok_pipeline.qa import visual_check
from tiktok_pipeline.schemas import Script, Topic, check_script_against_product

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def fake_image_fn(calls):
    def fn(prompt, model, size):
        calls.append((prompt, model, size))
        return PNG
    return fn


def product_script(**kw):
    return Script.model_validate({**VALID_SCRIPT, "hook_visual": "tidy small apartment kitchen counter, warm light",
                                  **kw})


# ---- schema / QA rules for image prompts ----

def test_product_segment_visual_rejected(product):
    d = json.loads(json.dumps(VALID_SCRIPT))
    d["segments"][0]["visual"] = "kitchen shelf"
    with pytest.raises(ValueError, match="only use hook_visual"):
        check_script_against_product(Script.model_validate(d), product)


@pytest.mark.parametrize("prompt,quote", [
    ("smiling woman in a kitchen", "woman"),
    ("kitchen counter with a big logo", "logo"),
    ("shelf with handwritten text labels", "text"),
    ("rotating rempah rack on a counter", "rempah"),     # product name token
    ("product on a marble counter", "product"),
])
def test_visual_violations(product, prompt, quote):
    issues = visual_check(product_script(hook_visual=prompt), product)
    assert any(i.rule == "visual_violation" and quote in i.quote.lower() for i in issues), issues


def test_clean_hook_visual_passes(product):
    assert visual_check(product_script(), product) == []


@pytest.mark.parametrize("prompt", [
    "open fridge with tidy shelves, soft light, no people",
    "kitchen counter at dawn without text or logos",
    "dapur kecil yang kemas, tanpa orang",
])
def test_negated_terms_are_allowed(product, prompt):
    assert visual_check(product_script(hook_visual=prompt), product) == []


def test_negation_does_not_hide_later_violation(product):
    issues = visual_check(product_script(hook_visual="no people, a big logo on the wall"), product)
    assert [i.quote for i in issues] == ["logo"]


# ---- eval-only guard ----

@pytest.mark.parametrize("model,blocked", [
    ("nvidia/black-forest-labs/flux.2-klein-4b", True),
    ("huggingface/black-forest-labs/FLUX.1-dev", True),
    ("aihorde/AlbedoBase XL", True),
    ("cloudflare/@cf/black-forest-labs/flux-1-schnell", False),
])
def test_eval_only_reason(model, blocked):
    assert bool(eval_only_reason(model)) is blocked


def test_eval_model_refused_without_flag(product, tmp_path):
    with pytest.raises(ImageError, match="not allowed for videos you post"):
        generate_for_script(product_script(), product, out_dir=tmp_path, image_fn=fake_image_fn([]),
                            model="nvidia/black-forest-labs/flux.2-klein-4b")


# ---- generation ----

def test_product_generates_only_hook_image(product, tmp_path):
    calls = []
    m = generate_for_script(product_script(), product, out_dir=tmp_path, image_fn=fake_image_fn(calls),
                            model="cf/flux-1-schnell")
    assert [i["file"] for i in m["images"]] == ["ai_hook.png"] and len(calls) == 1
    assert "no people" in calls[0][0] and calls[0][2] == "768x1344"
    assert (tmp_path / "ai_hook.png").read_bytes() == PNG and not m["eval_only"]
    assert json.loads((tmp_path / "ai_manifest.json").read_text())["model"] == "cf/flux-1-schnell"


def test_topic_generates_hook_and_segment_images(tmp_path):
    d = json.loads(json.dumps(TOPIC_SCRIPT))
    d["hook_visual"] = "organised open fridge shelves, soft light"
    d["segments"][0]["visual"] = "glass containers in neat rows inside a fridge"
    d["segments"][2]["visual"] = "empty kitchen counter at dawn"
    calls = []
    m = generate_for_script(Script.model_validate(d), Topic.model_validate(TOPIC), out_dir=tmp_path,
                            image_fn=fake_image_fn(calls), model="nvidia/x", allow_eval=True)
    assert [i["file"] for i in m["images"]] == ["ai_hook.png", "ai_seg_00.png", "ai_seg_02.png"]
    assert m["eval_only"] is True and "NVIDIA" in m["eval_reason"]


def test_bad_prompt_blocks_generation(product, tmp_path):
    with pytest.raises(ImageError, match="fail QA"):
        generate_for_script(product_script(hook_visual="woman holding the product"), product, out_dir=tmp_path,
                            image_fn=fake_image_fn([]), model="cf/x")


def test_no_prompts_is_error(product, tmp_path):
    with pytest.raises(ImageError, match="no hook_visual"):
        generate_for_script(Script.model_validate(VALID_SCRIPT), product, out_dir=tmp_path,
                            image_fn=fake_image_fn([]), model="cf/x")


def test_load_manifest(tmp_path, product):
    out = tmp_path / "images" / product.slug / "ai"
    generate_for_script(product_script(), product, out_dir=out, image_fn=fake_image_fn([]), model="cf/x")
    assert load_manifest(tmp_path, product.slug)["images"][0]["file"] == "ai_hook.png"


# ---- HTTP client ----

def _client(handler):
    sleeps = []
    return make_image_fn("http://x/v1", "k", transport=httpx.MockTransport(handler), sleep=sleeps.append), sleeps


def test_http_b64():
    fn, _ = _client(lambda r: httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(PNG).decode()}]}))
    assert fn("p", "m", "768x1344") == PNG


def test_http_url_download_and_retry():
    replies = [httpx.Response(429, text="slow down"),
               httpx.Response(200, json={"data": [{"url": "http://cdn/img.png"}]})]

    def handler(req):
        if req.url.host == "cdn":
            return httpx.Response(200, content=PNG)
        assert req.url.path == "/v1/images/generations"
        return replies.pop(0)

    fn, sleeps = _client(handler)
    assert fn("p", "m", "s") == PNG and len(sleeps) == 1


def test_http_shutdown_fails_fast():
    fn, sleeps = _client(lambda r: httpx.Response(410, json={"error": {"code": "model_shutdown"}}))
    with pytest.raises(ImageError, match="410"):
        fn("p", "m", "s")
    assert sleeps == []


def test_http_rejects_non_image():
    fn, _ = _client(lambda r: httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(b"hello").decode()}]}))
    with pytest.raises(ImageError, match="not a PNG"):
        fn("p", "m", "s")
