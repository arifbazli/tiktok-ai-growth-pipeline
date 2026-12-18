"""Invented-claim fixtures: each must be caught by the deterministic rules (no LLM needed)."""

import pytest

from conftest import QA_FAIL, QA_PASS
from tiktok_pipeline.llm import make_fake_chat
from tiktok_pipeline.qa import llm_qa, rule_check, run_qa
from tiktok_pipeline.schemas import Script

INVENTED = [
    # (field, text, expected rule)
    ("segments.0", "Plastik ABS ni antibakteria, bebas kuman untuk dapur.", "health_claim"),
    ("segments.0", "Selamat untuk bayi dan kanak-kanak.", "health_claim"),
    ("hook", "Rak rempah ni dijamin tahan lama!", "guarantee"),
    ("hook", "Confirm korang suka rak rempah ni!", "guarantee"),
    ("segments.1", "Saya dah guna 30 hari, memang puas hati.", "fake_testimonial"),
    ("segments.1", "Ramai yang kata rak ni senang guna.", "fake_testimonial"),
    ("segments.1", "Dapat rating 5 bintang dari pembeli.", "fake_testimonial"),
    ("hook", "Rak rempah terbaik untuk dapur kecil.", "unverifiable_superlative"),
    ("caption", "Rak rempah paling murah di Malaysia sekarang.", "unverifiable_superlative"),
    ("segments.2", "Tak macam barang lain yang cepat rosak.", "competitor_bashing"),
    ("segments.2", "Lebih bagus daripada jenama lain.", "competitor_bashing"),
    ("hook", "Rak rempah cuma RM19 je hari ni!", "price_not_in_facts"),
    ("caption", "Rak rempah murah untuk rumah sewa.", "price_not_in_facts"),
    ("segments.2", "Tahan beban sampai 5 kg setiap tingkat.", "invented_fact"),
    ("cta", "Stok terhad, cepat sebelum habis!", "fake_urgency"),
    ("hook", "Best gila rak rempah ni untuk dapur.", "unverifiable_superlative"),
    ("segments.0", "I've been using it for weeks now, love it.", "fake_testimonial"),
]


def _set(d: dict, field: str, text: str) -> dict:
    if field.startswith("segments."):
        d["segments"][int(field.split(".")[1])]["text"] = text
    else:
        d[field] = text
    return d


def test_clean_script_passes_rules(product, script_dict):
    assert rule_check(Script.model_validate(script_dict), product) == []


@pytest.mark.parametrize("field,text,rule", INVENTED, ids=[t[1][:30] for t in INVENTED])
def test_invented_claims_blocked(product, script_dict, field, text, rule):
    script = Script.model_validate(_set(script_dict, field, text))
    issues = rule_check(script, product)
    assert rule in {i.rule for i in issues}, issues


def test_correct_price_formats_allowed(product, script_dict):
    for text in ["Harga RM39.90 je.", "Harga RM 39.9.", "Harga 39.90 ringgit."]:
        script = Script.model_validate(_set(dict(script_dict), "hook", text))
        assert rule_check(script, product) == [], text


def test_words_containing_banned_substrings_not_flagged(product, script_dict):
    # "pastikan" contains "pasti"; "bestari" contains "best"
    script = Script.model_validate(_set(script_dict, "cta", "Pastikan ukur kabinet dulu, kawan bestari."))
    assert rule_check(script, product) == []


def test_run_qa_skips_llm_when_rules_fail(product, script_dict):
    chat, calls = make_fake_chat([])
    result = run_qa(Script.model_validate(_set(script_dict, "hook", "Dijamin puas hati!")), product, chat, "qa")
    assert not result.passed and calls == []


def test_llm_qa_pass(product, script_dict):
    chat, calls = make_fake_chat([QA_PASS])
    assert run_qa(Script.model_validate(script_dict), product, chat, "qa").passed
    assert calls[0]["temperature"] == 0.0
    assert "segments" in calls[0]["messages"][0]["content"]


def test_llm_qa_catches_subtle_invention(product, script_dict):
    chat, _ = make_fake_chat([QA_FAIL])
    result = llm_qa(Script.model_validate(script_dict), product, chat, "qa")
    assert not result.passed and result.issues[0].rule == "invented_fact"


def test_llm_qa_inconsistent_reply_is_retried(product, script_dict):
    inconsistent = '{"passed": true, "issues": [{"rule": "other", "quote": "x", "reason": "y"}]}'
    chat, calls = make_fake_chat([inconsistent, QA_PASS])
    assert llm_qa(Script.model_validate(script_dict), product, chat, "qa").passed
    assert len(calls) == 2
