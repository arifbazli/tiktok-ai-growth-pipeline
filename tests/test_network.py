"""Opt-in live check of edge-tts: RUN_NETWORK_TESTS=1 uv run pytest -q tests/test_network.py"""

import os

import pytest

from tiktok_pipeline.tts import edge_tts_synthesize

pytestmark = pytest.mark.skipif(os.getenv("RUN_NETWORK_TESTS") != "1", reason="network test (opt-in)")


@pytest.mark.parametrize("voice", ["ms-MY-YasminNeural", "en-SG-LunaNeural"])
def test_edge_tts_live(voice, tmp_path):
    cues = edge_tts_synthesize("Rak rempah 39 ringgit 90 sen.", voice, tmp_path / "v.mp3")
    assert (tmp_path / "v.mp3").stat().st_size > 1000 and len(cues) >= 4
    assert all(c.end > c.start >= 0 for c in cues)
