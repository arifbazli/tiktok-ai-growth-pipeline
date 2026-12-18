"""Text-to-speech via edge-tts (Microsoft Edge online TTS), plus caption files from word timings.

Verified against edge-tts 7.4.2: Communicate(text, voice, boundary="WordBoundary",
max_retries=, retry_delay=).stream_sync() yields {"type": "audio", "data"} and
{"type": "WordBoundary", "offset", "duration", "text"} with offsets in 100-ns ticks.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from .schemas import Script
from .speech import normalize_for_speech

TICKS_PER_S = 10_000_000


class TTSError(RuntimeError):
    pass


@dataclass(frozen=True)
class WordCue:
    text: str
    start: float  # seconds
    end: float


TTSFn = Callable[[str, str, Path], list[WordCue]]

def speech_text(script: Script) -> str:
    parts = [script.hook, *(s.text for s in script.segments), script.cta]
    return normalize_for_speech(" ".join(p.strip() for p in parts))


def edge_tts_synthesize(text: str, voice: str, mp3_path: Path, rate: str | None = None) -> list[WordCue]:
    """Write mp3 and return word cues. Raises TTSError with the exact upstream error."""
    import os

    import edge_tts  # local import: keeps unit tests independent of the package internals

    rate = rate or os.getenv("TTS_RATE", "+10%")

    mp3_path.parent.mkdir(parents=True, exist_ok=True)
    cues: list[WordCue] = []
    audio_bytes = 0
    try:
        comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary", max_retries=4, retry_delay=2.0)
        with open(mp3_path, "wb") as f:
            for chunk in comm.stream_sync():
                if chunk["type"] == "audio":
                    f.write(chunk["data"])
                    audio_bytes += len(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    start = chunk["offset"] / TICKS_PER_S
                    cues.append(WordCue(chunk["text"], start, start + chunk["duration"] / TICKS_PER_S))
    except Exception as e:  # edge_tts.exceptions.*, aiohttp errors, timeouts
        raise TTSError(f"edge-tts failed for voice {voice}: {type(e).__module__}.{type(e).__name__}: {e}") from e
    if audio_bytes == 0:
        raise TTSError(f"edge-tts returned no audio for voice {voice}")
    if not cues:
        raise TTSError(f"edge-tts returned no word timings for voice {voice}; cannot build captions")
    return cues


# ---------- captions ----------

@dataclass(frozen=True)
class Cue:
    text: str
    start: float
    end: float


# Never start a caption chunk with these (keeps "39 ringgit 90 sen", "20 cm" together).
NO_BREAK_BEFORE = {"ringgit", "sen", "cm", "mm", "m", "kg", "g", "ml", "l", "liter", "litre", "darjah",
                   "watt", "w", "inci", "inch", "%"}


def group_cues(words: list[WordCue], max_words: int = 4, max_chars: int = 24, gap_s: float = 0.35) -> list[Cue]:
    """Short TikTok-style caption chunks; break on pauses (sentence ends) or length."""
    chunks: list[list[WordCue]] = []
    for w in words:
        cur = chunks[-1] if chunks else None
        glue = cur is not None and w.text.lower() in NO_BREAK_BEFORE and w.start - cur[-1].end <= gap_s \
            and len(cur) < max_words + 3
        if glue:
            cur.append(w)
        elif (cur is None or len(cur) >= max_words
                or len(" ".join(x.text for x in cur) + " " + w.text) > max_chars
                or w.start - cur[-1].end > gap_s):
            chunks.append([w])
        else:
            cur.append(w)
    cues: list[Cue] = []
    for i, ch in enumerate(chunks):
        end = ch[-1].end + 0.25
        if i + 1 < len(chunks):
            end = min(end, chunks[i + 1][0].start)
        cues.append(Cue(" ".join(w.text for w in ch), ch[0].start, max(end, ch[0].start + 0.3)))
    return cues


def _srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(cues: list[Cue]) -> str:
    return "\n".join(f"{i}\n{_srt_time(c.start)} --> {_srt_time(c.end)}\n{c.text}\n"
                     for i, c in enumerate(cues, 1))


def _ass_time(t: float) -> str:
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360_000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_escape(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


# PlayRes = output size. Captions sit above TikTok's bottom UI and left of the right-side buttons.
ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Poppins,76,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,6,2,2,90,170,640,1
Style: Keyword,Poppins,66,&H0000FFFF,&H0000FFFF,&H00000000,&HA0000000,-1,0,0,0,100,100,0,0,3,14,0,8,90,170,260,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def to_ass(cues: list[Cue], keyword: str, keyword_until: float = 3.0) -> str:
    lines = [f"Dialogue: 1,{_ass_time(0)},{_ass_time(keyword_until)},Keyword,,0,0,0,,{_ass_escape(keyword)}"]
    lines += [f"Dialogue: 0,{_ass_time(c.start)},{_ass_time(c.end)},Caption,,0,0,0,,{_ass_escape(c.text)}"
              for c in cues]
    return ASS_HEADER + "\n".join(lines) + "\n"


def cues_to_dicts(words: list[WordCue]) -> list[dict]:
    return [asdict(w) for w in words]
