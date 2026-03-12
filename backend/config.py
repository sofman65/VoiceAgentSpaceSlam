import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable

from dotenv import load_dotenv

from backend.errors import ConfigurationError

load_dotenv()


def _get_env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name, default)
    if value is None:
        return None
    value = value.strip()
    return value or None


def _get_int(name: str, default: int, min_value: int = 1) -> int:
    raw = os.getenv(name, str(default)).strip()
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be an integer.") from exc
    if value < min_value:
        raise ConfigurationError(f"{name} must be >= {min_value}.")
    return value


def _get_csv(name: str, default: str) -> tuple[str, ...]:
    raw = os.getenv(name, default)
    values = [item.strip() for item in raw.split(",")]
    return tuple(item for item in values if item)


def _missing(pairs: Iterable[tuple[str, str | None]]) -> list[str]:
    return [name for name, value in pairs if not value]


@dataclass(frozen=True)
class Settings:
    app_name: str
    environment: str
    log_level: str
    cors_origins: tuple[str, ...]
    max_audio_bytes: int
    top_k: int
    provider_timeout_s: int
    weaviate_url: str | None
    weaviate_api_key: str | None
    weaviate_class: str
    openai_api_key: str | None
    openai_chat_model: str
    openai_embed_model: str
    deepgram_api_key: str | None
    deepgram_tts_model: str
    deepgram_tts_encoding: str
    deepgram_tts_bit_rate: int
    deepgram_tts_speed: float
    livekit_url: str | None
    livekit_api_key: str | None
    livekit_api_secret: str | None
    livekit_agent_name: str
    openai_realtime_model: str
    openai_realtime_voice: str

    @property
    def rag_missing_env(self) -> list[str]:
        return _missing(
            (
                ("WEAVIATE_URL", self.weaviate_url),
                ("WEAVIATE_API_KEY", self.weaviate_api_key),
                ("OPENAI_API_KEY", self.openai_api_key),
            )
        )

    @property
    def stt_missing_env(self) -> list[str]:
        return _missing((("DEEPGRAM_API_KEY", self.deepgram_api_key),))

    @property
    def tts_missing_env(self) -> list[str]:
        return _missing((("DEEPGRAM_API_KEY", self.deepgram_api_key),))

    @property
    def livekit_missing_env(self) -> list[str]:
        return _missing(
            (
                ("LIVEKIT_URL", self.livekit_url),
                ("LIVEKIT_API_KEY", self.livekit_api_key),
                ("LIVEKIT_API_SECRET", self.livekit_api_secret),
            )
        )

    @property
    def realtime_agent_missing_env(self) -> list[str]:
        return sorted(set(self.rag_missing_env + self.livekit_missing_env))

    @property
    def voice_query_missing_env(self) -> list[str]:
        return sorted(set(self.rag_missing_env + self.stt_missing_env))

    @property
    def missing_required_env(self) -> list[str]:
        return self.realtime_agent_missing_env

    @property
    def is_rag_configured(self) -> bool:
        return not self.rag_missing_env

    @property
    def is_stt_configured(self) -> bool:
        return not self.stt_missing_env

    @property
    def is_tts_configured(self) -> bool:
        return not self.tts_missing_env

    @property
    def is_livekit_configured(self) -> bool:
        return not self.livekit_missing_env

    @property
    def is_realtime_agent_configured(self) -> bool:
        return not self.realtime_agent_missing_env

    @property
    def is_voice_query_configured(self) -> bool:
        return not self.voice_query_missing_env

    @property
    def is_full_agent_configured(self) -> bool:
        return not self.missing_required_env


@lru_cache
def get_settings() -> Settings:
    return Settings(
        app_name=os.getenv("APP_NAME", "Voice Agent Space Slam"),
        environment=os.getenv("ENVIRONMENT", "development"),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        cors_origins=_get_csv(
            "CORS_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000",
        ),
        max_audio_bytes=_get_int("MAX_AUDIO_BYTES", 12_000_000),
        top_k=_get_int("TOP_K", 5),
        provider_timeout_s=_get_int("PROVIDER_TIMEOUT_S", 90),
        weaviate_url=_get_env("WEAVIATE_URL"),
        weaviate_api_key=_get_env("WEAVIATE_API_KEY"),
        weaviate_class=os.getenv("WEAVIATE_CLASS", "DocChunk"),
        openai_api_key=_get_env("OPENAI_API_KEY"),
        openai_chat_model=os.getenv("OPENAI_CHAT_MODEL", "gpt-4.1-mini"),
        openai_embed_model=os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small"),
        deepgram_api_key=_get_env("DEEPGRAM_API_KEY"),
        deepgram_tts_model=os.getenv("DEEPGRAM_TTS_MODEL", "aura-2-thalia-en"),
        deepgram_tts_encoding=os.getenv("DEEPGRAM_TTS_ENCODING", "mp3"),
        deepgram_tts_bit_rate=_get_int("DEEPGRAM_TTS_BIT_RATE", 48000),
        deepgram_tts_speed=float(os.getenv("DEEPGRAM_TTS_SPEED", "1.0")),
        livekit_url=_get_env("LIVEKIT_URL"),
        livekit_api_key=_get_env("LIVEKIT_API_KEY"),
        livekit_api_secret=_get_env("LIVEKIT_API_SECRET"),
        livekit_agent_name=os.getenv("LIVEKIT_AGENT_NAME", "grounded-voice-agent"),
        openai_realtime_model=os.getenv("OPENAI_REALTIME_MODEL", "gpt-realtime"),
        openai_realtime_voice=os.getenv("OPENAI_REALTIME_VOICE", "marin"),
    )


def require_rag_settings() -> Settings:
    settings = get_settings()
    if settings.rag_missing_env:
        joined = ", ".join(settings.rag_missing_env)
        raise ConfigurationError(f"RAG is not configured. Missing env vars: {joined}")
    return settings


def require_stt_settings() -> Settings:
    settings = get_settings()
    if settings.stt_missing_env:
        joined = ", ".join(settings.stt_missing_env)
        raise ConfigurationError(f"Speech-to-text is not configured. Missing env vars: {joined}")
    return settings


def require_tts_settings() -> Settings:
    settings = get_settings()
    if settings.tts_missing_env:
        joined = ", ".join(settings.tts_missing_env)
        raise ConfigurationError(f"Text-to-speech is not configured. Missing env vars: {joined}")
    return settings


def require_livekit_settings() -> Settings:
    settings = get_settings()
    if settings.livekit_missing_env:
        joined = ", ".join(settings.livekit_missing_env)
        raise ConfigurationError(f"LiveKit is not configured. Missing env vars: {joined}")
    return settings


def require_realtime_agent_settings() -> Settings:
    settings = get_settings()
    if settings.realtime_agent_missing_env:
        joined = ", ".join(settings.realtime_agent_missing_env)
        raise ConfigurationError(f"Realtime voice agent is not configured. Missing env vars: {joined}")
    return settings


def require_voice_query_settings() -> Settings:
    settings = get_settings()
    if settings.voice_query_missing_env:
        joined = ", ".join(settings.voice_query_missing_env)
        raise ConfigurationError(f"Voice query is not configured. Missing env vars: {joined}")
    return settings
