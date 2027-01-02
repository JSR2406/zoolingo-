"""Explicitly budgeted, offline-by-default ElevenLabs SFX v3 adapter.

Only the operator CLI may request generation; serving the web demo reads
pre-generated, provenance-checked fixtures and never calls this client.
"""
import math
import os
import threading
import time

import requests

ENDPOINT = "https://api.elevenlabs.io/v1/sound-generation"
DEFAULT_MODEL = "eleven_text_to_sound_v3"
OUTPUT_FORMAT = "mp3_44100_128"
MAX_RESPONSE_BYTES = 256 * 1024
CREDITS_PER_SECOND = 40  # published rate; verify grant-specific terms before enabling
MAX_BUDGET_CREDITS = 1200
MIN_INTERVAL_SECONDS = 1.2


class SFXError(RuntimeError):
    """Sanitized provider or admission error; never includes keys/bodies."""


def valid_mp3_header(content: bytes) -> bool:
    """Reject obviously invalid response formats, not a decoder validation."""
    return len(content) >= 4 and (
        content.startswith(b"ID3") or (content[0] == 0xFF and content[1] & 0xE0 == 0xE0)
    )


class ElevenLabsSFX:
    """Per-instance credits, single in-flight request, no retries or fallback."""

    def __init__(self, api_key=None, *, enabled=False, budget_credits=0):
        if type(budget_credits) is not int or not (
            0 <= budget_credits <= MAX_BUDGET_CREDITS
        ):
            raise ValueError("SFX credit budget outside local cap")
        self._api_key = (
            api_key if api_key is not None else os.getenv("ELEVENLABS_API_KEY", "")
        )
        self._enabled = (
            enabled is True and os.getenv("ELEVENLABS_SFX_ENABLED", "") == "1"
        )
        self._remaining = budget_credits
        self._lock = threading.Lock()
        self._last_started = None

    @property
    def remaining_credits(self):
        return self._remaining

    @property
    def configured(self) -> bool:
        return bool(self._api_key and self._enabled and self._remaining > 0)

    def generate_sound_effect(
        self,
        text: str,
        duration_seconds: float = 2.5,
        output_format: str = OUTPUT_FORMAT,
        prompt_influence: float = 0.6,
        model_id: str = DEFAULT_MODEL,
    ) -> bytes:
        if not self._enabled or not self._api_key:
            raise SFXError("SFX generation disabled or key unavailable")
        if not isinstance(text, str) or not text.strip() or len(text) > 500:
            raise ValueError("Invalid demo prompt")
        if (
            type(duration_seconds) not in (int, float)
            or not math.isfinite(duration_seconds)
            or not 0.5 <= duration_seconds <= 5
        ):
            raise ValueError("Demo sound duration must be 0.5 to 5 seconds")
        if (
            model_id != DEFAULT_MODEL
            or output_format != OUTPUT_FORMAT
            or type(prompt_influence) not in (int, float)
            or not math.isfinite(prompt_influence)
            or not 0 <= prompt_influence <= 1
        ):
            raise ValueError("Unsupported SFX model, output format or prompt influence")

        if not self._lock.acquire(blocking=False):
            raise SFXError("SFX worker busy")
        try:
            cost = math.ceil(duration_seconds * CREDITS_PER_SECOND)
            if cost > self._remaining:
                raise SFXError("SFX credit cap reached")
            now = time.monotonic()
            if self._last_started is not None and (
                now - self._last_started < MIN_INTERVAL_SECONDS
            ):
                raise SFXError("SFX request rate limited")
            # Reserve before attempting request. Even timeout/error may have been billed.
            # Never refund uncertain external attempts, and never automatically retry.
            self._remaining -= cost
            self._last_started = now
            try:
                response = requests.post(
                    ENDPOINT,
                    params={"output_format": OUTPUT_FORMAT},
                    headers={
                        "xi-api-key": self._api_key,
                        "Content-Type": "application/json",
                        "Accept": "audio/mpeg",
                    },
                    json={
                        "text": text,
                        "duration_seconds": duration_seconds,
                        "prompt_influence": prompt_influence,
                        "model_id": DEFAULT_MODEL,
                        "loop": False,
                    },
                    timeout=(5, 15),
                    allow_redirects=False,
                    stream=True,
                )
                with response:
                    if response.status_code != 200:
                        raise SFXError("SFX provider request failed; no retry")
                    content_type = (
                        response.headers.get("Content-Type", "")
                        .split(";", 1)[0]
                        .strip()
                        .lower()
                    )
                    if content_type not in {
                        "audio/mpeg",
                        "audio/mp3",
                        "application/octet-stream",
                    }:
                        raise SFXError("SFX provider returned unsupported media")
                    data = bytearray()
                    for chunk in response.iter_content(chunk_size=8192):
                        if time.monotonic() - now > 25:
                            raise SFXError("SFX provider deadline exceeded")
                        if len(data) + len(chunk) > MAX_RESPONSE_BYTES:
                            raise SFXError("SFX provider response exceeded cap")
                        data.extend(chunk)
                content = bytes(data)
                if not valid_mp3_header(content):
                    raise SFXError("SFX provider returned invalid audio header")
                return content
            except requests.RequestException:
                raise SFXError("SFX transport unavailable; no retry") from None
        finally:
            self._lock.release()
