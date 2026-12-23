"""Switch off the 10 made-up feed-test accounts before the site is shared.

Default is a preview. Nothing is deleted: a switched-off account cannot sign in,
its jobs disappear from the site, and --enable brings it back.
"""
import argparse
from datetime import datetime, timezone

from sqlalchemy import select, update

from app.models.refresh_token import RefreshToken
from app.models.user import User

TEST_EMAILS = tuple(f'{name}.test@example.com' for name in (
    'ravi', 'lakshmi', 'suresh', 'anjali', 'imran',
    'venkat', 'padma', 'naresh', 'kiran', 'meena'))


def find(db):
    return list(db.scalars(select(User).where(
        User.email.in_(TEST_EMAILS), User.is_admin.is_(False)).order_by(User.id)))


def set_active(session_factory, active):
    """Returns how many accounts changed."""
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    with session_factory() as db:
        changed = [u for u in find(db) if u.is_active is not active]
        for user in changed:
            user.is_active = active
        if not active and changed:
            db.execute(update(RefreshToken).where(
                RefreshToken.user_id.in_([u.id for u in changed]),
                RefreshToken.revoked_at.is_(None)).values(revoked_at=now))
        db.commit()
        return len(changed)


def main():
    from app.core.config import settings
    from app.database.connection import SessionLocal
    p = argparse.ArgumentParser()
    group = p.add_mutually_exclusive_group()
    group.add_argument('--disable', action='store_true')
    group.add_argument('--enable', action='store_true')
    group.add_argument('--check', action='store_true', help='exit 3 while any test account can sign in')
    p.add_argument('--confirm-database')
    a = p.parse_args()
    if (a.disable or a.enable) and a.confirm_database != settings.DB_NAME:
        p.error('Changes require --confirm-database matching the configured database')
    if a.check:
        with SessionLocal() as db:
            raise SystemExit(3 if any(u.is_active for u in find(db)) else 0)
    if a.disable or a.enable:
        count = set_active(SessionLocal, a.enable)
        print(f'{count} test accounts switched {"on" if a.enable else "off"}.')
    with SessionLocal() as db:
        tests = find(db)
        print(f'Test accounts found: {len(tests)}')
        for u in tests:
            print(f'  {u.full_name}: {"ON" if u.is_active else "off"}')
        others = db.scalars(select(User).where(
            User.email.not_in(TEST_EMAILS), User.is_active.is_(True)).order_by(User.id))
        print('Other accounts, not touched:')
        for u in others:
            print(f'  {u.full_name}{" (admin)" if u.is_admin else ""}')


if __name__ == '__main__':
    main()
