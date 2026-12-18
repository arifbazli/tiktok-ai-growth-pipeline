"""product.json -> script -> QA (max 2 rounds) -> output/<slug>/script.json or qa_report.json."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .llm import ChatFn
from .qa import format_issues, run_qa
from .schemas import FactSheet as Product, Script, parse_factsheet
from .script import generate_script

QA_ROUNDS = 2


class QAFailed(RuntimeError):
    def __init__(self, report_path: Path):
        self.report_path = report_path
        super().__init__(f"QA failed {QA_ROUNDS} times; not rendering. See {report_path}")


def load_product(path: Path) -> Product:
    """Load products/<slug>.json (Product) or topics/<slug>.json (kind: topic)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"{path} is not valid JSON: {e}") from e
    return parse_factsheet(data)


def _write(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def generate_and_qa(
    product: Product, chat: ChatFn, script_model: str, qa_model: str, out_root: Path
) -> Path:
    out_dir = Path(out_root) / product.slug
    script_path, report_path = out_dir / "script.json", out_dir / "qa_report.json"
    for stale in (script_path, report_path):
        stale.unlink(missing_ok=True)

    rounds: list[dict] = []
    feedback: str | None = None
    for n in range(1, QA_ROUNDS + 1):
        script: Script = generate_script(product, chat, script_model, qa_feedback=feedback)
        result = run_qa(script, product, chat, qa_model)
        rounds.append({"round": n, "script": script.model_dump(), "qa": result.model_dump()})
        if result.passed:
            _write(script_path, {
                "product_slug": product.slug,
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "script_model": script_model, "qa_model": qa_model, "qa_rounds": n,
                "script": script.model_dump(),
                "qa_history": [{"round": r["round"], "qa": r["qa"]} for r in rounds],
            })
            return script_path
        feedback = format_issues(result)

    _write(report_path, {
        "product_slug": product.slug, "passed": False,
        "script_model": script_model, "qa_model": qa_model, "rounds": rounds,
    })
    raise QAFailed(report_path)
