"""Model-free integration tests of real ranking/rule code and HTTP contracts."""
import time
import numpy as np
import pytest
from fastapi.testclient import TestClient
from job_ai_engine.api.inference_api import CachedScorer, create_app, feed_order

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


FIELDS = {'Security': 'guard', 'Transportation': 'driver', 'Agriculture': 'farm', 'Household Services': 'maid'}


class FieldEncoder:
    """One direction per field, all fairly close together, as real E5 vectors are."""
    device = 'test'
    def encode(self, texts, query=False):
        result = np.full((len(texts),384),.1,dtype=np.float32)
        for i,text in enumerate(texts):
            for n,word in enumerate(FIELDS.values()):
                result[i,n] += word in text.casefold()
        return result/np.linalg.norm(result,axis=1,keepdims=True)
    def query(self, text):
        return self.encode([text],True)[0]


class WordScorer:
    device = 'test'
    def __init__(self): self.pairs = 0
    def score(self, query, jobs):
        self.pairs += len(jobs)
        # 'maid' jobs are weak extras for every query.
        return [.9 if any(w in query and w in j['title'] for w in FIELDS.values()) else .1 if 'maid' in j['title']
                else .0001 for j in jobs]


@pytest.fixture
def feed():
    scorer = WordScorer()
    encoder = FieldEncoder()
    titles = [('Transportation',f'driver job {n}') for n in range(6)] + [('Security',f'guard job {n}') for n in range(3)] \
        + [('Agriculture','farm job'),('Household Services','maid job')]
    documents = [dict(id=i,title=t,description='Work',category=c,wage=600.,wage_type='daily',created_at=time.time(),
                      content_hash=f'{i:064x}',vector=encoder.encode([t])[0].tolist()) for i,(c,t) in enumerate(titles,1)]
    with TestClient(create_app(encoder=encoder,scorer=scorer,token=TOKEN)) as c:
        c.headers.update(HEADERS)
        def run(**body):
            hits = c.post('/recommend',json=dict(documents=documents,top_k=9,**body)).json()['hits']
            return [(titles[h['id']-1][0],h['related']) for h in hits]
        run.scorer = scorer
        yield run


def searches(*queries, age_days=0):
    return [dict(kind='search',query=q,ts=time.time()-age_days*86400) for q in queries]


GUARD = dict(profile_text='guard services',profile_categories=['Security'])


def test_searches_do_not_bury_profile_skills(feed):
    result = feed(history=searches('driver','car driver','truck driver goods'),**GUARD)
    fields = [f for f,_ in result]
    assert fields[:4]==['Transportation','Security','Transportation','Security']
    assert all(related for _,related in result)


def test_many_searches_still_leave_room_for_skills(feed):
    result = feed(history=searches(*[f'driver {n}' for n in range(40)]),**GUARD)
    assert 'Security' in [f for f,_ in result[:2]]


def test_old_search_ranks_below_skills(feed):
    result = feed(history=searches('driver',age_days=80),**GUARD)
    assert [f for f,_ in result[:4]]==['Security']*3+['Transportation']


def test_unrelated_jobs_come_last_and_are_marked(feed):
    result = feed(history=searches('farm work'),**GUARD)
    assert sorted(result[:4])==[('Agriculture',True)]+[('Security',True)]*3
    assert len(result)==9 and all(not related for _,related in result[4:])


def test_weak_search_results_are_not_recommended(feed):
    assert ('Household Services',False) in feed(history=searches('farm work'),**GUARD)


def test_clicked_field_counts_as_related(feed):
    result = feed(history=[dict(kind='click',job_id=11,ts=time.time())],**GUARD)
    assert ('Household Services',True) in result[:4]
    # Only opening a page is too weak a signal.
    result = feed(history=[dict(kind='view',job_id=11,ts=time.time())],**GUARD)
    assert ('Household Services',True) not in result


def test_unknown_person_has_no_related_marks(feed):
    assert {related for _,related in feed()}=={None}
    assert feed.scorer.pairs==0


def test_feed_reuses_scores_and_limits_new_ones(feed):
    history = searches(*[f'driver {n}' for n in range(12)])
    feed(history=history)
    assert 0<feed.scorer.pairs<=30
    before = feed.scorer.pairs
    feed(history=history)
    assert feed.scorer.pairs==before


def test_score_cache_is_bounded():
    cached = CachedScorer(WordScorer(),size=2)
    jobs = [dict(title=f'guard {n}',description='x') for n in range(4)]
    assert cached.score('guard',jobs)==[.9]*4
    assert len(cached.cache)==2


def test_feed_order_uses_each_job_once():
    scores = {0:.9,1:.8,2:.7,3:.6}
    order = feed_order(scores,{0:1.,1:.5},{0:1.,2:.5},3.)
    assert [i for i,_ in order]==[0,1,2,3]
    assert [related for _,related in order]==[True,True,True,False]
