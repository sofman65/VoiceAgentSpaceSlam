"""Speech in: audio bytes -> transcript."""

import requests

from backend.config import require_stt_settings
from backend.errors import ProviderServiceError

DEEPGRAM_URL = "https://api.deepgram.com/v1/listen?smart_format=true&punctuate=true"


def stt_deepgram(audio_bytes: bytes, content_type: str) -> str:
    """Transcribe a single audio payload with Deepgram."""
    settings = require_stt_settings()
    headers = {
        "Authorization": f"Token {settings.deepgram_api_key}",
        "Content-Type": content_type,
    }
    try:
        r = requests.post(
            DEEPGRAM_URL,
            headers=headers,
            data=audio_bytes,
            timeout=settings.provider_timeout_s,
        )
        r.raise_for_status()
        data = r.json()
    except requests.RequestException as exc:
        raise ProviderServiceError("Deepgram transcription request failed.") from exc
    except ValueError as exc:
        raise ProviderServiceError("Deepgram returned a malformed JSON response.") from exc

    try:
        alt = data["results"]["channels"][0]["alternatives"][0]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderServiceError("Deepgram response did not include a transcript.") from exc

    return (alt.get("transcript") or "").strip()
