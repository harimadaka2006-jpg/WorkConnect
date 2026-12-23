"""Exercise real marketplace DB + API with deterministic injected AI transport."""
from uuid import uuid4
from datetime import datetime, timezone, timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.main import app
from app.database.connection import engine, get_db
from app.core.security import create_access_token
from app.repositories import UserRepository, JobRepository, InteractionRepository
from app.repositories.job_embedding_repository import JobEmbeddingRepository
from app.schemas import JobCreateRequest, JobModerationRequest, JobPublishRequest, JobStatusUpdateRequest, ApplicationCreateRequest
from app.services import JobService, ApplicationService, EngagementService
from app.models.skill import Skill
from app.models.user_skill import UserSkill
from app.services.ai_service import AIService
from app.schemas.ai import AISearchRequest, AIFilters
from app.ai.client import AIError, Ranking, Hit, Classification, Screening, Flag, Transcript, pack_vector
from app.api.v1.endpoints.ai import get_ai_service

BASE='/api/v1'
VECTOR=pack_vector([1.]+[0.]*383)


class FakeAI:
    def __init__(self): self.body=None
    def rank(self, body):
        self.body=body
        return Ranking(normalized_query=body['query'],hits=[Hit(id=d['id'],content_hash=d['content_hash'],ranking_score=.9,reranker_score=.9) for d in body['documents'][:body['top_k']]])
    def recommend(self, body):
        self.body=body
        return Ranking(hits=[Hit(id=d['id'],content_hash=d['content_hash'],ranking_score=.9) for d in body['documents'] if d['id'] not in body['exclude_ids']][:body['top_k']])
    def classify(self, title, description):
        return Classification(category='Agriculture',method='occupation_rules',needs_confirmation=False,evidence={'Agriculture':['farm']})
    def risk(self,title,description,prior):
        return Screening(review_priority='high_review',rule_score=5,flags=[Flag(code='credential_request',weight=5,evidence='share your OTP')])
    def transcribe(self,audio,language):
        return Transcript(transcript='Paddy harvesting',language=language,speech_model='indic-conformer-rnnt' if language in ('te','hi') else 'whisper-small')


@pytest.fixture
def db():
    connection=engine.connect(); transaction=connection.begin()
    session=Session(bind=connection,join_transaction_mode='create_savepoint')
    try: yield session
    finally:
        session.close()
        if transaction.is_active: transaction.rollback()
        connection.close()


@pytest.fixture
def world(db):
    def user(admin=False):
        u=UserRepository(db).create(full_name='AI test user',email=f'{uuid4().hex}@example.com',password_hash='test-only')
        u.is_admin=admin; uid=u.id; db.commit(); return uid
    employer,worker,admin=user(),user(),user(True)
    city=f'AI-{uuid4().hex}'
    def job(publish=True, indexed=True, owner=employer):
        s=JobService(db)
        j=s.create_job(owner,JobCreateRequest(title='Paddy harvesting workers',description='Farm workers required to harvest rice crops.',wage_amount='600',wage_type='daily',location=city,city=city,workers_required=3))
        if publish:
            s.moderate_job(admin,j.id,JobModerationRequest(moderation_status='approved',expected_content_hash=j.content_hash))
            j=s.publish_job(owner,j.id,JobPublishRequest())
            if indexed:
                JobEmbeddingRepository(db).upsert(j.id,j.content_hash,VECTOR); db.commit()
        return j
    return dict(employer=employer,worker=worker,admin=admin,city=city,job=job,user=user)


@pytest.fixture
def fake(): return FakeAI()


@pytest.fixture
def client(db,fake):
    previous=app.dependency_overrides.copy()
    def override_db():
        try: yield db
        except Exception: db.rollback(); raise
    app.dependency_overrides[get_db]=override_db
    app.dependency_overrides[get_ai_service]=lambda: AIService(db,fake)
    try:
        with TestClient(app) as c: yield c
    finally:
        app.dependency_overrides.clear();app.dependency_overrides.update(previous)


def headers(uid): return {'Authorization':'Bearer '+create_access_token(uid)}


def test_search_public_and_indexed_only(db,world,client,fake):
    good=world['job'](); world['job'](indexed=False); world['job'](publish=False)
    world['job'](owner=world['worker'])
    r=client.post(BASE+'/ai/search',headers=headers(world['worker']),json={'query':'paddy','city':world['city']})
    assert r.status_code==200,r.text
    body=r.json(); assert body['count']==1 and body['items'][0]['job']['id']==good.id
    assert body['unindexed_candidates']==1 and body['indexed_candidates']==1
    assert 'risk_reason' not in body['items'][0]['job']
    assert r.headers['Cache-Control']=='no-store'
    assert InteractionRepository(db).list_by_user(world['worker'],interaction_type='search')[1]==1


def test_closed_and_expired_jobs_excluded(db,world,fake):
    good=world['job'](); closed=world['job'](); expired=world['job']()
    JobService(db).change_job_status(world['employer'],closed.id,JobStatusUpdateRequest(status='closed'))
    repo=JobRepository(db); repo.update_lifecycle(repo.get_by_id(expired.id),{'expires_at':datetime.now(timezone.utc)-timedelta(days=1)}); db.commit()
    result=AIService(db,fake).search(world['worker'],AISearchRequest(query='farm',city=world['city']))
    assert [item.job.id for item in result.items]==[good.id]


def test_stale_hash_is_not_indexed(db,world,fake):
    j=world['job'](); emb=JobEmbeddingRepository(db).get(j.id); emb.content_hash='f'*64; db.commit()
    result=AIService(db,fake).search(world['worker'],AISearchRequest(query='farm',city=world['city']))
    assert result.count==0 and result.unindexed_candidates==1


def test_recheck_after_inference(db,world,fake):
    j=world['job']()
    class ClosesJob(FakeAI):
        def rank(self,body):
            ranking=super().rank(body)
            JobService(db).change_job_status(world['employer'],j.id,JobStatusUpdateRequest(status='closed'))
            return ranking
    result=AIService(db,ClosesJob()).search(world['worker'],AISearchRequest(query='farm',city=world['city']))
    assert result.count==0


def test_untrusted_ranking_ids_rejected(db,world):
    world['job']()
    class InventsID(FakeAI):
        def rank(self,body): return Ranking(hits=[Hit(id=9223372036854775807,content_hash='a'*64,ranking_score=.9)])
    with pytest.raises(AIError):
        AIService(db,InventsID()).search(world['worker'],AISearchRequest(query='farm',city=world['city']))
    assert InteractionRepository(db).list_by_user(world['worker'],interaction_type='search')[1]==0


def test_recommendation_actual_application_and_unsave(db,world,fake):
    a=world['job'](); b=world['job'](); c=world['job'](); uid=world['worker']
    EngagementService(db).save_job(uid,a.id)
    EngagementService(db).unsave_job(uid,a.id)
    ApplicationService(db).apply_for_job(uid,b.id,ApplicationCreateRequest())
    result=AIService(db,fake).recommend(uid,AIFilters(city=world['city']))
    assert {item.job.id for item in result.items}=={a.id,c.id}
    assert b.id in fake.body['exclude_ids']
    assert not any(e['kind']=='save' and e.get('job_id')==a.id for e in fake.body['history'])


def test_screening_is_admin_only(db,world,client):
    draft=world['job'](publish=False)
    path=f'{BASE}/admin/jobs/{draft.id}/screen'
    assert client.post(path,headers=headers(world['worker'])).status_code==403
    r=client.post(path,headers=headers(world['admin']))
    assert r.status_code==200,r.text
    assert r.json()['job']['moderation_status']=='flagged'
    assert r.json()['screening']['rule_score']==5


def test_classification_is_advisory(world,client):
    r=client.post(BASE+'/ai/classify',headers=headers(world['worker']),json={'title':'Paddy harvesting'})
    assert r.status_code==200 and r.json()['advisory_only'] is True
    assert r.json()['suggested_marketplace_category']=='Agriculture'


def test_voice_search_records_one_event(db,world,client):
    world['job']()
    r=client.post(BASE+'/ai/voice-search',params={'language':'te','city':world['city']},headers=headers(world['worker']),content=b'fake audio')
    assert r.status_code==200,r.text
    assert r.json()['language']=='te' and r.json()['count']==1
    assert InteractionRepository(db).list_by_user(world['worker'],interaction_type='voice_search')[1]==1
    assert InteractionRepository(db).list_by_user(world['worker'],interaction_type='search')[1]==0


def test_auth_and_filter_validation(world,client):
    assert client.post(BASE+'/ai/search',json={'query':'farm'}).status_code==401
    assert client.post(BASE+'/ai/search',headers=headers(world['worker']),json={'query':'farm','min_wage':500}).status_code==422
    assert client.post(BASE+'/ai/search',headers=headers(world['worker']),json={'query':'farm','user_id':999}).status_code==422


def test_peer_data_minimal_and_live_bookmarks(db,world,fake):
    a=world['job'](); b=world['job'](); c=world['job']()
    uid=world['worker']; service=EngagementService(db)
    for jid in (a.id,b.id): service.save_job(uid,jid)
    peers=[world['user'](),world['user']()]
    for peer in peers:
        for jid in (a.id,b.id,c.id): service.save_job(peer,jid)
    service.unsave_job(peers[0],c.id)
    AIService(db,fake).recommend(uid,AIFilters(city=world['city']))
    rows=fake.body['peers']
    assert len({r['peer'] for r in rows})==2
    assert sum(r['job_id']==c.id for r in rows)==1
    assert all(set(r)=={'peer','job_id','kind','ts'} for r in rows)


def test_recommendation_sends_skill_categories_and_returns_related(db,world,client,fake):
    world['job'](); uid=world['worker']
    skill=Skill(name=f'Skill {uuid4().hex}',category='Security'); db.add(skill); db.flush()
    db.add(UserSkill(user_id=uid,skill_id=skill.id)); db.commit()
    class MarksUnrelated(FakeAI):
        def recommend(self,body):
            self.body=body
            return Ranking(hits=[Hit(id=d['id'],content_hash=d['content_hash'],ranking_score=.5,related=False) for d in body['documents']])
    marks=MarksUnrelated()
    app.dependency_overrides[get_ai_service]=lambda: AIService(db,marks)
    r=client.post(BASE+'/ai/recommendations',headers=headers(uid),json={'city':world['city']})
    assert r.status_code==200,r.text
    assert marks.body['profile_categories']==['Security'] and marks.body['profile_text']==skill.name
    assert [i['related'] for i in r.json()['items']]==[False]
