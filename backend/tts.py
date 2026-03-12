"""Speech out: answer text -> streamed audio."""

import requests
from typing import Iterator

from backend.config import require_tts_settings
from backend.errors import ProviderServiceError


DEEPGRAM_TTS_URL = "https://api.deepgram.com/v1/speak"


def _deepgram_tts_params(settings) -> dict[str, str | int | float]:
    return {
        "model": settings.deepgram_tts_model,
        "encoding": settings.deepgram_tts_encoding,
        "bit_rate": settings.deepgram_tts_bit_rate,
        "speed": settings.deepgram_tts_speed,
    }


def _raise_with_deepgram_details(response: requests.Response, fallback: str) -> None:
    try:
        detail = response.json()
    except ValueError:
        detail = response.text.strip() or fallback
    raise ProviderServiceError(f"{fallback} {detail}".strip())


def tts_deepgram_bytes(text: str) -> bytes:
    """Synchronous TTS helper that returns the full audio buffer."""
    settings = require_tts_settings()
    headers = {
        "Authorization": f"Token {settings.deepgram_api_key}",
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    payload = {"text": text}
    try:
        r = requests.post(
            DEEPGRAM_TTS_URL,
            headers=headers,
            params=_deepgram_tts_params(settings),
            json=payload,
            timeout=settings.provider_timeout_s,
        )
    except requests.RequestException as exc:
        raise ProviderServiceError("Deepgram text-to-speech request failed.") from exc
    if not r.ok:
        _raise_with_deepgram_details(r, "Deepgram text-to-speech request failed.")
    return r.content


def tts_deepgram_stream(text: str) -> Iterator[bytes]:
    """Streaming TTS helper that yields MP3 chunks from Deepgram Aura."""
    settings = require_tts_settings()
    headers = {
        "Authorization": f"Token {settings.deepgram_api_key}",
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    payload = {"text": text}

    try:
        with requests.post(
            DEEPGRAM_TTS_URL,
            headers=headers,
            params=_deepgram_tts_params(settings),
            json=payload,
            stream=True,
            timeout=settings.provider_timeout_s,
        ) as r:
            if not r.ok:
                _raise_with_deepgram_details(r, "Deepgram streaming request failed.")
            for chunk in r.iter_content(chunk_size=4096):
                if chunk:
                    yield chunk
    except requests.RequestException as exc:
        raise ProviderServiceError("Deepgram streaming request failed.") from exc
