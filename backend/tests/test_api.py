import pytest
from fastapi.testclient import TestClient
import os
import sys
from jose import jwt
from datetime import datetime, timezone, timedelta
from unittest.mock import patch

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as app_module
from app import app

client = TestClient(app)

# Use a fixed test secret for deterministic auth in tests
os.environ["AUTH_SECRET_KEY"] = "test_secret_key_for_development"
os.environ["SUPABASE_JWT_SECRET"] = "test_supabase_jwt_secret_for_development"

# Mock TTS to return dummy audio bytes so tests can verify conversion consumption
MOCK_AUDIO_BYTES = b"fake_audio_bytes"


def mock_generate_tts_audio(text, speaker=None, language=None):
    """Mock TTS that returns dummy audio bytes."""
    return MOCK_AUDIO_BYTES


# Apply the mock to the app module's generate_tts_audio function
app_module.generate_tts_audio = mock_generate_tts_audio


def make_supabase_jwt(user_id: str, email: str = "test@example.com") -> str:
    """Create a mock Supabase Auth JWT for testing."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "iat": now,
        "exp": now + timedelta(hours=1),
        "role": "authenticated",
    }
    return jwt.encode(payload, os.environ["SUPABASE_JWT_SECRET"], algorithm="HS256")


def get_auth_headers(email="test@example.com"):
    """Create auth headers with a mock Supabase JWT."""
    user_id = "user_" + str(abs(hash(email)))[:16]
    token = make_supabase_jwt(user_id, email)
    return {"Authorization": f"Bearer {token}"}, user_id


def test_root_endpoint():
    """Test root endpoint returns correct response"""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "active"
    assert "message" in data
    assert "version" in data


def test_health_check():
    """Test health check endpoint"""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == ("degraded" if "degraded" in data["services"].values() else "healthy")
    assert "services" in data
    assert "timestamp" in data


def test_config_endpoint():
    """Test configuration endpoint"""
    response = client.get("/api/config")
    assert response.status_code == 200
    data = response.json()
    assert "environment" in data
    assert "max_upload_size_mb" in data
    assert "allowed_extensions" in data


def test_auth_me():
    """Test get current user profile with valid Supabase JWT"""
    headers, user_id = get_auth_headers("meuser@example.com")
    resp = client.get("/auth/me", headers=headers)
    assert resp.status_code == 200, f"Me failed: {resp.text}"
    data = resp.json()
    assert data["id"] == user_id
    assert data["plan"] == "free"
    assert data["conversions_used"] == 0


def test_auth_me_unauthenticated():
    """Test /auth/me without token returns 401"""
    resp = client.get("/auth/me")
    assert resp.status_code == 401


def test_auth_me_invalid_token():
    """Test /auth/me with invalid token returns 401"""
    resp = client.get("/auth/me", headers={"Authorization": "Bearer invalid_token"})
    assert resp.status_code == 401


def test_process_audio_requires_auth():
    """Test process-audio without auth returns 401"""
    wav_header = (
        b"RIFF" + (36).to_bytes(4, "little") + b"WAVE" + b"fmt "
        + (16).to_bytes(4, "little") + (1).to_bytes(2, "little") + (1).to_bytes(2, "little")
        + (22050).to_bytes(4, "little") + (44100).to_bytes(4, "little")
        + (2).to_bytes(2, "little") + (16).to_bytes(2, "little")
        + b"data" + (0).to_bytes(4, "little")
    )
    files = {"file": ("test.wav", wav_header, "audio/wav")}
    response = client.post("/api/process-audio", files=files)
    assert response.status_code == 401


def _synthetic_pcm_wav():
    """Synthetic non-silent waveform for the mocked API flow, not a real animal sample."""
    import io, wave, struct, math
    out=io.BytesIO()
    rate=16000
    with wave.open(out,"wb") as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h",int(4000*math.sin(2*math.pi*440*i/rate))) for i in range(rate)))
    return out.getvalue()

@patch('app.load_and_preprocess_audio', side_effect=lambda path: __import__('services.audio_processor', fromlist=['_generate_mock_features'])._generate_mock_features(path))
def test_process_audio_valid_mock(mock_features, monkeypatch):
    monkeypatch.setattr('app.experimental_audio_enabled', lambda: True)
    """Test process audio with valid mock audio file (authenticated)"""
    headers, _ = get_auth_headers("audio_user@example.com")

    # Create a minimal WAV file header (44 bytes)
    wav_header = _synthetic_pcm_wav()

    files = {"file": ("test.wav", wav_header, "audio/wav")}
    response = client.post("/api/process-audio", files=files, headers=headers)

    # Should succeed even with mock data
    assert response.status_code == 200, f"Process failed: {response.text}"
    data = response.json()
    assert data["status"] == "success"
    assert "data" in data
    assert "animal" in data["data"]
    assert "emotion" in data["data"]
    assert "translation" in data["data"]
    assert "confidence" in data["data"]
    assert "conversions_used" in data["data"]
    assert data["data"]["conversions_used"] == 1


@patch('app.load_and_preprocess_audio', side_effect=lambda path: __import__('services.audio_processor', fromlist=['_generate_mock_features'])._generate_mock_features(path))
def test_process_audio_consumes_quota(mock_features, monkeypatch):
    monkeypatch.setattr('app.experimental_audio_enabled', lambda: True)
    """Test that free tier users are blocked after 2 conversions"""
    headers, _ = get_auth_headers("quota_user@example.com")

    wav_header = _synthetic_pcm_wav()

    # First conversion
    resp1 = client.post(
        "/api/process-audio", files={"file": ("test.wav", wav_header, "audio/wav")}, headers=headers
    )
    assert resp1.status_code == 200, f"First conversion failed: {resp1.text}"
    assert resp1.json()["data"]["conversions_used"] == 1

    # Second conversion
    resp2 = client.post(
        "/api/process-audio", files={"file": ("test.wav", wav_header, "audio/wav")}, headers=headers
    )
    assert resp2.status_code == 200, f"Second conversion failed: {resp2.text}"
    assert resp2.json()["data"]["conversions_used"] == 2

    # Third conversion should be blocked
    resp3 = client.post(
        "/api/process-audio", files={"file": ("test.wav", wav_header, "audio/wav")}, headers=headers
    )
    assert resp3.status_code == 403, f"Third conversion should be blocked: {resp3.text}"
    assert "exhausted" in resp3.json()["detail"].lower()


def test_process_audio_invalid_extension():
    """Test process audio with invalid file extension (authenticated)"""
    headers, _ = get_auth_headers("ext_user@example.com")
    files = {"file": ("test.txt", b"fake content", "text/plain")}
    response = client.post("/api/process-audio", files=files, headers=headers)
    assert response.status_code == 400
    assert "Invalid file type" in response.json()["detail"]


def test_process_audio_no_file():
    """Test process audio endpoint without file (authenticated)"""
    headers, _ = get_auth_headers("nofile_user@example.com")
    response = client.post("/api/process-audio", headers=headers)
    assert response.status_code == 422  # Unprocessable Entity


# ---------------------------------------------------------------------------
# Billing tests
# ---------------------------------------------------------------------------

def test_billing_plans():
    """Test listing subscription plans"""
    response = client.get("/billing/plans")
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 3  # free, pro, premium
    plan_ids = {p["id"] for p in data}
    assert "free" in plan_ids
    assert "pro" in plan_ids
    assert "premium" in plan_ids

    # Verify free plan details
    free_plan = next(p for p in data if p["id"] == "free")
    assert free_plan["price_monthly_inr"] == 0
    assert free_plan["conversion_quota"] == 2

    # Verify Pro plan details
    pro_plan = next(p for p in data if p["id"] == "pro")
    assert pro_plan["price_monthly_inr"] == 599

    # Verify Premium plan details
    premium_plan = next(p for p in data if p["id"] == "premium")
    assert premium_plan["price_monthly_inr"] == 1599


def test_billing_me():
    """Test getting current user's billing info"""
    headers, _ = get_auth_headers("billing_user@example.com")
    response = client.get("/billing/me", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["plan"] == "free"
    assert data["conversion_quota"] == 2
    assert data["conversions_used"] == 0
    assert data["conversions_remaining"] == 2


def test_billing_usage():
    """Test usage endpoint"""
    headers, _ = get_auth_headers("usage_user@example.com")
    response = client.get("/billing/usage", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["plan"] == "free"
    assert data["conversions_used"] == 0
    assert data["conversion_quota"] == 2
    assert data["conversions_remaining"] == 2
    assert data["allowed"] is True


def test_billing_checkout_requires_auth():
    """Test checkout endpoint requires authentication"""
    response = client.post(
        "/billing/checkout",
        json={
            "plan": "pro",
            "success_url": "https://example.com/success",
            "cancel_url": "https://example.com/cancel",
        },
    )
    assert response.status_code == 401


def test_billing_checkout_free_plan_rejected():
    """Test that upgrading to free plan is rejected"""
    headers, _ = get_auth_headers("checkout_user@example.com")
    response = client.post(
        "/billing/checkout",
        json={
            "plan": "free",
            "success_url": "https://example.com/success",
            "cancel_url": "https://example.com/cancel",
        },
        headers=headers,
    )
    assert response.status_code == 400


def test_billing_checkout_unknown_plan():
    """Test checkout with unknown plan"""
    headers, _ = get_auth_headers("checkout_user2@example.com")
    response = client.post(
        "/billing/checkout",
        json={
            "plan": "nonexistent",
            "success_url": "https://example.com/success",
            "cancel_url": "https://example.com/cancel",
        },
        headers=headers,
    )
    assert response.status_code == 400


def test_billing_checkout_no_stripe_key():
    """Test checkout fails gracefully when Stripe not configured"""
    headers, _ = get_auth_headers("checkout_user3@example.com")
    response = client.post(
        "/billing/checkout",
        json={
            "plan": "pro",
            "success_url": "https://example.com/success",
            "cancel_url": "https://example.com/cancel",
        },
        headers=headers,
    )
    # Without STRIPE_SECRET_KEY, Stripe adapter raises ValueError -> 400
    assert response.status_code == 400


def test_billing_cancel_no_subscription():
    """Test cancel subscription when none exists"""
    headers, _ = get_auth_headers("cancel_user@example.com")
    response = client.post("/billing/cancel", headers=headers)
    assert response.status_code == 400


def test_reject_corrupt_wav_before_inference():
    headers, _=get_auth_headers("corrupt_wav_user@example.com")
    response=client.post("/api/process-audio",files={"file":("bad.wav",b"not a wav","audio/wav")},headers=headers)
    assert response.status_code==400
    assert "WAV" in response.json()["detail"]

@patch('app.load_and_preprocess_audio', return_value={"test": True})
def test_real_upload_abstains_without_validated_model(mock_features, monkeypatch):
    monkeypatch.delenv("ZOO_EXPERIMENTAL_AUDIO", raising=False)
    headers, _ = get_auth_headers("research_gate_test@example.com")
    response = client.post("/api/process-audio", files={"file": ("test.wav", _synthetic_pcm_wav(), "audio/wav")}, headers=headers)
    assert response.status_code == 503
    assert "Validated animal emotion inference" in response.json()["detail"]

def test_experimental_mode_is_development_only(monkeypatch):
    from app import experimental_audio_enabled
    monkeypatch.setenv("ZOO_EXPERIMENTAL_AUDIO", "true")
    monkeypatch.setenv("ENVIRONMENT", "production")
    assert not experimental_audio_enabled()
    monkeypatch.setenv("ENVIRONMENT", "development")
    assert experimental_audio_enabled()
