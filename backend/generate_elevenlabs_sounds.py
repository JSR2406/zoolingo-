#!/usr/bin/env python3
"""Plan a local SFX v3 demonstration batch; execution is explicitly opt-in.

No web endpoint calls this CLI. A failed request may have consumed credits.
Check the actual account allowance and terms before enabling execution.
"""
import argparse
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time

from config import config
from services.elevenlabs_demo import (
    DEMO_DURATION,
    all_sounds,
    checked_demo_asset,
    synthetic_manifest,
)
from services.elevenlabs_sfx import (
    CREDITS_PER_SECOND,
    MAX_BUDGET_CREDITS,
    MIN_INTERVAL_SECONDS,
    ElevenLabsSFX,
    SFXError,
)


def check_decodable(content):
    """Validate one bounded MP3 clip, not animal sound or prompt fidelity."""
    import av

    frames = 0
    elapsed = 0.0
    try:
        with av.open(io.BytesIO(content), format="mp3") as container:
            if len(container.streams.audio) != 1:
                return False
            for frame in container.decode(audio=0):
                if frame.sample_rate <= 0:
                    return False
                frames += 1
                elapsed += frame.samples / frame.sample_rate
                if elapsed > 5 or frames > 1000:
                    return False
        return 0.5 <= elapsed <= 5 and frames > 0
    except Exception:
        return False


def atomic_write(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp_path = Path(stream.name)
        try:
            stream.write(content)
        except Exception:
            temp_path.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--credit-budget", type=int, default=0)
    parser.add_argument("--species", choices=["dog", "cat"])
    args = parser.parse_args(argv)

    out_dir = Path(config.ELEVENLABS_DEMO_DIR)
    sounds = [
        item
        for item in all_sounds()
        if not args.species or item["species"] == args.species
    ]
    # Never overwrite a verified existing asset, even on execution.
    pending = [
        item
        for item in sounds
        if checked_demo_asset(out_dir, item["filename"]) is None
    ]
    planned = int(len(pending) * DEMO_DURATION * CREDITS_PER_SECOND)
    print(f"Pending demo clips: {len(pending)}; estimated credits: {planned}")
    if not args.execute or not pending:
        print("No provider request made.")
        return 0
    if not 0 < planned <= args.credit_budget <= MAX_BUDGET_CREDITS:
        print("Explicit sufficient credit budget required; no provider request made.")
        return 2

    client = ElevenLabsSFX(
        api_key=config.ELEVENLABS_API_KEY,
        enabled=True,
        budget_credits=args.credit_budget,
    )
    if not client.configured:
        print("Generation disabled or provider key unavailable; no request made.")
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)
    # Single operator CLI per directory. No stale-lock auto-removal after a crash;
    # inspect actual usage/partial results before resuming.
    lock_path = out_dir / ".generation.lock"
    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        print("Batch directory busy; no provider request made.")
        return 2
    os.close(fd)
    try:
        for item in pending:
            path = out_dir / item["filename"]
            if checked_demo_asset(out_dir, item["filename"]) is not None:
                continue
            try:
                content = client.generate_sound_effect(
                    text=item["prompt"], duration_seconds=DEMO_DURATION
                )
                if not check_decodable(content):
                    raise SFXError("Invalid generated clip")
                manifest = json.dumps(
                    synthetic_manifest(content), sort_keys=True
                ).encode("utf-8")
                atomic_write(path, content)
                atomic_write(path.with_suffix(".json"), manifest)
                print(f"Completed synthetic demo clip {item['filename']}")
            except (SFXError, OSError, ValueError):
                print("Generation stopped. Check actual credit usage; no retry.")
                return 1
            time.sleep(MIN_INTERVAL_SECONDS)
    finally:
        lock_path.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
