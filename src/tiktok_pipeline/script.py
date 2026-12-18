"""Call an LLM, validate the JSON reply, retry with the error (max 3 attempts), else fail clearly."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import TypeVar

from pydantic import ValidationError

from .config import PROMPTS_DIR
from .jsonutil import extract_json
from .llm import ChatFn, Messages
from .schemas import FactSheet as Product, Script, Topic, check_script_against_product

T = TypeVar("T")
MAX_ATTEMPTS = 3


class GenerationError(RuntimeError):
    def __init__(self, what: str, errors: list[str]):
        self.errors = errors
        detail = "\n".join(f"  attempt {i + 1}: {e}" for i, e in enumerate(errors))
        super().__init__(f"{what} failed after {len(errors)} attempts:\n{detail}")


def load_prompt(name: str, **values: str) -> str:
    text = (PROMPTS_DIR / name).read_text(encoding="utf-8")
    for key, val in values.items():
        text = text.replace("{{" + key + "}}", val)
    return text


def _short(err: Exception, limit: int = 1500) -> str:
    msg = str(err)
    return msg if len(msg) <= limit else msg[:limit] + " ..."


def call_validated(
    chat: ChatFn,
    model: str,
    messages: Messages,
    parse: Callable[[dict], T],
    *,
    what: str,
    temperature: float,
    max_attempts: int = MAX_ATTEMPTS,
) -> T:
    """Ask, parse+validate; on failure feed the error back and ask again."""
    convo = list(messages)
    errors: list[str] = []
    for _ in range(max_attempts):
        raw = chat(convo, model, temperature)
        try:
            return parse(extract_json(raw))
        except (ValueError, ValidationError) as e:  # ValidationError subclasses ValueError; explicit for clarity
            err = _short(e)
            errors.append(err)
            convo += [
                {"role": "assistant", "content": raw},
                {"role": "user", "content": (
                    f"Your reply was rejected by the validator:\n{err}\n\n"
                    "Fix every problem and reply again with ONLY the corrected JSON object."
                )},
            ]
    raise GenerationError(what, errors)


def product_json(product: Product) -> str:
    return json.dumps(product.model_dump(), ensure_ascii=False, indent=2)


def generate_script(
    product: Product, chat: ChatFn, model: str, *, qa_feedback: str | None = None
) -> Script:
    template = "topic.md" if isinstance(product, Topic) else "script.md"
    prompt = load_prompt(template, PRODUCT_JSON=product_json(product))
    if qa_feedback:
        prompt += (
            "\n\n## A previous script FAILED QA. Do not repeat these problems:\n" + qa_feedback
        )

    def parse(obj: dict) -> Script:
        script = Script.model_validate(obj)
        check_script_against_product(script, product)
        return script

    return call_validated(
        chat, model, [{"role": "user", "content": prompt}], parse,
        what="script generation", temperature=0.7,
    )
