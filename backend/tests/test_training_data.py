"""Search results are kept only with permission, linked to choices, and deletable."""
import io
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select

from app.database.connection import SessionLocal
from app.models import JobSnapshot, ShownJob, ShownList, TrainingConsent, User
from app.repositories import UserRepository
from app.schemas.application import ApplicationReviewRequest
from app.schemas.training import TrainingConsentRequest
from app.scripts import training_data
from app.services import ApplicationService
from app.services import training_data_service
from app.services.training_data_service import (
    KEEP_DAYS, NOTICE_VERSION, TrainingDataService, hide_contacts, purge_expired, utc_now)
from app.workers import indexing_worker
from test_ai_integration import BASE, client, db, fake, headers, world  # noqa: F401 (fixtures)

CONSENT = BASE+'/privacy/training-consent'


def answer(client, uid, allowed=True, version=NOTICE_VERSION):
    return client.put(CONSENT, headers=headers(uid), json=dict(
        allowed=allowed, notice_version=version, language='te'))


def lists(db, uid):
    return db.scalars(select(ShownList).where(ShownList.user_id == uid).order_by(ShownList.id)).all()


def shown(db, list_id):
    return db.scalars(select(ShownJob).where(ShownJob.list_id == list_id).order_by(ShownJob.position)
                      .execution_options(populate_existing=True)).all()


def search(client, world, uid=None, query='paddy', **filters):
    r = client.post(BASE+'/ai/search', headers=headers(uid or world['worker']),
                    json={'query': query, 'city': world['city'], **filters})
    assert r.status_code == 200, r.text
    return r.json()


def test_nothing_is_saved_without_a_yes(db, world, client):
    world['job'](); uid = world['worker']
    assert client.get(CONSENT, headers=headers(uid)).json() == dict(
        allowed=False, answered=False, notice_version=NOTICE_VERSION, decided_at=None)
    assert search(client, world)['shown_list_id'] is None
    assert answer(client, uid, False).json()['answered'] is True
    assert search(client, world)['shown_list_id'] is None
    assert client.get(BASE+'/jobs', params={'city': world['city']}).json()['shown_list_id'] is None
    assert lists(db, uid) == []
    assert client.get(CONSENT).status_code == 401


def test_search_saved_with_order_scores_and_job_text(db, world, client):
    jobs = [world['job']() for _ in range(3)]; uid = world['worker']
    assert answer(client, uid).json()['allowed'] is True
    body = search(client, world, query='paddy call 98765 43210', latitude=16.3, longitude=80.4, top_k=2)
    row, = lists(db, uid)
    assert row.id == body['shown_list_id'] and row.kind == 'search'
    assert row.query_text == 'paddy call [phone]' and '43210' not in (row.normalized_query or '')
    assert row.filters == {'city': world['city']} and row.candidates == 3 and row.model_version
    results = shown(db, row.id)
    assert [(r.position, r.job_id) for r in results] == [(i, j['job']['id']) for i, j in enumerate(body['items'], 1)]
    assert results[0].scores['reranker_score'] == .9
    content = db.get(JobSnapshot, results[0].content_hash).content
    assert content['title'] == jobs[0].title and 'location' not in content and 'latitude' not in content


def test_choices_are_linked_to_the_search(db, world, client):
    a, b, c = [world['job']() for _ in range(3)]; uid = world['worker']; h = headers(uid)
    answer(client, uid)
    number = search(client, world)['shown_list_id']
    def track(kind, job, **extra):
        r = client.post(BASE+'/interactions', headers=h, json=dict(
            interaction_type=kind, job_id=job.id, shown_list_id=number, **extra))
        assert r.status_code == 201, r.text
    track('click', a); track('view', a, duration_seconds=12); track('view', a, duration_seconds=5); track('dismiss', c)
    assert client.put(f'{BASE}/saved-jobs/{b.id}', params={'shown_list_id': number}, headers=h).status_code == 200
    r = client.post(f'{BASE}/jobs/{a.id}/applications', headers=h, json={'shown_list_id': number})
    assert r.status_code == 201, r.text
    ApplicationService(db).review_application(world['employer'], a.id, r.json()['id'], ApplicationReviewRequest(status='accepted'))
    by_job = {row.job_id: row for row in shown(db, number)}
    assert by_job[a.id].opened_at and by_job[a.id].view_seconds == 12 and by_job[a.id].applied_at
    assert by_job[b.id].saved_at and not by_job[b.id].opened_at
    assert by_job[c.id].dismissed_at and not by_job[c.id].applied_at

    out = io.StringIO()
    everyone = User.id == uid
    assert training_data.export(db, everyone, out) == 1
    line = json.loads(out.getvalue())
    result = {r['job_id']: r for r in line['results']}
    assert result[a.id]['application_status'] == 'accepted' and result[b.id]['application_status'] is None
    assert line['person'] == 'p1' and 'example.com' not in out.getvalue()
    _, totals = training_data.summary(db, everyone)
    assert totals['real'] == {'lists': 1, 'jobs shown': 3, 'opened': 1, 'saved': 1, 'not interested': 1, 'applied': 1, 'hired': 1}


def test_other_peoples_and_unknown_lists_are_ignored(db, world, client):
    job = world['job'](); uid = world['worker']; answer(client, uid)
    number = search(client, world)['shown_list_id']
    other = headers(world['user']())
    for list_id in (number, 9223372036854775807):
        r = client.post(BASE+'/interactions', headers=other, json=dict(
            interaction_type='click', job_id=job.id, shown_list_id=list_id))
        assert r.status_code == 201
    r = client.post(f'{BASE}/jobs/{job.id}/applications', headers=other, json={'shown_list_id': number})
    assert r.status_code == 201, r.text
    row, = shown(db, number)
    assert row.opened_at is None and row.applied_at is None


def test_no_deletes_saved_lists_and_stops(db, world, client):
    job = world['job'](); uid = world['worker']; answer(client, uid)
    number = search(client, world)['shown_list_id']
    assert answer(client, uid, False, version='old').json()['allowed'] is False
    assert lists(db, uid) == [] and shown(db, number) == []
    assert search(client, world)['shown_list_id'] is None
    r = client.post(f'{BASE}/jobs/{job.id}/applications', headers=headers(uid), json={'shown_list_id': number})
    assert r.status_code == 201, r.text
    answers = db.scalars(select(TrainingConsent.allowed).where(TrainingConsent.user_id == uid).order_by(TrainingConsent.id)).all()
    assert answers == [True, False]


def test_yes_counts_only_for_the_notice_it_was_given_for(db, world, client, monkeypatch):
    world['job'](); uid = world['worker']
    assert answer(client, uid, version='old').status_code == 409
    answer(client, uid)
    monkeypatch.setattr(training_data_service, 'NOTICE_VERSION', 'next')
    state = client.get(CONSENT, headers=headers(uid)).json()
    assert state['allowed'] is False and state['answered'] is False
    assert search(client, world)['shown_list_id'] is None


def test_reload_is_one_search_and_empty_results_are_kept(db, world, client):
    uid = world['worker']; answer(client, uid)
    empty = search(client, world)['shown_list_id']
    assert empty and shown(db, empty) == []
    world['job']()
    first = search(client, world)['shown_list_id']
    assert first != empty and search(client, world)['shown_list_id'] == first
    assert search(client, world, query='harvest')['shown_list_id'] != first
    assert len(lists(db, uid)) == 3


def test_suggestions_voice_and_browsing(db, world, client):
    own = world['job'](owner=world['worker']); job = world['job'](); uid = world['worker']; h = headers(uid)
    answer(client, uid)
    assert client.post(BASE+'/ai/recommendations', headers=h, json={'city': world['city']}).json()['shown_list_id']
    assert client.post(BASE+'/ai/voice-search', headers=h, content=b'audio',
                       params={'language': 'hi', 'city': world['city']}).json()['shown_list_id']
    r = client.get(BASE+'/jobs', headers=h, params={'city': world['city'], 'page_size': 5}).json()
    assert r['total'] == 2 and r['shown_list_id']
    assert client.get(BASE+'/jobs', headers=h).json()['shown_list_id'] is None
    assert client.get(BASE+'/jobs', headers={'Authorization': 'Bearer expired'}).status_code == 200
    kinds = {row.kind: row for row in lists(db, uid)}
    assert set(kinds) == {'recommendation', 'voice_search', 'browse'}
    assert kinds['voice_search'].language == 'hi' and kinds['browse'].model_version is None
    browsed = shown(db, kinds['browse'].id)
    assert [row.job_id for row in browsed] == [job.id] and own.id != job.id


def test_a_saving_problem_never_breaks_search(db, world, client, monkeypatch, caplog):
    world['job'](); uid = world['worker']; answer(client, uid)
    def broken(*args, **kwargs): raise RuntimeError('secret words')
    monkeypatch.setattr(TrainingDataService, '_save', broken)
    body = search(client, world)
    assert body['count'] == 1 and body['shown_list_id'] is None
    assert 'RuntimeError' in caplog.text and 'secret words' not in caplog.text


def test_contacts_are_hidden_but_wages_stay():
    assert hide_contacts('driver +91 9876543210 or a.b@ybl') == 'driver [phone] or [email]'
    assert hide_contacts('ఫోన్ ౯౮౭౬౫౪౩౨౧౦') == 'ఫోన్ [phone]'
    assert hide_contacts('15000 20000 salary, 522001') == '15000 20000 salary, 522001'


def test_real_people_only(db):
    def user(email, admin=False):
        u = UserRepository(db).create(full_name='X', email=email, password_hash='x'); u.is_admin = admin
        db.flush(); return u.id
    name = uuid4().hex
    real = user(f'{name}@gmail.com'); ids = [real, user(f'{name}@example.com'), user(f'a{name}@gmail.com', True), user(f'b{name}@gmail.com')]
    found = db.scalars(select(User.id).where(User.id.in_(ids), training_data.is_real([f'B{name}@gmail.com']))).all()
    assert found == [real]


@pytest.fixture
def committed():
    """A person who said yes, in real committed transactions."""
    with SessionLocal() as s:
        user = UserRepository(s).create(full_name='Training test', email=f'{uuid4().hex}@example.com', password_hash='x')
        uid = user.id; s.commit()
        TrainingDataService(s).set_consent(uid, TrainingConsentRequest(allowed=True, notice_version=NOTICE_VERSION, language='en'))
    yield uid
    with SessionLocal() as s:
        s.execute(delete(User).where(User.id == uid)); s.commit()


def keep(uid, query):
    with SessionLocal() as s:
        return TrainingDataService(s).record_list(uid, kind='search', filters={}, results=[], candidates=0, query=query)


def test_old_lists_are_deleted(committed):
    old, new = keep(committed, 'old'), keep(committed, 'new')
    unused = uuid4().hex*2
    with SessionLocal() as s:
        s.get(ShownList, old).created_at = utc_now()-timedelta(days=KEEP_DAYS+1)
        s.add(JobSnapshot(content_hash=unused, content={})); s.commit()
    assert purge_expired(SessionLocal) >= 1
    with SessionLocal() as s:
        assert s.get(ShownList, old) is None and s.get(ShownList, new) is not None
        assert s.get(JobSnapshot, unused) is None


def test_turning_off_while_searches_are_being_saved(committed):
    def off():
        with SessionLocal() as s:
            TrainingDataService(s).set_consent(committed, TrainingConsentRequest(allowed=False, notice_version=NOTICE_VERSION, language='en'))
    with ThreadPoolExecutor(8) as pool:
        tasks = [pool.submit(keep, committed, f'q{i}') for i in range(12)]
        tasks.append(pool.submit(off))
        tasks += [pool.submit(keep, committed, f'r{i}') for i in range(12)]
        for task in tasks: task.result()
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(ShownList).where(ShownList.user_id == committed)) == 0


def test_worker_survives_missing_tables(monkeypatch, caplog):
    from sqlalchemy.exc import ProgrammingError
    def missing(_): raise ProgrammingError('x', {}, Exception('no such table'))
    monkeypatch.setattr(indexing_worker, 'purge_expired', missing)
    indexing_worker.purge_training_data()
    assert 'will retry' in caplog.text
