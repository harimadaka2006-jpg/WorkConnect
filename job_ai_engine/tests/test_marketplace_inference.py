"""Model-free integration tests of real ranking/rule code and HTTP contracts."""
import time
import numpy as np
import pytest
from fastapi.testclient import TestClient
from job_ai_engine.api.inference_api import create_app

TOKEN = 'test-token-'+'x'*32
HEADERS = {'X-AI-Token': TOKEN}


class FakeEncoder:
    device = 'test'
    def encode(self, texts, query=False):
        result = np.zeros((len(texts),384),dtype=np.float32)
        for i,text in enumerate(texts):
            result[i,0 if any(w in text.casefold() for w in ('farm','paddy','harvest')) else 1] = 1.
        return result
    def query(self, text):
        return self.encode([text],True)[0]


class FakeScorer:
    device = 'test'
    def score(self, query, jobs):
        return [.9 if any(w in j['title'].lower() for w in ('farm','paddy','harvest')) else .001 for j in jobs]


@pytest.fixture
def client():
    with TestClient(create_app(encoder=FakeEncoder(),scorer=FakeScorer(),token=TOKEN,
                              indic=lambda audio, lang: ('వరి కోత' if lang=='te' else 'खेती का काम',lang))) as c:
        c.headers.update(HEADERS)
        yield c


@pytest.fixture
def docs():
    encoder = FakeEncoder()
    return [dict(id=i,title=t,description=d,category=cat,wage=600.,wage_type='daily',
                 created_at=time.time(),content_hash=str(i)*64,vector=encoder.encode([t+'. '+d])[0].tolist())
            for i,t,d,cat in [(1,'Paddy farm work','Harvest rice','Agriculture'),
                (2,'Bricklaying','Build a wall','Construction'),(3,'Farm harvesting','Harvest crops','Agriculture')]]


def test_internal_auth(client):
    assert client.get('/health',headers={'X-AI-Token':'wrong'}).status_code == 401
    assert client.get('/health').json()['dimension']==384


def test_embed(client):
    r=client.post('/embed',json={'texts':['farm','construction']})
    assert r.status_code==200
    v=np.asarray(r.json()['vectors']); assert v.shape==(2,384)
    assert np.allclose(np.linalg.norm(v,axis=1),1)


def test_rank_reuses_original_pipeline(client,docs):
    r=client.post('/rank',json={'documents':docs,'query':'paddy farm work','top_k':3})
    assert r.status_code==200
    assert {h['id'] for h in r.json()['hits']}=={1,3}
    assert all(h['reranker_score']>=.01 for h in r.json()['hits'])


def test_occupation_mismatch(client,docs):
    assert client.post('/rank',json={'documents':docs,'query':'pilot'}).json()['hits']==[]


def test_duplicate_ids_and_invalid_vectors(client,docs):
    assert client.post('/rank',json={'documents':[docs[0],docs[0]],'query':'farm'}).status_code==422
    assert client.post('/rank',json={'documents':[dict(docs[0],vector=[0.]*384)],'query':'farm'}).status_code==422


def test_empty_catalog(client):
    assert client.post('/rank',json={'documents':[],'query':'farm'}).json()['hits']==[]
    assert client.post('/recommend',json={'documents':[]}).json()['hits']==[]


def test_recommendation_exclusions(client,docs):
    body=dict(documents=docs,history=[dict(kind='search',query='farm',ts=time.time())],exclude_ids=[1])
    result=client.post('/recommend',json=body).json()['hits']
    assert result[0]['id']==3
    assert 1 not in {h['id'] for h in result}


def test_collaborative_two_peer_support(client,docs):
    now=time.time()
    history=[dict(kind='save',job_id=j,ts=now) for j in (1,2)]
    peers=[dict(peer=p,kind='save',job_id=j,ts=now) for p in ('p1','p2') for j in (1,2,3)]
    result=client.post('/recommend',json=dict(documents=docs,history=history,peers=peers)).json()['hits']
    assert next(h for h in result if h['id']==3)['collaborative_score']>0
    result=client.post('/recommend',json=dict(documents=docs,history=history,peers=peers[:3])).json()['hits']
    assert all(h['collaborative_score']==0 for h in result)


def test_classification_and_risk(client):
    assert client.post('/classify',json={'title':'Paddy harvesting workers'}).json()['category']=='Agriculture'
    risk=client.post('/risk-check',json={'title':'Job','description':'Share your OTP.'}).json()
    assert risk['rule_score']==5 and risk['review_priority']=='high_review'


def test_regional_voice_routing(client):
    result=client.post('/transcribe?language=te',content=b'test-fake-audio')
    assert result.json()=={'transcript':'వరి కోత','language':'te','speech_model':'indic-conformer-rnnt'}
    assert client.post('/transcribe?language=hi',content=b'x').json()['language']=='hi'
    assert client.post('/transcribe',content=b'').status_code==400
