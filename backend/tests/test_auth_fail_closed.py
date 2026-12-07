import asyncio
import pytest
from fastapi import HTTPException
import auth

def test_missing_secret_is_fail_closed(monkeypatch):
    monkeypatch.setattr(auth,"SUPABASE_JWT_SECRET",None)
    monkeypatch.setattr(auth,"DEMO_AUTH_ENABLED",False)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(auth.get_current_user(None))
    assert exc.value.status_code==401
