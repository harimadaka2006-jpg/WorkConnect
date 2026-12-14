from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from app.models.job_embedding import JobEmbedding
from app.ai.client import MODEL_NAME, MODEL_VERSION, DIMENSION, unpack_vector


class JobEmbeddingRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, job_id, *, for_update=False):
        stmt = select(JobEmbedding).where(JobEmbedding.job_id == job_id, JobEmbedding.model_name == MODEL_NAME, JobEmbedding.model_version == MODEL_VERSION)
        if for_update:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return self.db.scalar(stmt)

    def upsert(self, job_id, content_hash, data):
        # Caller holds the job lock and validates current visibility and hash.
        unpack_vector(data)
        existing = self.get(job_id, for_update=True)
        if existing is None:
            existing = JobEmbedding(job_id=job_id, embedding=data, embedding_dimension=DIMENSION, model_name=MODEL_NAME, model_version=MODEL_VERSION, content_hash=content_hash)
            self.db.add(existing)
        else:
            existing.embedding = data
            existing.embedding_dimension = DIMENSION
            existing.content_hash = content_hash
        self.db.flush()
        return existing

    def delete_all(self, job_id):
        self.db.execute(delete(JobEmbedding).where(JobEmbedding.job_id == job_id))
