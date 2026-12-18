import pytest
from pydantic import ValidationError

from tiktok_pipeline.schemas import Product, QAResult, Script, check_script_against_product


def test_example_product_loads(product):
    assert product.lang == "ms" and product.price == 39.9
    assert product.fact_ids() == {"name", "price", "audience", "f0", "f1", "f2", "f3"}


def test_product_rejects_unknown_fields(product):
    data = product.model_dump() | {"reviews": "5 stars"}
    with pytest.raises(ValidationError):
        Product.model_validate(data)


def test_valid_script_passes_grounding(product, script_dict):
    check_script_against_product(Script.model_validate(script_dict), product)


def test_unknown_ref_rejected(product, script_dict):
    script_dict["segments"][0]["refs"] = ["f9"]
    with pytest.raises(ValueError, match="unknown ids"):
        check_script_against_product(Script.model_validate(script_dict), product)


def test_segment_without_refs_rejected(script_dict):
    script_dict["segments"][0]["refs"] = []
    with pytest.raises(ValidationError):
        Script.model_validate(script_dict)


def test_word_count_limits(product, script_dict):
    script_dict["segments"] = script_dict["segments"][:2]
    script_dict["hook"] = "Rak rempah."
    with pytest.raises(ValueError, match="words"):
        check_script_against_product(Script.model_validate(script_dict), product)


def test_bad_hashtag_rejected(script_dict):
    script_dict["hashtags"][0] = "#barang rumah"
    with pytest.raises(ValidationError):
        Script.model_validate(script_dict)


def test_qaresult_must_be_consistent():
    with pytest.raises(ValidationError):
        QAResult.model_validate({"passed": True, "issues": [
            {"rule": "other", "quote": "x", "reason": "y"}]})
    with pytest.raises(ValidationError):
        QAResult.model_validate({"passed": False, "issues": []})
