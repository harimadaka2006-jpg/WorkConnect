"""Opt-in retention: default preview, bounded batches, no account/job deletion."""
import argparse
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, delete, func, text
from app.models import Interaction, RefreshToken


def policies(now, days):
    return [(Interaction, (Interaction.created_at < now-timedelta(days=days),
                           Interaction.interaction_type.in_(['search','voice_search','view','click','dismiss']))),
            (RefreshToken, (RefreshToken.expires_at < now-timedelta(days=7),))]


def maintain(session_factory, *, days=180, apply=False, batch=500, max_batches=20):
    if days < 90 or not 1 <= batch <= 1000 or not 1 <= max_batches <= 100:
        raise ValueError('Invalid retention bounds')
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    results = {}
    for model, filters in policies(now, days):
        with session_factory() as db:
            count = db.scalar(select(func.count()).select_from(model).where(*filters))
        deleted = 0
        if apply:
            for _ in range(max_batches):
                with session_factory() as db:
                    ids = list(db.scalars(select(model.id).where(*filters).order_by(model.id).limit(batch)))
                    if not ids:
                        break
                    result = db.execute(delete(model).where(model.id.in_(ids), *filters))
                    deleted += result.rowcount or 0
                    db.commit()
        results[model.__tablename__] = {'eligible_at_start':count, 'deleted':deleted}
    return results


def main():
    from app.database.connection import SessionLocal
    from app.core.config import settings
    p = argparse.ArgumentParser()
    p.add_argument('--days', type=int, default=180)
    p.add_argument('--apply', action='store_true')
    p.add_argument('--confirm-database')
    a = p.parse_args()
    if a.apply and a.confirm_database != settings.DB_NAME:
        p.error('Apply requires --confirm-database matching configured database')
    print('Database:', settings.DB_NAME, '| mode:', 'APPLY' if a.apply else 'PREVIEW')
    print(maintain(SessionLocal, days=a.days, apply=a.apply))

if __name__ == '__main__':
    main()
