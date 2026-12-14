import httpx
import pytest
from app.ai.client import AIClient, AIError, _AI_SLOTS


def test_client_admission_saturation_and_release(monkeypatch):
    monkeypatch.setenv('MARKETPLACE_AI_TOKEN','x'*32)
    assert _AI_SLOTS.acquire(blocking=False)
    assert _AI_SLOTS.acquire(blocking=False)
    try:
        with pytest.raises(AIError,match='busy'):
            AIClient().health()
    finally:
        _AI_SLOTS.release(); _AI_SLOTS.release()
    def fail(request): raise httpx.ConnectError('offline',request=request)
    for _ in range(3):
        with pytest.raises(AIError,match='unavailable'):
            AIClient(httpx.MockTransport(fail)).health()
    assert _AI_SLOTS.acquire(blocking=False)
    assert _AI_SLOTS.acquire(blocking=False)
    _AI_SLOTS.release(); _AI_SLOTS.release()
