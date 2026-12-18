import pytest
from pydantic import ValidationError

from conftest import QA_PASS, dumps
from tiktok_pipeline.checklist import build_checklist
from tiktok_pipeline.llm import make_fake_chat
from tiktok_pipeline.pipeline import generate_and_qa, load_product
from tiktok_pipeline.qa import rule_check
from tiktok_pipeline.schemas import Product, Script, Topic, parse_factsheet

TOPIC = {
    "kind": "topic", "slug": "test-susun-peti", "title": "Susun peti sejuk ikut zon", "format": "tips",
    "facts": [
        {"text": "Letak barang yang selalu guna di rak paling depan", "source": "fixture"},
        {"text": "Label bekas dengan nama isi", "source": "fixture"},
        {"text": "Guna 3 zon: sahur, berbuka, simpanan", "source": "fixture"},
    ],
    "audience": "Keluarga kecil yang masak sendiri waktu Ramadan", "lang": "ms",
}
SCRIPT = {
    "lang": "ms",
    "hook": "Persiapan Ramadan: susun peti sejuk ikut zon, cara yang ringkas.",
    "segments": [
        {"text": "Bahagi peti kepada 3 zon: sahur, berbuka dan simpanan.", "refs": ["f2"]},
        {"text": "Barang yang selalu korang guna, letak kat depan.", "refs": ["f0"]},
        {"text": "Label setiap bekas dengan nama isi, senang cari waktu mamai sahur.", "refs": ["f1"]},
        {"text": "Sesuai untuk keluarga kecil yang masak sendiri.", "refs": ["audience"]},
    ],
    "cta": "Korang susun peti macam mana? Komen bawah.",
    "on_screen_keyword": "susun peti sejuk ramadan",
    "caption": "Susun peti sejuk ramadan\\n3 zon: sahur, berbuka, simpanan.\\nKorang susun macam mana?",
    "hashtags": ["#ramadan", "#dapurkecil", "#barangrumah", "#jujurketak"],
}


def test_parse_factsheet_dispatch(product):
    t = parse_factsheet(TOPIC)
    assert isinstance(t, Topic) and t.price is None and t.name == TOPIC["title"]
    assert t.fact_ids() == {"audience", "f0", "f1", "f2"}
    assert isinstance(parse_factsheet(product.model_dump()), Product)


def test_topic_requires_sources():
    bad = {**TOPIC, "facts": [{"text": "satu fakta"}, {"text": "dua fakta", "source": "x"}]}
    with pytest.raises(ValidationError):
        Topic.model_validate(bad)


def test_topic_rejects_price_field():
    with pytest.raises(ValidationError):
        Topic.model_validate({**TOPIC, "price": 10})


def test_topic_script_passes_rules():
    assert rule_check(Script.model_validate(SCRIPT), Topic.model_validate(TOPIC)) == []


def test_fact_count_allowed_but_other_numbers_blocked():
    t = Topic.model_validate(TOPIC)
    ok = Script.model_validate({**SCRIPT, "hook": "Ramadan dah dekat: 3 benda untuk susun peti sejuk."})
    assert rule_check(ok, t) == []
    bad = Script.model_validate({**SCRIPT, "hook": "Ramadan dah dekat: 7 benda untuk susun peti sejuk."})
    assert any(i.quote == "7" for i in rule_check(bad, t))


def test_topic_any_price_is_blocked():
    s = {**SCRIPT, "cta": "Bekas ni RM15 je, komen bawah."}
    issues = rule_check(Script.model_validate(s), Topic.model_validate(TOPIC))
    assert any(i.rule == "price_not_in_facts" and "topic" in i.reason for i in issues)


def test_topic_uses_topic_prompt(tmp_path):
    chat, calls = make_fake_chat([dumps(SCRIPT), QA_PASS])
    generate_and_qa(Topic.model_validate(TOPIC), chat, "s", "q", tmp_path)
    assert "TOPIC FACTS" in calls[0]["messages"][0]["content"]
    assert '"source": "fixture"' in calls[0]["messages"][0]["content"]


def test_load_product_reads_topic_file(tmp_path):
    p = tmp_path / "t.json"
    p.write_text(dumps(TOPIC))
    assert isinstance(load_product(p), Topic)


def test_topic_checklist_has_no_price_line():
    md = build_checklist(Script.model_validate(SCRIPT), Topic.model_validate(TOPIC), duration_s=25,
                         n_visuals=4, used_placeholders=False, voice="v")
    assert "No price or product claim" in md and "RM" not in md
