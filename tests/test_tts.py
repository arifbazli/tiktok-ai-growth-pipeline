import pytest

from tiktok_pipeline import tts as T
from tiktok_pipeline.schemas import Script


@pytest.mark.parametrize("src,out", [
    ("Harga RM39.90 je", "Harga 39 ringgit 90 sen je"),
    ("Harga RM39.9.", "Harga 39 ringgit 90 sen."),
    ("RM 120", "120 ringgit"),
    ("rm15,50", "15 ringgit 50 sen"),
    ("RM40.00", "40 ringgit"),
])
def test_price_normalization(src, out):
    assert T.normalize_for_speech(src) == out


def test_speech_text_order(script_dict):
    s = T.speech_text(Script.model_validate(script_dict))
    assert s.startswith("Rak rempah 39 ringgit 90 sen.") and s.endswith("Komen bawah.")


def W(text, a, b):
    return T.WordCue(text, a, b)


def test_group_cues_breaks_on_length_and_pause():
    words = [W("Satu", 0, .3), W("dua", .3, .6), W("tiga", .6, .9), W("empat", .9, 1.2), W("lima", 1.2, 1.5),
             W("enam", 2.5, 2.8)]
    cues = T.group_cues(words)
    assert [c.text for c in cues] == ["Satu dua tiga empat", "lima", "enam"]
    assert cues[0].end <= cues[1].start  # no overlap


def test_srt_and_ass_format():
    cues = [T.Cue("Hai {semua}", 0.0, 1.234), T.Cue("dua", 61.5, 62.0)]
    srt = T.to_srt(cues)
    assert "1\n00:00:00,000 --> 00:00:01,234\nHai {semua}\n" in srt
    assert "00:01:01,500 --> 00:01:02,000" in srt
    ass = T.to_ass(cues, "rak rempah")
    assert "PlayResX: 1080" in ass and "PlayResY: 1920" in ass
    assert "Dialogue: 1,0:00:00.00,0:00:03.00,Keyword,,0,0,0,,rak rempah" in ass
    assert "Hai (semua)" in ass  # braces escaped (ASS override tags)


def test_edge_tts_errors_are_wrapped(monkeypatch, tmp_path):
    import edge_tts

    class Boom:
        def __init__(self, *a, **k):
            pass

        def stream_sync(self):
            raise edge_tts.exceptions.NoAudioReceived("service closed connection (test)")
            yield  # pragma: no cover

    monkeypatch.setattr(edge_tts, "Communicate", Boom)
    with pytest.raises(T.TTSError, match="NoAudioReceived"):
        T.edge_tts_synthesize("hai", "ms-MY-YasminNeural", tmp_path / "v.mp3")


def test_edge_tts_no_timings_is_error(monkeypatch, tmp_path):
    import edge_tts

    class AudioOnly:
        def __init__(self, *a, **k):
            pass

        def stream_sync(self):
            yield {"type": "audio", "data": b"\x00" * 10}

    monkeypatch.setattr(edge_tts, "Communicate", AudioOnly)
    with pytest.raises(T.TTSError, match="no word timings"):
        T.edge_tts_synthesize("hai", "v", tmp_path / "v.mp3")


def test_units_stay_with_numbers():
    words = [W("berputar", 0, .3), W("harga", .3, .6), W("dia", .6, .9), W("39", .9, 1.2),
             W("ringgit", 1.2, 1.5), W("90", 1.5, 1.8), W("sen", 1.8, 2.1)]
    texts = [c.text for c in T.group_cues(words)]
    assert not any(t.split()[0] in ("ringgit", "sen") for t in texts), texts


def test_word_count_counts_spoken_price(script_dict):
    from tiktok_pipeline.schemas import Script as S
    s = S.model_validate(script_dict)
    assert "RM39.90" in s.hook and s.word_count() == len(T.speech_text(s).split())
