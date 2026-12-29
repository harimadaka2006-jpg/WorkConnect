"""Independent committed MySQL sessions, isolated to test-created job IDs."""
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4
import pytest
from sqlalchemy import select, delete
from app.database.connection import SessionLocal
from app.models.user import User
from app.models.job import Job
from app.models.indexing_task import IndexingTask
from app.repositories import UserRepository, IndexingTaskRepository
from app.repositories.job_embedding_repository import JobEmbeddingRepository
from app.schemas import JobCreateRequest, JobModerationRequest, JobPublishRequest, JobStatusUpdateRequest, JobUpdateRequest
from app.services import JobService
from app.services.indexing_service import IndexingService, LEASE_SECONDS
from app.ai.client import AIOffline, pack_vector

VECTOR=pack_vector([1.]+[0.]*383)


class FakeAI:
    def embed(self,text): return VECTOR


@pytest.fixture
def records():
    users=[]; jobs=[]
    def setup():
        with SessionLocal() as db:
            repo=UserRepository(db)
            def user(admin=False):
                u=repo.create(full_name='Indexing test',email=f'{uuid4().hex}@example.com',password_hash='test-only')
                u.is_admin=admin; users.append(u.id); return u.id
            owner,admin=user(),user(True); db.commit()
            service=JobService(db)
            job=service.create_job(owner,JobCreateRequest(title='Farm workers needed',description='Workers required for seasonal harvesting.',wage_amount='600',wage_type='daily',location='Test city'))
            jobs.append(job.id)
            service.moderate_job(admin,job.id,JobModerationRequest(moderation_status='approved',expected_content_hash=job.content_hash))
            job=service.publish_job(owner,job.id,JobPublishRequest())
            return owner,admin,job
    try: yield setup
    finally:
        with SessionLocal() as db:
            if jobs:
                db.execute(delete(IndexingTask).where(IndexingTask.job_id.in_(jobs)))
                db.execute(delete(Job).where(Job.id.in_(jobs)))
            if users: db.execute(delete(User).where(User.id.in_(users)))
            db.commit()


def worker(job,**kwargs):
    return IndexingService(client=FakeAI(),job_ids=[job.id],**kwargs)


def task_state(job_id):
    with SessionLocal() as db:
        task=db.scalar(select(IndexingTask).where(IndexingTask.job_id==job_id).order_by(IndexingTask.id.desc()).limit(1))
        return task.status,task.attempts


def test_worker_stores_embedding(records):
    _,_,j=records(); w=worker(j)
    assert w.process_one()
    with SessionLocal() as db:
        embedding=JobEmbeddingRepository(db).get(j.id)
        assert embedding.embedding==VECTOR and embedding.content_hash==j.content_hash
    assert task_state(j.id)==('completed',1)


def test_worker_delete_after_close(records):
    owner,_,j=records(); w=worker(j); assert w.process_one()
    with SessionLocal() as db:
        JobService(db).change_job_status(owner,j.id,JobStatusUpdateRequest(status='closed'))
    assert w.process_one()
    with SessionLocal() as db: assert JobEmbeddingRepository(db).get(j.id) is None
    assert task_state(j.id)==('completed',1)


def test_stale_result_cannot_overwrite_new_publication(records):
    owner,admin,j=records(); w=worker(j); claim=w.claim(); assert claim is not None
    with SessionLocal() as db:
        s=JobService(db)
        changed=s.update_job(owner,j.id,JobUpdateRequest(title='Different farm workers needed'))
        s.moderate_job(admin,j.id,JobModerationRequest(moderation_status='approved',expected_content_hash=changed.content_hash))
        newer=s.publish_job(owner,j.id,JobPublishRequest())
    assert w.finish(claim,VECTOR)=='cancelled'
    assert w.process_one()
    with SessionLocal() as db: assert JobEmbeddingRepository(db).get(j.id).content_hash==newer.content_hash


def test_lease_reclaim_blocks_old_owner(records):
    _,_,j=records(); now=[datetime.now(timezone.utc).replace(tzinfo=None,microsecond=0)]
    w=worker(j,clock=lambda:now[0]); old=w.claim(); assert old is not None
    now[0]+=timedelta(seconds=LEASE_SECONDS+1)
    new=w.claim(); assert new is not None and old.token!=new.token
    assert w.finish(old,VECTOR)=='lost_lease'
    assert w.finish(new,VECTOR)=='completed'
    assert task_state(j.id)==('completed',2)


def test_retry_limit(records):
    _,_,j=records(); now=[datetime.now(timezone.utc).replace(tzinfo=None,microsecond=0)]
    class Fails:
        def embed(self,text): raise RuntimeError('simulated failure')
    w=IndexingService(client=Fails(),job_ids=[j.id],clock=lambda:now[0])
    assert w.process_one() and task_state(j.id)==('pending',1)
    assert not w.process_one()
    now[0]+=timedelta(seconds=60); assert w.process_one()
    assert task_state(j.id)==('pending',2)
    now[0]+=timedelta(seconds=60); assert w.process_one()
    assert task_state(j.id)==('failed',3)
    assert not w.process_one()


def test_reconcile_missing_vector(records):
    _,_,j=records(); w=worker(j); assert w.process_one()
    with SessionLocal() as db:
        JobEmbeddingRepository(db).delete_all(j.id); db.commit()
    assert w.reconcile()['queued']==1
    assert w.reconcile()['queued']==0
    assert w.process_one()
    with SessionLocal() as db: assert JobEmbeddingRepository(db).get(j.id) is not None


def test_concurrent_claim(records):
    _,_,j=records(); barrier=Barrier(2,timeout=10)
    def claim():
        barrier.wait(); return worker(j).claim()
    with ThreadPoolExecutor(max_workers=2) as pool:
        a=pool.submit(claim); b=pool.submit(claim)
        claims=[c for c in (a.result(timeout=90),b.result(timeout=90)) if c is not None]
    assert len(claims)==1
    assert worker(j).finish(claims[0],VECTOR)=='completed'


def test_close_while_embedding_in_progress(records):
    owner,_,j=records(); w=worker(j); claim=w.claim(); assert claim is not None
    with SessionLocal() as db:
        JobService(db).change_job_status(owner,j.id,JobStatusUpdateRequest(status='closed'))
    assert w.finish(claim,VECTOR)=='cancelled'
    assert w.process_one()
    with SessionLocal() as db: assert JobEmbeddingRepository(db).get(j.id) is None


def test_job_published_while_ai_is_off_is_indexed_when_it_returns(records):
    _,_,j=records(); now=[datetime.now(timezone.utc).replace(tzinfo=None,microsecond=0)]
    class Switch:
        on=False
        def embed(self,text):
            if not self.on: raise AIOffline()
            return VECTOR
    ai=Switch(); w=IndexingService(client=ai,job_ids=[j.id],clock=lambda:now[0])
    for _ in range(20):
        assert w.process_one() and task_state(j.id)==('pending',0)
        assert not w.process_one()  # Waits instead of trying again at once.
        now[0]+=timedelta(minutes=5)
    ai.on=True
    assert w.process_one() and task_state(j.id)==('completed',1)
    with SessionLocal() as db: assert JobEmbeddingRepository(db).get(j.id).embedding==VECTOR


def test_already_failed_job_is_recovered(records):
    owner,_,j=records()
    with SessionLocal() as db:
        task=db.scalar(select(IndexingTask).where(IndexingTask.job_id==j.id))
        task.status='failed'; task.attempts=3; db.commit()
    w=worker(j); assert not w.process_one()
    assert w.requeue_failed()==1
    assert w.requeue_failed()==0  # Already queued.
    assert w.process_one() and task_state(j.id)==('completed',1)
    assert w.requeue_failed()==0


def test_closed_failed_job_is_not_recovered(records):
    owner,_,j=records()
    with SessionLocal() as db:
        JobService(db).change_job_status(owner,j.id,JobStatusUpdateRequest(status='closed'))
        task=db.scalar(select(IndexingTask).where(IndexingTask.job_id==j.id).order_by(IndexingTask.id.desc()).limit(1))
        task.status='failed'; task.attempts=3; db.commit()
    assert worker(j).requeue_failed()==0
