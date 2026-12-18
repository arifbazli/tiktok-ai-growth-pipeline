"""Speech text normalization (no dependencies; shared by schemas and tts)."""

from __future__ import annotations

import re

_PRICE_RE = re.compile(r"RM\s?(\d+)(?:[.,](\d{1,2}))?", re.IGNORECASE)


def _say_price(m: re.Match) -> str:
    ringgit, sen = m.group(1), m.group(2)
    if not sen or int(sen) == 0:
        return f"{int(ringgit)} ringgit"
    return f"{int(ringgit)} ringgit {int(sen.ljust(2, '0'))} sen"


def normalize_for_speech(text: str) -> str:
    """'RM39.9' -> '39 ringgit 90 sen' so the voice reads prices naturally (ms and MY-English)."""
    text = _PRICE_RE.sub(_say_price, text)
    return re.sub(r"\s+", " ", text).strip()
