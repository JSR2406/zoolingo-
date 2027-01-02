"""Mocked provider and local synthetic fixture tests only; no paid requests."""

import io
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests

import app as api
from services.elevenlabs_demo import all_sounds, synthetic_manifest
from services.elevenlabs_sfx import (
    DEFAULT_MODEL,
    ENDPOINT,
    MAX_RESPONSE_BYTES,
    OUTPUT_FORMAT,
    ElevenLabsSFX,
    SFXError,
)


class MockResponse:
    def __init__(self, payload=b"ID3mock-mp3-header", status=200, mime="audio/mpeg"):
        self.status_code = status
        self.headers = {"Content-Type": mime}
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_content(self, chunk_size):
        for i in range(0, len(self.payload), chunk_size):
            yield self.payload[i : i + chunk_size]


def active_client(monkeypatch, credits=100):
    monkeypatch.setenv("ELEVENLABS_SFX_ENABLED", "1")
    return ElevenLabsSFX("fixture-secret-only", enabled=True, budget_credits=credits)


def test_default_and_missing_opt_in_never_call_provider(monkeypatch):
    monkeypatch.delenv("ELEVENLABS_SFX_ENABLED", raising=False)
    client = ElevenLabsSFX("fixture-secret-only", enabled=True, budget_credits=100)
    with pytest.raises(SFXError, match="disabled"):
        client.generate_sound_effect("short barks")
    assert client.remaining_credits == 100


def test_explicit_model_format_duration_budget_no_redirect(monkeypatch):
    client = active_client(monkeypatch)
    calls = []

    def mocked_post(url, **kwargs):
        calls.append((url, kwargs))
        return MockResponse()

    monkeypatch.setattr(requests, "post", mocked_post)
    assert client.generate_sound_effect("short barks") == b"ID3mock-mp3-header"
    assert client.remaining_credits == 0
    assert len(calls) == 1
    url, kwargs = calls[0]
    assert url == ENDPOINT
    assert kwargs["json"]["model_id"] == DEFAULT_MODEL
    assert DEFAULT_MODEL == "eleven_text_to_sound_v3"
    assert kwargs["json"]["duration_seconds"] == 2.5
    assert kwargs["params"] == {"output_format": OUTPUT_FORMAT}
    assert kwargs["timeout"] == (5, 15)
    assert kwargs["allow_redirects"] is False
    assert kwargs["stream"] is True
    with pytest.raises(SFXError, match="credit cap"):
        client.generate_sound_effect("short barks")
    assert len(calls) == 1


@pytest.mark.parametrize(
    "kwargs",
    [
        {"duration_seconds": 6},
        {"duration_seconds": float("nan")},
        {"model_id": "eleven_text_to_sound_v2"},
        {"output_format": "pcm_22050"},
        {"prompt_influence": -1},
    ],
)
def test_invalid_arguments_fail_before_spend(monkeypatch, kwargs):
    client = active_client(monkeypatch)
    with pytest.raises(ValueError):
        client.generate_sound_effect("short barks", **kwargs)
    assert client.remaining_credits == 100


@pytest.mark.parametrize(
    "response",
    [
        MockResponse(b"fixture-secret-only", status=429),
        MockResponse(b"fixture-secret-only", status=302),
        MockResponse(b"fixture-secret-only", mime="application/json"),
        MockResponse(b"not audio"),
        MockResponse(b"ID3" + b"\x00" * MAX_RESPONSE_BYTES),
    ],
)
def test_failed_provider_attempt_reserved_and_redacted(monkeypatch, response, caplog):
    client = active_client(monkeypatch)
    monkeypatch.setattr(requests, "post", lambda *a, **kw: response)
    with pytest.raises(SFXError) as error:
        client.generate_sound_effect("short barks")
    assert "fixture-secret-only" not in str(error.value)
    assert "fixture-secret-only" not in caplog.text
    assert client.remaining_credits == 0


def test_transport_timeout_never_retries(monkeypatch):
    client = active_client(monkeypatch)
    calls = []

    def mocked_post(*a, **kw):
        calls.append(1)
        raise requests.Timeout("fixture-secret-only")

    monkeypatch.setattr(requests, "post", mocked_post)
    with pytest.raises(SFXError, match="transport unavailable") as error:
        client.generate_sound_effect("short barks")
    assert "fixture-secret-only" not in str(error.value)
    assert len(calls) == 1
    assert client.remaining_credits == 0


def test_rate_limit_and_single_flight(monkeypatch):
    client = active_client(monkeypatch, credits=300)
    entered = threading.Event()
    release = threading.Event()

    def mocked_post(*a, **kw):
        entered.set()
        assert release.wait(3)
        return MockResponse()

    monkeypatch.setattr(requests, "post", mocked_post)
    with ThreadPoolExecutor(max_workers=2) as executor:
        future = executor.submit(client.generate_sound_effect, "short barks")
        assert entered.wait(3)
        with pytest.raises(SFXError, match="busy"):
            client.generate_sound_effect("short barks")
        release.set()
        assert future.result(timeout=3).startswith(b"ID3")
    with pytest.raises(SFXError, match="rate limited"):
        client.generate_sound_effect("short barks")
    assert client.remaining_credits == 200


def test_public_synthetic_assets_allowlisted_and_hash_checked(
    client, tmp_path, monkeypatch
):
    monkeypatch.setattr(api.config, "ELEVENLABS_DEMO_DIR", str(tmp_path))
    assert len(all_sounds()) == 12
    name = all_sounds()[0]["filename"]
    path = tmp_path / name
    # Fake MP3 header for manifest/access contracts only. Not playable media.
    content = b"ID3fixture-not-real-audio"
    path.write_bytes(content)
    assert client.get("/api/demo/sounds").json()["total"] == 0
    assert client.get("/elevenlabs/" + name).status_code == 404
    path.with_suffix(".json").write_text(json.dumps(synthetic_manifest(content)))
    listing = client.get("/api/demo/sounds").json()
    assert listing["total"] == 1
    assert listing["sounds"][0]["provenance"]["synthetic"] is True
    assert "not a real animal recording" in listing["sounds"][0]["notice"]
    assert client.get("/elevenlabs/" + name).content == content
    path.write_bytes(content + b"tampered")
    assert client.get("/elevenlabs/" + name).status_code == 404
    (tmp_path / "private.txt").write_text("not a demo")
    assert client.get("/elevenlabs/private.txt").status_code == 404


def test_public_demo_never_generates_speech_or_llm(client, monkeypatch):
    def prohibited(*a, **kw):
        pytest.fail("Public scripted demo must never call an AI provider")

    monkeypatch.setattr(api, "generate_tts_audio", prohibited)
    monkeypatch.setattr(api.llm_translator, "translate", prohibited)
    monkeypatch.setattr(api.config, "MURF_API_KEY", "mock-key")
    response = client.post("/api/demo/dog-happy?language=en-IN")
    assert response.status_code == 200
    output = response.json()["data"]
    assert output["audio_url"] is None
    assert output["emotion"] == "Not assessed"
    assert output["confidence"] is None
    assert client.post("/api/demo/not-a-valid-demo").status_code == 400
    assert client.post("/api/demo/dog-invented").status_code == 404


def test_consent_before_decode_and_no_public_uploads(
    client, auth_headers, monkeypatch, tmp_path
):
    def prohibited(*a, **kw):
        pytest.fail("Unconfirmed rights must not reach decode")

    monkeypatch.setattr(api, "load_and_preprocess_audio", prohibited)
    response = client.post(
        "/api/process-audio",
        headers=auth_headers,
        files={"file": ("private-name.wav", io.BytesIO(b"not audio"), "audio/wav")},
    )
    assert response.status_code == 403
    assert "rights confirmation" in response.json()["detail"]
    assert client.get("/static/private-name.wav").status_code == 404


def test_local_admission_bounds_parallel_and_releases(monkeypatch):
    monkeypatch.setattr(api, "_audio_last", {})
    monkeypatch.setattr(api, "_audio_inflight", set())
    barrier = threading.Barrier(10)

    def attempt(index):
        barrier.wait(timeout=5)
        return api.admit_audio(f"synthetic-user-{index}")

    with ThreadPoolExecutor(max_workers=10) as executor:
        results = list(executor.map(attempt, range(10)))
    assert sum(results) == 2
    assert len(api._audio_inflight) == 2
    for actor in list(api._audio_inflight):
        api.release_audio(actor)
    assert api.admit_audio("after-release") is True
    assert api.admit_audio("after-release") is False
    api.release_audio("after-release")
    for _ in range(5):
        assert api.admit_audio("after-release")
        api.release_audio("after-release")
    assert not api.admit_audio("after-release")


def test_shared_demo_auth_never_enables_upload(client, monkeypatch):
    monkeypatch.setattr(api.audio_auth, "SUPABASE_JWT_SECRET", "")
    response = client.post(
        "/api/process-audio",
        data={"rights_confirmed": "true"},
        files={"file": ("synthetic.wav", b"not audio", "audio/wav")},
    )
    assert response.status_code == 401
