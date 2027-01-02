"""Offline test isolation: exercise real auth/router contracts with synthetic inputs."""

import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

_BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_BACKEND))

# Config/auth read these at import time. Never import with real provider keys.
os.environ.update(
    {
        "ENVIRONMENT": "test",
        "SUPABASE_JWT_SECRET": "test_supabase_jwt_secret_for_development",
        "SUPABASE_URL": "",
        "SUPABASE_SERVICE_ROLE_KEY": "",
        "SUPABASE_ANON_KEY": "",
        "PETCARE_DATABASE_URL": ":memory:",
        "MURF_API_KEY": "",
        "SARVAM_API_KEY": "",
        "ELEVENLABS_API_KEY": "",
        "DEEPGRAM_API_KEY": "",
        "STRIPE_SECRET_KEY": "",
        "RAZORPAY_KEY_ID": "",
        "RAZORPAY_KEY_SECRET": "",
        "USE_SARVAM_LLM": "false",
        "MODEL_PATH": str(_BACKEND / "models" / "unavailable-test-model.h5"),
        "YAMNET_MODEL_PATH": "",
    }
)

_tmp = tempfile.TemporaryDirectory(prefix="zoolingo-tests-")
os.environ["UPLOAD_DIR"] = _tmp.name + "/uploads"


@pytest.fixture(autouse=True)
def block_network_and_model_loading(monkeypatch):
    """No real model loading, provider HTTP or hosted database in CI tests."""
    import requests
    import urllib.request
    from services.yamnet_classifier import yamnet_classifier

    def no_network(*args, **kwargs):
        raise AssertionError("External network is disabled in unit/API tests")

    def model_unavailable(*args, **kwargs):
        raise RuntimeError("Pretrained model loading disabled in tests")

    monkeypatch.setattr(requests.sessions.Session, "request", no_network)
    monkeypatch.setattr(urllib.request, "urlopen", no_network)
    monkeypatch.setattr(urllib.request, "urlretrieve", no_network)
    monkeypatch.setattr(yamnet_classifier, "_ensure_model", model_unavailable)


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from app import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def auth_headers():
    from jose import jwt

    token = jwt.encode(
        {
            "sub": "fixture-user",
            "email": "fixture@example.com",
            "role": "authenticated",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        },
        os.environ["SUPABASE_JWT_SECRET"],
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}
