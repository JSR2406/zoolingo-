"""Allowlisted, provenance-labelled synthetic dog/cat sound-effect examples.

The prompt labels are audible event descriptions, not animal emotions
or ground-truth labels. Never train on or imply independently validated
animal behavior from these generated samples.
"""
import hashlib
import json
from pathlib import Path

from services.elevenlabs_sfx import (
    DEFAULT_MODEL,
    MAX_RESPONSE_BYTES,
    OUTPUT_FORMAT,
    valid_mp3_header,
)

DEMO_DURATION = 2.5
SYNTHETIC_NOTICE = (
    "AI-generated sound effect, not a real animal recording or evidence "
    "of animal emotion, intent, language or health."
)
SOUND_PROMPTS = {
    "dog": {
        "short-barks": "Two short isolated dog barks, quiet room, no human speech",
        "whimpers": "Soft high pitched dog whimpers, no human speech",
        "yelps": "Brief dog yelping sounds, isolated, no human speech",
        "rapid-barks": "Rapid series of short dog barks, no human speech",
        "repeated-barks": "Repeated separated dog barks, no human speech",
        "growls": "Low dog growling sounds, isolated, no human speech",
    },
    "cat": {
        "meows": "Several isolated cat meows, no human speech",
        "yowls": "A drawn-out cat yowling sound, no human speech",
        "hisses": "Short cat hissing sound, no human speech",
        "chirps": "Brief cat chirping and trilling sounds, no human speech",
        "repeated-meows": "Repeated short cat meows, no human speech",
        "growls": "Low cat growling sound, no human speech",
    },
}


def all_sounds():
    return [
        {
            "species": species,
            "animal": species.capitalize(),
            "event": event,
            "label": event.replace("-", " ").capitalize(),
            "filename": f"{species}_{event}.mp3",
            "prompt": prompt,
        }
        for species, events in SOUND_PROMPTS.items()
        for event, prompt in events.items()
    ]


def synthetic_manifest(content: bytes) -> dict:
    """Operator-generated metadata; not proof of provider or biometric origin."""
    return {
        "synthetic": True,
        "provider": "ElevenLabs",
        "model_id": DEFAULT_MODEL,
        "output_format": OUTPUT_FORMAT,
        "requested_duration_seconds": DEMO_DURATION,
        "sha256": hashlib.sha256(content).hexdigest(),
        "use": "demo_only",
    }


def checked_demo_asset(directory, filename):
    """Return a safe pair of bytes and metadata, or None.

    Never follow symlinks or expose arbitrary files. Legacy/unproven assets
    remain unavailable; generated output is not used as model ground truth.
    """
    if filename not in {s["filename"] for s in all_sounds()}:
        return None
    path = Path(directory) / filename
    manifest_path = path.with_suffix(".json")
    try:
        if path.is_symlink() or manifest_path.is_symlink():
            return None
        if (
            not path.is_file()
            or not manifest_path.is_file()
            or not 0 < path.stat().st_size <= MAX_RESPONSE_BYTES
            or not 0 < manifest_path.stat().st_size <= 2048
        ):
            return None
        with path.open("rb") as stream:
            content = stream.read(MAX_RESPONSE_BYTES + 1)
        with manifest_path.open("rb") as stream:
            manifest = json.loads(stream.read(2049))
        if (
            len(content) > MAX_RESPONSE_BYTES
            or not valid_mp3_header(content)
            or manifest != synthetic_manifest(content)
        ):
            return None
        return content, manifest
    except (OSError, ValueError, TypeError):
        return None
