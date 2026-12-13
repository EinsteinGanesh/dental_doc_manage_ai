from dataclasses import dataclass
import httpx
from app.config import settings


@dataclass
class TranscriptionResult:
    transcript: str
    language_code: str
    provider: str = "sarvam"


async def transcribe_audio_sarvam(
    audio_bytes: bytes,
    filename: str = "voice_note.ogg",
    content_type: str = "audio/ogg",
    language_code: str = "ta-IN",
) -> TranscriptionResult:
    """
    Transcribe Tamil / Tanglish WhatsApp voice notes using Sarvam AI's Speech-to-Text API.
    """
    if not settings.sarvam_api_key:
        raise RuntimeError("SARVAM_API_KEY is not configured.")

    url = "https://api.sarvam.ai/speech-to-text"
    headers = {"api-subscription-key": settings.sarvam_api_key}
    files = {"file": (filename, audio_bytes, content_type)}
    data = {
        "model": settings.sarvam_stt_model,
        "language_code": language_code,
        "mode": "transcribe",
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, headers=headers, files=files, data=data)
        if response.status_code >= 400:
            raise RuntimeError(f"Sarvam STT error {response.status_code}: {response.text}")
        payload = response.json()

    return TranscriptionResult(
        transcript=payload.get("transcript", "").strip(),
        language_code=payload.get("language_code", language_code),
        provider="sarvam",
    )
