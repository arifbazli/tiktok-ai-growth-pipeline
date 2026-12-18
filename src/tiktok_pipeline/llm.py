"""LLM access as a plain function: chat(messages, model, temperature) -> str.

Both OmniRoute and Ollama cloud expose OpenAI-compatible POST {base}/chat/completions
with `Authorization: Bearer <key>` (verified in their docs, Dec 2026).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable

import httpx

from .config import Settings

Messages = list[dict[str, str]]
ChatFn = Callable[[Messages, str, float], str]

RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_TRANSPORT_TRIES = 4
MAX_WAIT_S = 60.0


class LLMError(RuntimeError):
    pass


def _wait_seconds(resp: httpx.Response | None, attempt: int) -> float:
    if resp is not None:
        ra = resp.headers.get("retry-after")
        if ra and ra.replace(".", "", 1).isdigit():
            return min(float(ra), MAX_WAIT_S)
        try:
            body = resp.json()
            reset = (body.get("error") or {}).get("reset_seconds")
            if isinstance(reset, (int, float)):
                return min(float(reset) + 1, MAX_WAIT_S)
        except ValueError:
            pass
    return min(5.0 * 2**attempt, MAX_WAIT_S)


def make_openai_compatible_chat(
    base_url: str,
    api_key: str,
    *,
    timeout_s: float = 180.0,
    transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> ChatFn:
    """Return a chat function. Retries transport errors / 429 / 5xx (not validation)."""
    client = httpx.Client(timeout=timeout_s, transport=transport)
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    def chat(messages: Messages, model: str, temperature: float = 0.7) -> str:
        payload = {"model": model, "messages": messages, "temperature": temperature, "stream": False}
        last_err = ""
        for attempt in range(MAX_TRANSPORT_TRIES):
            resp: httpx.Response | None = None
            try:
                resp = client.post(url, headers=headers, json=payload)
            except httpx.TransportError as e:
                last_err = f"transport error: {e!r}"
            else:
                if resp.status_code == 200:
                    try:
                        content = resp.json()["choices"][0]["message"]["content"]
                    except (ValueError, KeyError, IndexError, TypeError) as e:
                        raise LLMError(f"unexpected response shape from {model}: {resp.text[:300]}") from e
                    if content:
                        return content
                    # reasoning models sometimes spend the budget thinking and return no content: retry
                    last_err = "empty content (reasoning model returned no answer)"
                    resp = None
                elif resp.status_code not in RETRY_STATUS:
                    raise LLMError(f"{model}: HTTP {resp.status_code}: {resp.text[:300]}")
                else:
                    last_err = f"HTTP {resp.status_code}: {resp.text[:300]}"
            if attempt < MAX_TRANSPORT_TRIES - 1:
                sleep(_wait_seconds(resp, attempt))
        raise LLMError(f"{model}: gave up after {MAX_TRANSPORT_TRIES} tries; last error {last_err}")

    return chat


def make_fake_chat(replies: Iterable[str]) -> tuple[ChatFn, list[dict]]:
    """Fake client for tests: returns scripted replies in order and records calls."""
    queue = list(replies)
    calls: list[dict] = []

    def chat(messages: Messages, model: str, temperature: float = 0.7) -> str:
        calls.append({"messages": [dict(m) for m in messages], "model": model, "temperature": temperature})
        if not queue:
            raise LLMError("fake chat: no more scripted replies")
        return queue.pop(0)

    return chat, calls


def make_chat(settings: Settings) -> ChatFn:
    if settings.provider in ("omniroute", "ollama"):
        return make_openai_compatible_chat(settings.base_url, settings.api_key)
    raise LLMError("LLM_PROVIDER=fake is only for tests; inject make_fake_chat() directly")
