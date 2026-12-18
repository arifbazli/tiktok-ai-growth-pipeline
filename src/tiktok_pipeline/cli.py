"""CLI: `uv run tiktok-pipeline script products/x.json` then `... approve <slug>`."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from pydantic import ValidationError

from .config import ROOT, ConfigError, load_image_settings, load_settings, tts_voice
from .llm import LLMError, make_chat
from .pipeline import QAFailed, generate_and_qa, load_product
from .script import GenerationError

EXIT_OK, EXIT_USAGE, EXIT_QA, EXIT_GEN, EXIT_TTS, EXIT_RENDER, EXIT_IMAGES = 0, 1, 2, 3, 4, 5, 6


def cmd_script(args: argparse.Namespace) -> int:
    try:
        product = load_product(Path(args.product))
    except (OSError, ValueError) as e:
        print(f"ERROR: invalid product file {args.product}:\n{e}", file=sys.stderr)
        return EXIT_USAGE
    try:
        settings = load_settings()
        chat = make_chat(settings)
        path = generate_and_qa(product, chat, settings.script_model, settings.qa_model, Path(args.out))
    except ConfigError as e:
        print(f"CONFIG ERROR: {e}", file=sys.stderr)
        return EXIT_USAGE
    except QAFailed as e:
        print(f"QA FAILED: {e}", file=sys.stderr)
        return EXIT_QA
    except (GenerationError, LLMError) as e:
        print(f"GENERATION FAILED: {e}", file=sys.stderr)
        return EXIT_GEN
    script = json.loads(path.read_text(encoding="utf-8"))["script"]
    print(f"OK: {path}\n")
    print(f"HOOK: {script['hook']}")
    for s in script["segments"]:
        print(f"  - {s['text']}  {s['refs']}")
    print(f"CTA: {script['cta']}\nCAPTION: {script['caption']}\nTAGS: {' '.join(script['hashtags'])}")
    print(f"\nReview it, then: uv run tiktok-pipeline approve {product.slug}")
    return EXIT_OK


def cmd_approve(args: argparse.Namespace) -> int:
    src = Path(args.out) / args.slug / "script.json"
    if not src.exists():
        print(f"ERROR: {src} not found (did QA pass?)", file=sys.stderr)
        return EXIT_USAGE
    lang = json.loads(src.read_text(encoding="utf-8"))["script"]["lang"]
    dst = ROOT / "content" / "scripts" / f"{args.slug}.{lang}.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    print(f"APPROVED: {dst.relative_to(ROOT)}  (commit it to render in Actions)")
    return EXIT_OK


def cmd_render(args: argparse.Namespace) -> int:
    from .render import MediaError, RenderError, load_approved_script, render
    from .tts import TTSError

    product_path = Path(args.product or _facts_path(args.slug))
    script_path = Path(args.script or ROOT / "content" / "scripts" / f"{args.slug}.{args.lang}.json")
    try:
        product = load_product(product_path)
        script = load_approved_script(script_path)
    except (OSError, ValidationError, ValueError) as e:
        print(f"ERROR: cannot load inputs ({product_path}, {script_path}):\n{e}", file=sys.stderr)
        return EXIT_USAGE
    if product.slug != args.slug:
        print(f"ERROR: product slug '{product.slug}' != '{args.slug}'", file=sys.stderr)
        return EXIT_USAGE
    try:
        res = render(script, product, input_root=Path(args.input), out_root=Path(args.out),
                     voice=tts_voice(script.lang), placeholders=args.placeholders)
    except TTSError as e:
        print(f"TTS FAILED: {e}", file=sys.stderr)
        return EXIT_TTS
    except (MediaError, RenderError, ConfigError, ValueError) as e:
        print(f"RENDER FAILED: {e}", file=sys.stderr)
        return EXIT_RENDER
    print(f"OK: {res.final} ({res.duration_s:.1f}s, {res.video_info['width']}x{res.video_info['height']})")
    print(f"     {res.script_json}\n     {res.checklist}")
    return EXIT_OK


def _facts_path(slug: str) -> Path:
    default = ROOT / "products" / f"{slug}.json"
    if not default.exists() and (ROOT / "topics" / f"{slug}.json").exists():
        default = ROOT / "topics" / f"{slug}.json"
    return default


def cmd_images(args: argparse.Namespace) -> int:
    from .images import ImageError, ai_dir, generate_for_script, make_image_fn
    from .render import load_approved_script

    facts_path = Path(args.product or _facts_path(args.slug))
    script_path = Path(args.script or ROOT / "content" / "scripts" / f"{args.slug}.{args.lang}.json")
    try:
        facts = load_product(facts_path)
        script = load_approved_script(script_path)
        cfg = load_image_settings()
        manifest = generate_for_script(script, facts, out_dir=ai_dir(Path(args.input), facts.slug),
                                       image_fn=make_image_fn(cfg.base_url, cfg.api_key), model=cfg.model,
                                       size=cfg.size, allow_eval=args.allow_eval)
    except (OSError, ValueError) as e:
        print(f"ERROR: cannot load inputs ({facts_path}, {script_path}):\n{e}", file=sys.stderr)
        return EXIT_USAGE
    except ConfigError as e:
        print(f"CONFIG ERROR: {e}", file=sys.stderr)
        return EXIT_USAGE
    except ImageError as e:
        print(f"IMAGES FAILED: {e}", file=sys.stderr)
        return EXIT_IMAGES
    print(f"OK: {len(manifest['images'])} AI image(s) in {ai_dir(Path(args.input), facts.slug)}")
    for im in manifest["images"]:
        print(f"  {im['file']}: {im['prompt']}")
    if manifest["eval_only"]:
        print(f"WARNING: {manifest['model']} is evaluation-only ({manifest['eval_reason']}); "
              "videos rendered with these images are marked DO NOT POST.")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tiktok-pipeline")
    p.add_argument("--out", default=str(ROOT / "output"), help="output root (gitignored)")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("script", help="generate + QA a script from a product JSON")
    s.add_argument("product")
    s.set_defaults(func=cmd_script)
    a = sub.add_parser("approve", help="copy a QA-passed script into content/scripts/")
    a.add_argument("slug")
    a.set_defaults(func=cmd_approve)
    im = sub.add_parser("images", help="generate AI background images for an approved script (option B)")
    im.add_argument("slug")
    im.add_argument("--lang", default="ms", choices=["ms", "en"])
    im.add_argument("--script", help="default: content/scripts/<slug>.<lang>.json")
    im.add_argument("--product", help="default: products/<slug>.json or topics/<slug>.json")
    im.add_argument("--input", default=str(ROOT / "input"))
    im.add_argument("--allow-eval", action="store_true",
                    help="allow evaluation-only models (internal tests; video will be marked DO NOT POST)")
    im.set_defaults(func=cmd_images)
    r = sub.add_parser("render", help="render an approved script to output/<slug>/release/final.mp4")
    r.add_argument("slug")
    r.add_argument("--lang", default="ms", choices=["ms", "en"])
    r.add_argument("--script", help="default: content/scripts/<slug>.<lang>.json")
    r.add_argument("--product", help="default: products/<slug>.json or topics/<slug>.json")
    r.add_argument("--input", default=str(ROOT / "input"), help="root with images/<slug>/ and clips/<slug>/")
    r.add_argument("--placeholders", action="store_true", help="TEST ONLY: generated images if none found")
    r.set_defaults(func=cmd_render)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
