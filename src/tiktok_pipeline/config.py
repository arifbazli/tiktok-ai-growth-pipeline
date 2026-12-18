"""Settings from environment / gitignored .env. No secrets in code."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
PROMPTS_DIR = ROOT / "prompts"


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    provider: str
    base_url: str
    api_key: str
    script_model: str
    qa_model: str
    voice_ms: str
    voice_en: str


_DEFAULT_URLS = {
    "omniroute": "http://localhost:20128/v1",
    "ollama": "https://ollama.com/v1",
}


def load_settings(env_file: Path | None = None) -> Settings:
    load_dotenv(env_file or ROOT / ".env", override=False)
    provider = os.getenv("LLM_PROVIDER", "omniroute").strip().lower()
    if provider not in ("omniroute", "ollama", "fake"):
        raise ConfigError(f"LLM_PROVIDER must be omniroute|ollama|fake, got '{provider}'")
    prefix = provider.upper()
    base_url = os.getenv(f"{prefix}_BASE_URL", _DEFAULT_URLS.get(provider, "")).rstrip("/")
    api_key = os.getenv(f"{prefix}_API_KEY", "")
    script_model = os.getenv("SCRIPT_MODEL", "").strip()
    qa_model = os.getenv("QA_MODEL", "").strip()
    if provider != "fake":
        missing = [n for n, v in [(f"{prefix}_API_KEY", api_key), ("SCRIPT_MODEL", script_model),
                                  ("QA_MODEL", qa_model)] if not v]
        if missing:
            raise ConfigError(f"missing settings in .env: {', '.join(missing)}")
    return Settings(
        provider=provider, base_url=base_url, api_key=api_key,
        script_model=script_model, qa_model=qa_model,
        voice_ms=os.getenv("TTS_VOICE_MS", "ms-MY-YasminNeural"),
        voice_en=os.getenv("TTS_VOICE_EN", "en-SG-LunaNeural"),
    )


def tts_voice(lang: str, env_file: Path | None = None) -> str:
    """Voice for a language; needs no LLM settings (used by render in CI)."""
    load_dotenv(env_file or ROOT / ".env", override=False)
    defaults = {"ms": "ms-MY-YasminNeural", "en": "en-SG-LunaNeural"}
    if lang not in defaults:
        raise ConfigError(f"no voice configured for lang '{lang}'")
    return os.getenv(f"TTS_VOICE_{lang.upper()}", defaults[lang])


@dataclass(frozen=True)
class ImageSettings:
    base_url: str
    api_key: str
    model: str
    size: str


def load_image_settings(env_file: Path | None = None) -> ImageSettings:
    """AI images go through OmniRoute's OpenAI-compatible /images/generations by default."""
    load_dotenv(env_file or ROOT / ".env", override=False)
    model = os.getenv("IMAGE_MODEL", "").strip()
    base_url = os.getenv("IMAGE_BASE_URL", os.getenv("OMNIROUTE_BASE_URL", _DEFAULT_URLS["omniroute"])).rstrip("/")
    api_key = os.getenv("IMAGE_API_KEY", os.getenv("OMNIROUTE_API_KEY", ""))
    missing = [n for n, v in [("IMAGE_MODEL", model), ("IMAGE_API_KEY or OMNIROUTE_API_KEY", api_key)] if not v]
    if missing:
        raise ConfigError(f"missing settings in .env: {', '.join(missing)}")
    return ImageSettings(base_url=base_url, api_key=api_key, model=model,
                         size=os.getenv("IMAGE_SIZE", "768x1344"))
