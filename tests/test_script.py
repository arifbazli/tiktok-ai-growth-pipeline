import pytest

from conftest import dumps
from tiktok_pipeline.llm import make_fake_chat
from tiktok_pipeline.script import GenerationError, generate_script


def test_valid_json_first_try(product, script_dict):
    chat, calls = make_fake_chat([dumps(script_dict)])
    script = generate_script(product, chat, "script-model")
    assert script.hook == script_dict["hook"]
    assert len(calls) == 1 and calls[0]["model"] == "script-model"
    assert "Rak Rempah Berputar" in calls[0]["messages"][0]["content"]  # facts injected


def test_retry_feeds_error_back(product, script_dict):
    chat, calls = make_fake_chat(["not json at all", "```json\n" + dumps(script_dict) + "\n```"])
    generate_script(product, chat, "m")
    assert len(calls) == 2
    retry_msgs = calls[1]["messages"]
    assert retry_msgs[-2] == {"role": "assistant", "content": "not json at all"}
    assert "rejected by the validator" in retry_msgs[-1]["content"]


def test_invented_ref_is_retried(product, script_dict):
    bad = dict(script_dict, segments=[{"text": "Tahan 10 tahun.", "refs": ["f7"]}] + script_dict["segments"][1:])
    chat, calls = make_fake_chat([dumps(bad), dumps(script_dict)])
    generate_script(product, chat, "m")
    assert "unknown ids ['f7']" in calls[1]["messages"][-1]["content"]


def test_fails_clearly_after_three_attempts(product):
    chat, calls = make_fake_chat(["{}", "nope", '{"lang": "ms"}'])
    with pytest.raises(GenerationError) as exc:
        generate_script(product, chat, "m")
    assert len(calls) == 3 and len(exc.value.errors) == 3
    assert "failed after 3 attempts" in str(exc.value)


def test_qa_feedback_included_in_prompt(product, script_dict):
    chat, calls = make_fake_chat([dumps(script_dict)])
    generate_script(product, chat, "m", qa_feedback="- [guarantee] hook: \"dijamin\"")
    assert "FAILED QA" in calls[0]["messages"][0]["content"]
    assert "dijamin" in calls[0]["messages"][0]["content"]
