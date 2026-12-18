import json

import pytest

from conftest import QA_FAIL, QA_PASS, dumps
from tiktok_pipeline.llm import make_fake_chat
from tiktok_pipeline.pipeline import QAFailed, generate_and_qa


def test_pass_writes_script_json(product, script_dict, tmp_path):
    chat, calls = make_fake_chat([dumps(script_dict), QA_PASS])
    path = generate_and_qa(product, chat, "s-model", "q-model", tmp_path)
    data = json.loads(path.read_text())
    assert path == tmp_path / product.slug / "script.json"
    assert data["script"]["hook"] == script_dict["hook"] and data["qa_rounds"] == 1
    assert [c["model"] for c in calls] == ["s-model", "q-model"]


def test_qa_fails_once_then_passes(product, script_dict, tmp_path):
    chat, calls = make_fake_chat([dumps(script_dict), QA_FAIL, dumps(script_dict), QA_PASS])
    path = generate_and_qa(product, chat, "s", "q", tmp_path)
    data = json.loads(path.read_text())
    assert data["qa_rounds"] == 2 and data["qa_history"][0]["qa"]["passed"] is False
    assert "FAILED QA" in calls[2]["messages"][0]["content"]  # feedback reached regeneration


def test_qa_fails_twice_writes_report_and_blocks_render(product, script_dict, tmp_path):
    out = tmp_path / product.slug
    out.mkdir()
    (out / "script.json").write_text("stale")  # must be removed so nothing renders
    chat, _ = make_fake_chat([dumps(script_dict), QA_FAIL, dumps(script_dict), QA_FAIL])
    with pytest.raises(QAFailed):
        generate_and_qa(product, chat, "s", "q", tmp_path)
    assert not (out / "script.json").exists()
    report = json.loads((out / "qa_report.json").read_text())
    assert report["passed"] is False and len(report["rounds"]) == 2
    assert report["rounds"][1]["qa"]["issues"][0]["rule"] == "invented_fact"


def test_rule_failure_counts_as_qa_round(product, script_dict, tmp_path):
    bad = dict(script_dict, hook="Rak rempah ni dijamin terbaik!")
    chat, calls = make_fake_chat([dumps(bad), dumps(bad)])  # no LLM QA calls needed
    with pytest.raises(QAFailed):
        generate_and_qa(product, chat, "s", "q", tmp_path)
    assert len(calls) == 2
