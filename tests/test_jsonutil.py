import pytest

from tiktok_pipeline.jsonutil import extract_json


def test_plain():
    assert extract_json('{"a": 1}') == {"a": 1}


def test_fenced_with_prose():
    assert extract_json('Here you go:\n```json\n{"a": 2}\n```\nThanks') == {"a": 2}


@pytest.mark.parametrize("bad", ["", "no json here", "{broken", "[1, 2]"])
def test_invalid(bad):
    with pytest.raises(ValueError):
        extract_json(bad)
