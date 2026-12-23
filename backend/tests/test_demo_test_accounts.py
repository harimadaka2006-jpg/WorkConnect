"""Uses its own email addresses, so the real test accounts are never changed."""
from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete

from app.database.connection import SessionLocal
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.scripts import demo_test_accounts as demo


@pytest.fixture
def people(monkeypatch):
    run = uuid4().hex
    emails = {k: f'{k}-{run}@example.com' for k in ('listed', 'admin', 'other')}
    monkeypatch.setattr(demo, 'TEST_EMAILS', (emails['listed'], emails['admin']))
    with SessionLocal() as db:
        users = {k: User(full_name=k, email=e, password_hash='x', is_admin=k == 'admin') for k, e in emails.items()}
        db.add_all(users.values())
        db.flush()
        ids = {k: u.id for k, u in users.items()}
        for k, user_id in ids.items():
            db.add(RefreshToken(user_id=user_id, token_hash=uuid4().hex * 2, family_id=str(uuid4()),
                                expires_at=datetime(2099, 1, 1) + timedelta(days=1)))
        db.commit()
    yield ids
    with SessionLocal() as db:
        db.execute(delete(User).where(User.id.in_(ids.values())))
        db.commit()


def state(user_id):
    with SessionLocal() as db:
        token = db.query(RefreshToken).filter_by(user_id=user_id).one()
        return db.get(User, user_id).is_active, token.revoked_at is not None


def test_only_listed_non_admin_accounts_change(people):
    assert demo.set_active(SessionLocal, False) == 1
    assert state(people['listed']) == (False, True)
    assert state(people['admin']) == (True, False)
    assert state(people['other']) == (True, False)
    assert demo.set_active(SessionLocal, False) == 0
    assert demo.set_active(SessionLocal, True) == 1
    assert state(people['listed']) == (True, True)
