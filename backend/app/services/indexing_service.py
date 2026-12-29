"""Lease-based queue processor. No DB transaction is held during inference."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import logging

from sqlalchemy import select, and_, or_, func
from sqlalchemy.orm import Session
from app.database.connection import SessionLocal
from app.models.indexing_task import IndexingTask
from app.models.job import Job
from app.models.user import User
from app.repositories.job_repository import JobRepository
from app.repositories.indexing_task_repository import IndexingTaskRepository
from app.repositories.job_embedding_repository import JobEmbeddingRepository
from app.services.job_content import calculate_job_content_hash
from app.services.job_lifecycle import JobLifecycle
from app.ai.client import AIClient, AIOffline, unpack_vector

LOG = logging.getLogger(__name__)
LEASE_SECONDS = 600
OFFLINE_RETRY_SECONDS = 15


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


@dataclass(frozen=True)
class Claim:
    task_id: int
    job_id: int
    token: str
    content_hash: str
    operation: str
    text: str | None


class IndexingService:
    def __init__(self, session_factory=SessionLocal, client=None, clock=utc_now, *, job_ids=None):
        self.session_factory = session_factory
        self.client = client if client is not None else AIClient()
        self.clock = clock
        # Optional explicit scope for isolated test/smoke runs.
        self.job_ids = tuple(job_ids) if job_ids is not None else None

    @staticmethod
    def _lock_job(db, job_id):
        # Same account -> job -> dependent-row order as marketplace services.
        owner_id = db.scalar(select(Job.employer_id).where(Job.id == job_id))
        if owner_id is None:
            return None, None
        owner = db.scalar(select(User).where(User.id == owner_id).with_for_update().execution_options(populate_existing=True))
        job = db.scalar(select(Job).where(Job.id == job_id).with_for_update().execution_options(populate_existing=True))
        return job, owner

    @staticmethod
    def _lock_task(db, task_id):
        return db.scalar(select(IndexingTask).where(IndexingTask.id == task_id).with_for_update().execution_options(populate_existing=True))

    @staticmethod
    def _latest_id(db, job_id):
        return db.scalar(select(IndexingTask.id).where(IndexingTask.job_id == job_id).order_by(IndexingTask.id.desc()).limit(1).with_for_update())

    @staticmethod
    def _public(job, owner, now):
        return bool(job is not None and owner is not None and JobLifecycle.is_publicly_available(job, employer_is_active=owner.is_active, now=now.replace(tzinfo=timezone.utc)))

    def _valid(self, db, task, job, owner, now):
        if job is None or self._latest_id(db, task.job_id) != task.id:
            return False
        if task.content_hash != calculate_job_content_hash(job):
            return False
        public = self._public(job, owner, now)
        return (task.operation == 'upsert' and public) or (task.operation == 'delete' and not public)

    @staticmethod
    def _terminal(task, status, now, error=None):
        task.status = status
        task.completed_at = now
        task.locked_at = None
        task.locked_by = None
        task.last_error = error

    def _due(self, task, now):
        return (task.status == 'pending' and task.available_at <= now) or (
            task.status == 'processing' and (task.locked_at is None or task.locked_at <= now-timedelta(seconds=LEASE_SECONDS)))

    def claim(self):
        while True:
            claim, another_page = self._claim_page()
            if claim is not None or not another_page:
                return claim

    def _claim_page(self):
        now = self.clock()
        # Candidate read is deliberately nonlocking; each candidate is rechecked
        # with current locking reads in a fresh session. Never lock task before job.
        with self.session_factory() as db:
            statement = select(IndexingTask.id, IndexingTask.job_id).where(or_(
                and_(IndexingTask.status == 'pending', IndexingTask.available_at <= now),
                and_(IndexingTask.status == 'processing', or_(IndexingTask.locked_at.is_(None), IndexingTask.locked_at <= now-timedelta(seconds=LEASE_SECONDS))),
            ))
            if self.job_ids is not None:
                statement = statement.where(IndexingTask.job_id.in_(self.job_ids))
            candidates = db.execute(statement.order_by(IndexingTask.available_at, IndexingTask.id).limit(100)).all()
        for task_id, job_id in candidates:
            with self.session_factory() as db:
                job, owner = self._lock_job(db, job_id)
                task = self._lock_task(db, task_id)
                now = self.clock()
                if task is None or not self._due(task, now):
                    db.rollback()
                    continue
                if not self._valid(db, task, job, owner, now):
                    self._terminal(task, 'cancelled', now, 'Superseded or unavailable job')
                    db.commit()
                    continue
                if task.attempts >= task.max_attempts:
                    self._terminal(task, 'failed', now, 'Attempt limit reached')
                    db.commit()
                    continue
                token = uuid4().hex
                task.status = 'processing'
                task.attempts += 1
                task.locked_at = now
                task.locked_by = token
                task.completed_at = None
                task.last_error = None
                claim = Claim(task.id, task.job_id, token, task.content_hash, task.operation,
                              job.title+'. '+job.description if task.operation == 'upsert' else None)
                db.commit()
                return claim, False
        return None, len(candidates) == 100

    def finish(self, claim, data=None, *, failed=False, offline=False):
        # Reacquire locks after inference. A newer task, changed hash or stolen
        # lease can never overwrite the latest vector or delete a newer vector.
        with self.session_factory() as db:
            job, owner = self._lock_job(db, claim.job_id)
            task = self._lock_task(db, claim.task_id)
            now = self.clock()
            if task is None or task.status != 'processing' or task.locked_by != claim.token:
                return 'lost_lease'
            if not self._valid(db, task, job, owner, now):
                self._terminal(task, 'cancelled', now, 'Superseded or unavailable job')
            elif offline:
                # Not the job's fault: wait for the AI without using up an attempt.
                task.status = 'pending'
                task.attempts -= 1
                task.available_at = now+timedelta(seconds=OFFLINE_RETRY_SECONDS)
                task.locked_at = None
                task.locked_by = None
                task.last_error = 'AI service offline; waiting for it'
            elif failed:
                if task.attempts >= task.max_attempts:
                    self._terminal(task, 'failed', now, 'Inference failed; attempt limit reached')
                else:
                    task.status = 'pending'
                    task.available_at = now+timedelta(seconds=min(300, 5*2**(task.attempts-1)))
                    task.locked_at = None
                    task.locked_by = None
                    task.last_error = 'Inference failed; retry scheduled'
            else:
                repo = JobEmbeddingRepository(db)
                if task.operation == 'upsert':
                    repo.upsert(task.job_id, task.content_hash, data)
                else:
                    repo.delete_all(task.job_id)
                self._terminal(task, 'completed', now)
            result = task.status
            db.commit()
            return result

    def process_one(self):
        claim = self.claim()
        if claim is None:
            return False
        try:
            data = self.client.embed(claim.text) if claim.operation == 'upsert' else None
            if data is not None:
                unpack_vector(data)
        except AIOffline:
            LOG.warning('AI service is offline; task %s will wait for it', claim.task_id)
            self.finish(claim, offline=True)
            return True
        except Exception:
            # Do not persist model exceptions, credentials, or raw job text.
            LOG.warning('Inference failed for task %s', claim.task_id)
            self.finish(claim, failed=True)
            return True
        status = self.finish(claim, data)
        LOG.info('Indexing task %s: %s', claim.task_id, status)
        return True

    def reconcile(self):
        """Repair missing/invalid current vectors and remove hidden-job vectors.

        Explicit maintenance operation; failed tasks may be re-enqueued here.
        Pending/processing tasks with the same desired state are not duplicated.
        """
        with self.session_factory() as db:
            statement = select(Job.id).order_by(Job.id)
            if self.job_ids is not None:
                statement = statement.where(Job.id.in_(self.job_ids))
            ids = list(db.scalars(statement))
        results = [self._reconcile_job(job_id) for job_id in ids]
        return {'queued':results.count('queued'), 'hidden_jobs_checked':results.count('hidden')}

    def requeue_failed(self):
        """Give open jobs whose latest indexing task failed another chance."""
        with self.session_factory() as db:
            latest = select(func.max(IndexingTask.id)).group_by(IndexingTask.job_id)
            statement = (select(IndexingTask.job_id).join(Job, Job.id == IndexingTask.job_id)
                         .where(IndexingTask.id.in_(latest), IndexingTask.status == 'failed', Job.status == 'open')
                         .order_by(IndexingTask.job_id))
            if self.job_ids is not None:
                statement = statement.where(IndexingTask.job_id.in_(self.job_ids))
            ids = list(db.scalars(statement))
        return [self._reconcile_job(job_id) for job_id in ids].count('queued')

    def _reconcile_job(self, job_id):
        with self.session_factory() as db:
            job, owner = self._lock_job(db, job_id)
            if job is None:
                return None
            repo = JobEmbeddingRepository(db)
            if not self._public(job, owner, self.clock()):
                # No new delete task needed: public eligibility is checked
                # during processing and on every retrieval, including expiry.
                repo.delete_all(job_id)
                db.commit()
                return 'hidden'
            current_hash = calculate_job_content_hash(job)
            embedding = repo.get(job_id, for_update=True)
            if embedding is not None and embedding.content_hash == current_hash:
                try:
                    unpack_vector(embedding.embedding)
                    db.commit()
                    return None
                except ValueError:
                    pass
            latest_id = self._latest_id(db, job_id)
            latest = self._lock_task(db, latest_id) if latest_id else None
            if latest is not None and latest.operation == 'upsert' and latest.content_hash == current_hash and latest.status in ('pending','processing'):
                db.commit()
                return None
            IndexingTaskRepository(db).enqueue(job_id=job_id, operation='upsert', content_hash=current_hash)
            db.commit()
            return 'queued'
