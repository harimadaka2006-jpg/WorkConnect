"""Check, or export, the search results saved for improving the AI.

Without options it only prints totals. --export writes a file without names,
emails or phone numbers. Admins and made-up test accounts are always left out
of the file; use --skip-email for your own accounts.
"""
import argparse
import json
import random
from datetime import datetime
from pathlib import Path

from sqlalchemy import and_, func, or_, select

from app.models.application import Application
from app.models.training import JobSnapshot, ShownJob, ShownList, TrainingConsent
from app.models.user import User

EXPORT_DIR = Path(__file__).resolve().parents[2] / 'training_exports'


def is_real(skip_emails=()):
    """People whose searches count. Addresses at example.com cannot exist."""
    made_up = or_(User.email.like('%@example.com'), User.email.like('%.test'))
    return and_(User.is_admin.is_(False), ~made_up,
                User.email.not_in([e.strip().lower() for e in skip_emails]))


def rows_of(db, list_id):
    """Shown jobs in order, with the application each one led to."""
    return db.execute(
        select(ShownJob, JobSnapshot.content, Application.status)
        .join(ShownList, ShownList.id == ShownJob.list_id)
        .join(JobSnapshot, JobSnapshot.content_hash == ShownJob.content_hash)
        .outerjoin(Application, and_(Application.job_id == ShownJob.job_id,
                                     Application.applicant_id == ShownList.user_id,
                                     ShownJob.applied_at.is_not(None)))
        .where(ShownJob.list_id == list_id).order_by(ShownJob.position)).all()


def summary(db, real):
    latest = (select(func.max(TrainingConsent.id)).group_by(TrainingConsent.user_id))
    people = db.scalar(select(func.count()).select_from(TrainingConsent).where(
        TrainingConsent.id.in_(latest), TrainingConsent.allowed.is_(True)))
    totals = {}
    for name, condition in (('real', real), ('left out', ~real)):
        lists = db.scalar(select(func.count()).select_from(ShownList)
                          .join(User, User.id == ShownList.user_id).where(condition))
        counts = db.execute(
            select(func.count(), func.count(ShownJob.opened_at), func.count(ShownJob.saved_at),
                   func.count(ShownJob.dismissed_at), func.count(ShownJob.applied_at),
                   func.count(Application.id))
            .select_from(ShownJob).join(ShownList, ShownList.id == ShownJob.list_id)
            .join(User, User.id == ShownList.user_id)
            .outerjoin(Application, and_(Application.job_id == ShownJob.job_id,
                                         Application.applicant_id == ShownList.user_id,
                                         Application.status == 'accepted',
                                         ShownJob.applied_at.is_not(None)))
            .where(condition)).one()
        totals[name] = dict(zip(('lists', 'jobs shown', 'opened', 'saved', 'not interested',
                                 'applied', 'hired'), (lists, *counts)))
    return people, totals


def export(db, real, stream):
    """One line per shown list. Returns how many lines were written."""
    lists = db.scalars(select(ShownList).join(User, User.id == ShownList.user_id)
                       .where(real).order_by(ShownList.id)).all()
    people = sorted({row.user_id for row in lists})
    random.shuffle(people)
    alias = {user_id: f'p{number}' for number, user_id in enumerate(people, 1)}
    for row in lists:
        stream.write(json.dumps(dict(
            list=row.id, person=alias[row.user_id], kind=row.kind,
            time=row.created_at.isoformat(), language=row.language, query=row.query_text,
            normalized_query=row.normalized_query, filters=row.filters,
            model_version=row.model_version, candidates=row.candidates,
            results=[dict(position=job.position, job_id=job.job_id, job=content, scores=job.scores,
                          opened=job.opened_at is not None, view_seconds=job.view_seconds,
                          saved=job.saved_at is not None, not_interested=job.dismissed_at is not None,
                          applied=job.applied_at is not None, application_status=status)
                     for job, content, status in rows_of(db, row.id)]), ensure_ascii=False) + '\n')
    return len(lists)


def choices(job, status):
    done = [label for label, value in (('opened', job.opened_at), ('saved', job.saved_at),
                                       ('not interested', job.dismissed_at),
                                       ('applied', job.applied_at)) if value]
    return ', '.join(done + (['hired'] if status == 'accepted' else [])) or '-'


def main():
    from app.database.connection import SessionLocal
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--export', action='store_true')
    p.add_argument('--skip-email', action='append', default=[], metavar='EMAIL')
    a = p.parse_args()
    real = is_real(a.skip_email)
    with SessionLocal() as db:
        people, totals = summary(db, real)
        print(f'People who said yes: {people}')
        for name, title in (('real', 'Usable for training'), ('left out', 'Left out (admins, test and skipped accounts)')):
            print(f'{title}: ' + ', '.join(f'{k} {v}' for k, v in totals[name].items()))
        last = db.scalar(select(ShownList).order_by(ShownList.id.desc()).limit(1))
        if last is not None:
            print(f'Newest list: {last.kind}, "{last.query_text or ""}"')
            for job, content, status in rows_of(db, last.id)[:5]:
                print(f'  {job.position}. {content["title"]} | {choices(job, status)}')
        if a.export:
            EXPORT_DIR.mkdir(exist_ok=True)
            path = EXPORT_DIR / f'training_{datetime.now():%Y%m%d_%H%M%S}.jsonl'
            with path.open('x', encoding='utf-8') as stream:
                count = export(db, real, stream)
            print(f'Wrote {count} lists to {path}')
            print('Keep this file private and delete it when you are done.')


if __name__ == '__main__':
    main()
