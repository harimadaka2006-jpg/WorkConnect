"""Backups come back exactly, and old ones lose what people asked us to delete.

Everything here runs in spare databases; the configured one is never changed.
"""
import json
import zipfile
from datetime import datetime
from uuid import uuid4

import pymysql
import pytest
from sqlalchemy import create_engine

import app.models  # noqa: F401  registers every table
from app.core.config import settings
from app.database.base import Base
from app.scripts import backup

HEAD = '10898b01f788'
PHOTO_ID, NEW_PHOTO_ID = 'a' * 32, 'b' * 32
ODD_TEXT = "తెలుగు हिन्दी 😀 it's 100% \"ok\" \\ back\nnew;\r\n\u2028 line"
BYTES = bytes(range(256))


def run(sql, *values):
    with backup.connect(settings.DB_NAME) as db:
        rows = backup.ask(db, sql, values or None)
        db.commit()
        return rows


@pytest.fixture
def site(tmp_path, monkeypatch):
    name = f'workconnect_test_{uuid4().hex[:12]}'
    try:
        with backup.connect() as db:
            backup.ask(db, f'CREATE DATABASE `{name}` CHARACTER SET utf8mb4')
    except pymysql.MySQLError:
        pytest.skip('The database account may not create a spare database')
    monkeypatch.setattr(settings, 'DB_NAME', name)
    monkeypatch.setattr(settings, 'PROFILE_PHOTO_DIR', tmp_path / 'photos')
    monkeypatch.setattr(backup, 'FOLDER', tmp_path / 'backups')
    clock = [datetime(2026, 12, 1, 20)]

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            clock[0] = clock[0].replace(day=clock[0].day + 1)
            return clock[0]

    monkeypatch.setattr(backup, 'datetime', Clock)
    engine = create_engine(settings.database_url)
    try:
        Base.metadata.create_all(engine)
        engine.dispose()
        run('CREATE TABLE alembic_version (version_num varchar(32) NOT NULL PRIMARY KEY)')
        run('INSERT INTO alembic_version VALUES (%s)', HEAD)
        run("INSERT INTO users (id, full_name, email, password_hash, is_active, is_admin) "
            "VALUES (5, %s, 'a@example.com', 'x', 1, 0)", ODD_TEXT)
        run('INSERT INTO profiles (user_id, profile_image_url) VALUES (5, %s)',
            f'/api/v1/profiles/me/photo?v={PHOTO_ID}')
        run("INSERT INTO jobs (id, employer_id, title, description, status, wage_amount, wage_type, location, city, state) "
            "VALUES (7, 5, 'Driver', %s, 'open', 650.50, 'daily', 'Road', 'Guntur', 'Andhra Pradesh')", ODD_TEXT)
        run("INSERT INTO refresh_tokens (user_id, token_hash, family_id, expires_at) "
            "VALUES (5, 'secret-hash', 'f', '2027-01-01')")
        run("INSERT INTO training_consents (user_id, allowed, notice_version, language, created_at) "
            "VALUES (5, 1, '2026-12', 'en', '2026-12-01')")
        run('INSERT INTO job_snapshots VALUES (%s, %s)', 'h', json.dumps({'title': ODD_TEXT}))
        run("INSERT INTO shown_lists (id, user_id, kind, query_text, filters, candidates, created_at) "
            "VALUES (3, 5, 'search', 'my search words', '{}', 1, '2026-12-01')")
        run("INSERT INTO shown_jobs (list_id, position, job_id, content_hash) VALUES (3, 1, 7, 'h')")
        settings.PROFILE_PHOTO_DIR.mkdir()
        (settings.PROFILE_PHOTO_DIR / f'{PHOTO_ID}.jpg').write_bytes(b'photo')
        yield tmp_path
    finally:
        with backup.connect() as db:
            backup.ask(db, f'DROP DATABASE `{name}`')


def answer(monkeypatch, text='RESTORE'):
    monkeypatch.setattr('builtins.input', lambda: text)


def content(path):
    with zipfile.ZipFile(path) as archive:
        return b'\n'.join(archive.read(n) for n in archive.namelist()).decode('utf-8', 'replace')


def test_restore_brings_everything_back(site, monkeypatch, capsys):
    path, _ = backup.make_backup()
    assert 'secret-hash' not in content(path)
    backup.test_restore(None)
    assert 'OK. Everything came back exactly: 1 accounts, 1 jobs' in capsys.readouterr().out

    # Later damage, plus a new photo.
    run('DELETE FROM jobs')
    run("UPDATE users SET full_name = 'wrong'")
    run('UPDATE profiles SET profile_image_url = %s', f'/api/v1/profiles/me/photo?v={NEW_PHOTO_ID}')
    (settings.PROFILE_PHOTO_DIR / f'{PHOTO_ID}.jpg').unlink()
    (settings.PROFILE_PHOTO_DIR / f'{NEW_PHOTO_ID}.jpg').write_bytes(b'new')

    answer(monkeypatch, 'no')
    with pytest.raises(backup.Stop, match='Nothing was changed'):
        backup.restore(path.name)
    assert run('SELECT full_name FROM users') == (('wrong',),)

    answer(monkeypatch)
    backup.restore(path.name)
    assert run('SELECT full_name FROM users') == ((ODD_TEXT,),)
    assert run('SELECT description FROM jobs') == ((ODD_TEXT,),)
    assert json.loads(run('SELECT content FROM job_snapshots')[0][0]) == {'title': ODD_TEXT}
    assert run('SELECT job_id FROM shown_jobs') == ((7,),)
    assert run('SELECT * FROM refresh_tokens') == ()
    assert {p.name: p.read_bytes() for p in settings.PROFILE_PHOTO_DIR.iterdir()} == {f'{PHOTO_ID}.jpg': b'photo'}

    # The restore can itself be undone.
    backup.restore(next(p for p in backup.backups() if 'before' in p.name).name)
    assert run('SELECT full_name FROM users') == (('wrong',),)


def test_binary_values(site):
    run('CREATE TABLE z_bytes (id INT PRIMARY KEY, b BLOB, e BLOB, n BLOB)')
    run('INSERT INTO z_bytes VALUES (1, %s, %s, NULL)', BYTES, b'')
    path, _ = backup.make_backup()
    backup.test_restore(path.name)


def test_failed_restore_puts_the_data_back(site, monkeypatch):
    path, _ = backup.make_backup()
    run("UPDATE users SET full_name = 'current'")
    real, calls = backup.load, []

    def load(db, source):
        calls.append(source)
        if len(calls) == 1:
            backup.ask(db, 'CREATE TABLE half_done (id INT)')
            raise RuntimeError('power cut')
        return real(db, source)

    monkeypatch.setattr(backup, 'load', load)
    answer(monkeypatch)
    with pytest.raises(RuntimeError):
        backup.restore(path.name)
    assert run('SELECT full_name FROM users') == (('current',),)
    with backup.connect(settings.DB_NAME) as db:
        assert 'half_done' not in backup.tables_of(db)


def test_restore_waits_until_the_site_is_stopped(site, monkeypatch):
    path, _ = backup.make_backup()
    answer(monkeypatch)
    with backup.connect(settings.DB_NAME):
        with pytest.raises(backup.Stop, match='still running'):
            backup.restore(path.name)


def test_only_the_newest_backup_has_saved_searches(site):
    first, _ = backup.make_backup()
    assert 'my search words' in content(first)
    # The person turns AI improvement off.
    run('DELETE FROM shown_lists')
    second, _ = backup.make_backup()
    for path in (first, second):
        assert 'my search words' not in content(path)
    backup.test_restore(first.name)


def test_second_copy(site, capsys):
    path, _ = backup.make_backup()
    place = site / 'usb' / 'copies'
    backup.set_copy(str(place))
    assert 'my search words' in content(path)
    assert 'my search words' not in content(place / path.name)

    # An unplugged drive is only worth a message after a week.
    place.rename(site / 'unplugged')
    assert backup.back_up() is None
    assert not place.exists()
    problems = [backup.back_up() for _ in range(8)]
    assert problems[0] is None and 'out of date' in problems[-1]


def test_keeps_the_newest_backups_only(site, monkeypatch):
    monkeypatch.setattr(backup, 'KEEP', 3)
    (backup.FOLDER).mkdir()
    other = backup.FOLDER / 'my holiday.zip'
    other.write_bytes(b'not ours')
    made = [backup.make_backup()[0] for _ in range(5)]
    assert backup.backups() == made[-3:]
    assert other.exists()


def test_damaged_backup_is_refused(site, monkeypatch):
    path, _ = backup.make_backup()
    data = bytearray(path.read_bytes())
    data[len(data) // 3] ^= 0xFF
    path.write_bytes(data)
    answer(monkeypatch)
    with pytest.raises(backup.Stop, match='damaged'):
        backup.restore(path.name)


def test_copies_never_go_into_the_project(site):
    with pytest.raises(backup.Stop):
        backup.set_copy(str(backup.BASE_DIR / 'copies'))
