import httpx
import pytest
from app.ai.client import AIClient, AIError, AIOffline, pack_vector, unpack_vector, MODEL_NAME, MODEL_VERSION

VECTOR=[1.]+[0.]*383


def test_vector_roundtrip():
    data=pack_vector(VECTOR)
    assert len(data)==1536
    assert unpack_vector(data)==VECTOR


@pytest.mark.parametrize('vector',[[0.]*384,[float('nan')]*384,[1.]*383])
def test_invalid_vector(vector):
    with pytest.raises(ValueError):
        pack_vector(vector)


def test_embedding_http_contract(monkeypatch):
    monkeypatch.setenv('MARKETPLACE_AI_TOKEN','x'*32)
    def handler(request):
        assert request.url.host=='127.0.0.1' and request.url.port==8002
        assert request.headers['X-AI-Token']=='x'*32
        return httpx.Response(200,json=dict(model_name=MODEL_NAME,model_version=MODEL_VERSION,dimension=384,vectors=[VECTOR]))
    assert AIClient(httpx.MockTransport(handler)).embed('farm')==pack_vector(VECTOR)


def test_bad_model_version(monkeypatch):
    monkeypatch.setenv('MARKETPLACE_AI_TOKEN','x'*32)
    client=AIClient(httpx.MockTransport(lambda r:httpx.Response(200,json=dict(model_name=MODEL_NAME,model_version='wrong',dimension=384,vectors=[VECTOR]))))
    with pytest.raises(AIError):
        client.embed('farm')


def test_missing_token(monkeypatch):
    monkeypatch.delenv('MARKETPLACE_AI_TOKEN',raising=False)
    with pytest.raises(AIError):
        AIClient().health()


def test_service_unavailable(monkeypatch):
    monkeypatch.setenv('MARKETPLACE_AI_TOKEN','x'*32)
    def handler(request):
        raise httpx.ConnectError('not available',request=request)
    with pytest.raises(AIError) as exc:
        AIClient(httpx.MockTransport(handler)).health()
    assert exc.value.status==503


@pytest.mark.parametrize('error,offline',[(httpx.ConnectError,True),(httpx.ConnectTimeout,True),(httpx.ReadTimeout,False),(httpx.ReadError,False)])
def test_offline_is_told_apart_from_a_failed_request(monkeypatch,error,offline):
    monkeypatch.setenv('MARKETPLACE_AI_TOKEN','x'*32)
    def handler(request): raise error('x',request=request)
    with pytest.raises(AIError) as exc:
        AIClient(httpx.MockTransport(handler)).embed('farm')
    assert isinstance(exc.value,AIOffline)==offline and exc.value.status==503
