import numpy as np
import pytest
from pathlib import Path
from job_ai_engine.core.engine import JobEngine, BM25, tokens, risk_flags, rrf, distance_km

class FakeEncoder:
    device='test'
    groups=[['farm','paddy','crop','agriculture','harvest','farming','tractor'],['construction','brick','cement','building'],['clean','housekeeping','domestic'],['driver','vehicle'],['electric','wiring']]
    def encode(self,texts,query=False):
        vec=[]
        for t in texts:
            t=t.lower(); x=np.array([float(any(w in t for w in g)) for g in self.groups]+[.01],np.float32)
            # No-match query has distinct vector instead of matching unknown documents.
            if not x[:-1].any(): x[-1]=0
            vec.append(x/max(np.linalg.norm(x),1e-8))
        return np.array(vec,dtype=np.float32).reshape(-1,6)
    def query(self,text): return self.encode([text],True)[0]

@pytest.fixture
def engine():
    e=JobEngine(':memory:',FakeEncoder()); e.seed(Path(__file__).parents[1]/'data/jobs.json'); yield e; e.close()

def test_bm25():
    bm=BM25([tokens('rice harvest rice'),tokens('construction')]); assert bm.score('rice')[0]>bm.score('rice')[1]
    assert tokens('వ్యవసాయ పని')==['వ్యవసాయ','పని']
    assert rrf([[1,2],[2]])[2]>rrf([[1,2],[2]])[1]

def test_search(engine):
    hits=engine.search('agriculture',5); assert hits and hits[0]['category']=='Agriculture'
    assert engine.search('quantum astronaut')==[]
    assert engine.search('   ')==[]
    assert engine.search('paddy',mode='keyword')[0]['id']==1

def test_filters(engine):
    hits=engine.search('agriculture',20,wage_type='daily',min_wage=700); assert hits and all(j['wage']>=700 and j['wage_type']=='daily' for j in hits)
    with pytest.raises(ValueError): engine.search('farm',min_wage=700)
    hits=engine.search('agriculture',20,latitude=16.325,longitude=80.465,radius_km=1); assert hits and all(j['distance_km']<=1 for j in hits)
    assert distance_km(0,0,0,0)==0

def test_update(engine):
    j=dict(engine.jobs[0]); j['status']='CLOSED'; engine.upsert(j)
    assert all(x['id']!=1 for x in engine.search('paddy'))
    j.update(id=99,status='OPEN',post_type='GENERAL'); engine.upsert(j)
    assert all(x['id']!=99 for x in engine.search('paddy'))

def test_feed(engine):
    engine.event('u','search',query='agriculture'); engine.event('u','save',job_id=1); engine.event('u','apply',job_id=1)
    hits=engine.recommend('u',3); assert hits and hits[0]['category']=='Agriculture' and all(j['id']!=1 for j in hits)
    engine.reset('u'); assert engine.recommend('u',3)
    with pytest.raises(ValueError): engine.event('u','save',job_id=9999)

def test_risk():
    assert 'upfront_fee' in risk_flags('Pay a registration fee')
    assert not risk_flags('Harvest crops')

def test_api(engine):
    from fastapi.testclient import TestClient
    from job_ai_engine.api.legacy_api import create_app
    with TestClient(create_app(engine)) as client:
        assert client.get('/health').json()['jobs']==48
        assert client.post('/search',json={'query':'agriculture'}).status_code==200
        assert client.post('/search',json={'query':'farm','min_wage':500}).status_code==422
        assert client.post('/events',json={'user_id':'u','kind':'search','query':'farm'}).status_code==201
        assert client.post('/recommend',json={'user_id':'u'}).status_code==200
