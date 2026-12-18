"""Extract a JSON object from an LLM reply (models sometimes wrap it in ``` fences or prose)."""

from __future__ import annotations

import json
import re

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def extract_json(text: str) -> dict:
    """Return the first JSON object in text. Raises ValueError if none parses."""
    if not text or not text.strip():
        raise ValueError("empty reply; expected a JSON object")
    candidates = [m.group(1) for m in _FENCE_RE.finditer(text)] + [text]
    for c in candidates:
        c = c.strip()
        start = c.find("{")
        end = c.rfind("}")
        if start == -1 or end <= start:
            continue
        try:
            obj = json.loads(c[start : end + 1])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return obj
    raise ValueError("reply did not contain a valid JSON object; reply with ONLY a JSON object")
