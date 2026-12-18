import copy
import json
from pathlib import Path

import pytest

from tiktok_pipeline.schemas import Product

ROOT = Path(__file__).resolve().parents[1]

VALID_SCRIPT = {
    "lang": "ms",
    "hook": "Rak rempah RM39.90. Ni apa dia betul-betul buat.",
    "segments": [
        {"text": "Ada 2 tingkat dan boleh pusing 360 darjah.", "refs": ["f0"]},
        {"text": "Muat 16 balang rempah, dan balang memang disertakan sekali.", "refs": ["f1"]},
        {"text": "Bahan plastik ABS, diameter 20 cm, tinggi 23 cm.", "refs": ["f2", "f3"]},
        {"text": "Sesuai untuk rumah sewa dan dapur kecil. Kalau korang ada lebih 16 jenis rempah, mungkin tak cukup.",
         "refs": ["audience", "f1"]},
    ],
    "cta": "Korang simpan rempah macam mana? Komen bawah.",
    "on_screen_keyword": "rak rempah dapur kecil",
    "caption": "Rak rempah dapur kecil\nMuat 16 balang, balang disertakan.\nKorang simpan rempah macam mana?",
    "hashtags": ["#barangrumah", "#gajetdapur", "#dapurkecil", "#malaysia", "#jujurketak"],
}


@pytest.fixture
def product() -> Product:
    return Product.model_validate_json((ROOT / "products/example-rak-rempah.json").read_text())


@pytest.fixture
def script_dict() -> dict:
    return copy.deepcopy(VALID_SCRIPT)


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)


QA_PASS = dumps({"passed": True, "issues": []})
QA_FAIL = dumps({"passed": False, "issues": [
    {"rule": "invented_fact", "location": "segments[0]", "quote": "x", "reason": "not in facts"}]})
