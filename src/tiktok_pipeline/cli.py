"""CLI: `uv run tiktok-pipeline script products/x.json` then `... approve <slug>`."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from pydantic import ValidationError

from .config import ROOT, ConfigError, load_settings
from .llm import LLMError, make_chat
from .pipeline import QAFailed, generate_and_qa, load_product
from .script import GenerationError

EXIT_OK, EXIT_USAGE, EXIT_QA, EXIT_GEN = 0, 1, 2, 3


def cmd_script(args: argparse.Namespace) -> int:
    try:
        product = load_product(Path(args.product))
    except (OSError, ValidationError) as e:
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
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
