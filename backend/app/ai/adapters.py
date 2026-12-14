from datetime import timezone
from math import radians, sin, cos, asin, sqrt
from app.ai.client import unpack_vector
from app.services.job_content import calculate_job_content_hash


def epoch(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.timestamp()


def document(job, embedding):
    # The exact same text format as the original engine.job_text.
    return dict(id=job.id, title=job.title, description=job.description,
                category=job.category or '', wage=float(job.wage_amount),
                wage_type=job.wage_type,
                latitude=float(job.latitude) if job.latitude is not None else None,
                longitude=float(job.longitude) if job.longitude is not None else None,
                created_at=epoch(job.published_at or job.created_at),
                content_hash=calculate_job_content_hash(job),
                vector=unpack_vector(embedding.embedding))


def distance_km(lat1, lon1, lat2, lon2):
    p, q = radians(lat1), radians(lat2)
    x = sin((q-p)/2)**2 + cos(p)*cos(q)*sin(radians(lon2-lon1)/2)**2
    return 6371*2*asin(sqrt(min(1,max(0,x))))


def within_radius(job, filters):
    if filters.radius_km is None:
        return True
    if job.latitude is None or job.longitude is None:
        return False
    return distance_km(filters.latitude, filters.longitude, float(job.latitude), float(job.longitude)) <= filters.radius_km
