import httpx
import pytest

from tiktok_pipeline.llm import LLMError, make_fake_chat, make_openai_compatible_chat


def ok(content="hi"):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def make(handler):
    sleeps: list[float] = []
    chat = make_openai_compatible_chat("http://x/v1", "k", transport=httpx.MockTransport(handler),
                                       sleep=sleeps.append)
    return chat, sleeps


def test_success_sends_bearer_and_model():
    seen = {}

    def handler(req: httpx.Request):
        seen["auth"] = req.headers["authorization"]
        seen["url"] = str(req.url)
        seen["body"] = req.read().decode()
        return ok("hello")

    chat, _ = make(handler)
    assert chat([{"role": "user", "content": "q"}], "m1", 0.0) == "hello"
    assert seen["auth"] == "Bearer k" and seen["url"] == "http://x/v1/chat/completions"
    assert '"model":"m1"' in seen["body"].replace(" ", "")


def test_retries_429_using_reset_seconds():
    replies = [httpx.Response(429, json={"error": {"reset_seconds": 7}}), ok("done")]
    chat, sleeps = make(lambda req: replies.pop(0))
    assert chat([], "m", 0.0) == "done"
    assert sleeps == [8.0]


def test_non_retryable_status_fails_fast():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(410, json={"error": {"code": "model_shutdown"}})

    chat, _ = make(handler)
    with pytest.raises(LLMError, match="410"):
        chat([], "m", 0.0)
    assert len(calls) == 1


def test_gives_up_after_max_tries():
    chat, sleeps = make(lambda req: httpx.Response(503, text="busy"))
    with pytest.raises(LLMError, match="gave up"):
        chat([], "m", 0.0)
    assert len(sleeps) == 3


def test_empty_content_is_retried_then_fails():
    chat, sleeps = make(lambda req: ok(""))
    with pytest.raises(LLMError, match="empty content"):
        chat([], "m", 0.0)
    assert len(sleeps) == 3


def test_empty_content_then_answer():
    replies = [ok(""), ok("answer")]
    chat, _ = make(lambda req: replies.pop(0))
    assert chat([], "m", 0.0) == "answer"


def test_fake_chat_records_calls():
    chat, calls = make_fake_chat(["a"])
    assert chat([{"role": "user", "content": "x"}], "m", 0.1) == "a"
    assert calls[0]["model"] == "m"
    with pytest.raises(LLMError):
        chat([], "m", 0.1)
