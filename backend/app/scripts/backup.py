"""Back up the WorkConnect database and profile photos, and bring them back.

Normally run through backup.ps1 in the project folder.

Backups hold people's personal details, so they are kept outside the project
folder and never reach Git. Sign-ins are left out: people sign in again after
a restore. Searches saved for improving the AI are deleted when a person turns
that off, so only the newest backup on this computer has them. Each new backup
removes them from the older ones, and the second copy never has them.
"""
import argparse
import ctypes
import getpass
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

import pymysql

from app.core.config import BASE_DIR, settings
from app.services.profile_photo import photo_path

FOLDER = Path(os.environ.get('WORKCONNECT_BACKUP_DIR') or Path.home() / 'WorkConnectBackups')
KEEP = 14
COPY_REMINDER_DAYS = 7
NAME = re.compile(r'workconnect_\d{8}_\d{6}(_before_restore)?\.zip')
# Parents first.
TRAINING = ('job_snapshots', 'shown_lists', 'shown_jobs')
NOT_SAVED = ('refresh_tokens',)
LINE_BYTES = 500_000
ACCESS_DENIED = (1044, 1045, 1142, 1227)


class Stop(Exception):
    """A problem to show as plain words."""


# ---------------------------------------------------------------- database

@contextmanager
def connect(database=None, **login):
    options = dict(host=settings.DB_HOST, port=settings.DB_PORT, user=settings.DB_USER,
                   password=settings.DB_PASSWORD, database=database, charset='utf8mb4',
                   connect_timeout=5, init_command="SET time_zone = '+00:00'")
    db = pymysql.connect(**{**options, **login})
    try:
        yield db
    finally:
        db.close()


def ask(db, sql, values=None):
    with db.cursor() as cursor:
        cursor.execute(sql, values)
        return cursor.fetchall()


def tables_of(db):
    return sorted(row[0] for row in ask(db, "SHOW FULL TABLES WHERE Table_type = 'BASE TABLE'"))


def only_one(db):
    """The lock ends with the connection."""
    if ask(db, "SELECT GET_LOCK('workconnect_backup', 0)")[0][0] != 1:
        raise Stop('Another backup or restore is running. Try again in a minute.')


def value_sql(db, value):
    if isinstance(value, bytes):
        return f"x'{value.hex()}'"
    return db.escape(value)


def create_line(db, table):
    return ask(db, f'SHOW CREATE TABLE `{table}`')[0][1].replace('\n', ' ')


def insert_lines(db, table):
    """INSERT statements, one per line, in a fixed order."""
    keys = ', '.join(f'`{row[4]}`' for row in ask(db, f"SHOW KEYS FROM `{table}` WHERE Key_name = 'PRIMARY'"))
    with db.cursor(pymysql.cursors.SSCursor) as cursor:
        cursor.execute(f'SELECT * FROM `{table}`' + (f' ORDER BY {keys}' if keys else ''))
        start = f'INSERT INTO `{table}` ({", ".join(f"`{c[0]}`" for c in cursor.description)}) VALUES '
        rows, size = [], 0
        for row in cursor:
            rows.append('(' + ','.join(value_sql(db, v) for v in row) + ')')
            size += len(rows[-1])
            if size >= LINE_BYTES:
                yield start + ','.join(rows), len(rows)
                rows, size = [], 0
        if rows:
            yield start + ','.join(rows), len(rows)


def dump(db, tables, stream=None, *, create=True, rows=True):
    """Write tables as SQL. Returns the row count and a fingerprint of each."""
    result = {}
    for table in tables:
        digest, count = hashlib.sha256(), 0

        def write(line):
            data = (line + ';\n').encode('utf-8')
            digest.update(data)
            if stream is not None:
                stream.write(data)

        if create:
            write(create_line(db, table))
        if rows and table not in NOT_SAVED:
            for line, number in insert_lines(db, table):
                write(line)
                count += number
        result[table] = dict(rows=count, sha256=digest.hexdigest())
    return result


def dump_all(db, open_stream):
    """The whole database in two parts, so the training part can be dropped later."""
    tables = tables_of(db)
    training = [t for t in TRAINING if t in tables]
    with open_stream('database.sql') as stream:
        main = dump(db, [t for t in tables if t not in training], stream)
        empty = dump(db, training, stream, rows=False)
    with open_stream('training.sql') as stream:
        saved = dump(db, training, stream, create=False)
    return dict(main=main, empty=empty, training=saved)


# ---------------------------------------------------------------- backup files

def backups(folder=None):
    """Oldest first; the names sort by time."""
    folder = folder or FOLDER
    return sorted((p for p in folder.glob('*.zip') if NAME.fullmatch(p.name)), key=lambda p: p.name)


def made_at(path):
    return datetime.strptime(path.name[12:27], '%Y%m%d_%H%M%S')


def read_manifest(archive):
    return json.loads(archive.read('manifest.json'))


def check_file(path):
    """Read every byte back and compare it with what was written."""
    try:
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise Stop(f'{path.name} is damaged.')
            return read_manifest(archive)
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as exc:
        raise Stop(f'{path.name} is damaged or cannot be read.') from exc


def without_training(source, target):
    """Copy a backup, leaving out the searches saved for improving the AI."""
    temporary = target.with_name(target.name + '.part')
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED) as new:
        for item in old.infolist():
            if item.filename == 'training.sql':
                continue
            data = old.read(item)
            if item.filename == 'manifest.json':
                data = json.dumps({**json.loads(data), 'training': None}, indent=1).encode()
            new.writestr(item, data)
    check_file(temporary)
    temporary.replace(target)


def tidy(folder, newest):
    """After a new, checked backup: clean and thin out the older ones."""
    for left_over in folder.glob('workconnect_*.zip.part'):
        left_over.unlink()
    older = [p for p in backups(folder) if p.name < newest.name]
    for path in older[:max(0, len(older) + 1 - KEEP)]:
        path.unlink()
    for path in older[max(0, len(older) + 1 - KEEP):]:
        try:
            with zipfile.ZipFile(path) as archive:
                has_training = 'training.sql' in archive.namelist()
            if has_training:
                without_training(path, path)
        except (zipfile.BadZipFile, Stop):
            print(f'WARNING: {path.name} is damaged. Do not rely on it.')


def make_backup(suffix=''):
    FOLDER.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    path = FOLDER / f'workconnect_{now:%Y%m%d_%H%M%S}{suffix}.zip'
    temporary = path.with_name(path.name + '.part')
    with connect(settings.DB_NAME) as db:
        only_one(db)
        ask(db, 'SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ')
        # Everything below sees the database as it is at this moment.
        ask(db, 'START TRANSACTION WITH CONSISTENT SNAPSHOT')
        if 'users' not in tables_of(db):
            raise Stop('The WorkConnect database is empty. Nothing was backed up.')
        with zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED) as archive:
            manifest = dict(created=now.isoformat(timespec='seconds'),
                            revision=ask(db, 'SELECT version_num FROM alembic_version')[0][0],
                            **dump_all(db, lambda name: archive.open(name, 'w', force_zip64=True)))
            photos = missing = 0
            for (url,) in ask(db, 'SELECT profile_image_url FROM profiles WHERE profile_image_url IS NOT NULL'):
                file = photo_path(url)
                if file is None:
                    continue
                try:
                    archive.writestr(f'photos/{file.name}', file.read_bytes())
                    photos += 1
                except FileNotFoundError:
                    missing += 1
            manifest['photos'] = photos
            archive.writestr('manifest.json', json.dumps(manifest, indent=1))
        check_file(temporary)
        temporary.replace(path)
        tidy(FOLDER, path)
    if missing:
        print(f'WARNING: {missing} profile photos are named in the database but have no file.')
    return path, manifest


# ---------------------------------------------------------------- second copy

def read_options():
    try:
        return json.loads((FOLDER / 'settings.json').read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}


def save_options(options):
    FOLDER.mkdir(parents=True, exist_ok=True)
    (FOLDER / 'settings.json').write_text(json.dumps(options, indent=1), encoding='utf-8')


def copy_newest(path):
    """Returns a warning, or None when all is well or no second place is set."""
    options = read_options()
    if not options.get('copy_to'):
        return None
    place = Path(options['copy_to'])
    try:
        # The folder was made by set_copy. If it is gone, the drive is not connected.
        if not place.is_dir():
            raise OSError('not connected')
        without_training(path, place / path.name)
        tidy(place, path)
    except (OSError, Stop) as exc:
        print(f'No second copy this time: {place} ({exc})')
        last = options.get('last_copy')
        if last and datetime.now() - datetime.fromisoformat(last) < timedelta(days=COPY_REMINDER_DAYS):
            return None
        return f'The backup on this computer is fine, but the second copy in {place} is out of date. Connect that drive.'
    save_options({**options, 'last_copy': datetime.now().isoformat(timespec='seconds')})
    print(f'Second copy saved in {place}')
    return None


def set_copy(folder):
    if folder == 'off':
        save_options({})
        print('Second copy is off. Copies already made were not deleted.')
        return
    place = Path(folder).absolute()
    if place.drive and not Path(place.anchor).exists():
        raise Stop(f'{place.anchor} was not found. Is the drive connected?')
    if place.resolve().is_relative_to(BASE_DIR.parent) or place.resolve() == FOLDER.resolve():
        raise Stop('Choose a folder on another drive, not the project or the backup folder.')
    place.mkdir(parents=True, exist_ok=True)
    save_options({'copy_to': str(place)})
    if place.drive.lower() == FOLDER.absolute().drive.lower():
        print('NOTE: this is the same drive as the first copy, so it does not help if the drive breaks.')
    if backups():
        problem = copy_newest(backups()[-1])
        if problem:
            raise Stop('The copy could not be saved there.')
    else:
        print(f'Second copies will go to {place}')


# ---------------------------------------------------------------- restore

def load(db, path):
    """Fill an empty database from a backup, then prove it is the same."""
    with zipfile.ZipFile(path) as archive:
        manifest = read_manifest(archive)
        names = ['database.sql'] + (['training.sql'] if manifest['training'] is not None else [])
        ask(db, 'SET SESSION FOREIGN_KEY_CHECKS = 0')
        for name in names:
            with archive.open(name) as stream:
                for line in stream:
                    ask(db, line.decode('utf-8').removesuffix(';\n'))
        db.commit()
        ask(db, 'SET SESSION FOREIGN_KEY_CHECKS = 1')
    found = dict(main=dump(db, manifest['main']), empty=dump(db, manifest['empty'], rows=False),
                 training=dump(db, manifest['empty'], create=False))
    for part in ('main', 'empty', 'training'):
        wanted = manifest[part]
        if wanted is None:
            continue
        for table, expected in wanted.items():
            if found[part][table] != expected:
                raise Stop(f'The restored table {table} does not match the backup.')
    return manifest


@contextmanager
def spare_database():
    """An empty database that is deleted again. The real one is not touched."""
    name = f'workconnect_restore_test_{datetime.now():%Y%m%d%H%M%S}'
    login = {}
    try:
        with connect() as db:
            ask(db, f'CREATE DATABASE `{name}` CHARACTER SET utf8mb4')
    except pymysql.MySQLError as exc:
        if exc.args[0] not in ACCESS_DENIED:
            raise
        print("WorkConnect's own database account may not create a spare database.")
        print('Type the MySQL root password. Nothing appears while you type. It is not saved.')
        login = dict(user='root', password=getpass.getpass('MySQL root password: '))
        with connect(**login) as db:
            ask(db, f'CREATE DATABASE `{name}` CHARACTER SET utf8mb4')
    try:
        with connect(name, **login) as db:
            yield db
    finally:
        with connect(**login) as db:
            ask(db, f'DROP DATABASE `{name}`')


def choose(name):
    if name is None:
        if not backups():
            raise Stop('There are no backups yet.')
        return backups()[-1]
    path = Path(name) if Path(name).is_file() else FOLDER / name
    if not path.is_file():
        raise Stop(f'{name} was not found. Use "list" to see the backups.')
    return path


def describe(manifest):
    main = manifest['main']
    searches = 'not included' if manifest['training'] is None else manifest['training'].get(
        'shown_lists', {}).get('rows', 0)
    return (f'{main["users"]["rows"]} accounts, {main["jobs"]["rows"]} jobs, '
            f'{main["applications"]["rows"]} applications, {manifest["photos"]} photos, '
            f'saved searches: {searches}')


def test_restore(name):
    path = choose(name)
    print(f'Testing {path.name} in a spare database. Your real data is not touched.')
    check_file(path)
    with spare_database() as db:
        manifest = load(db, path)
    print(f'OK. Everything came back exactly: {describe(manifest)}')


def empty_database(db):
    ask(db, 'SET SESSION FOREIGN_KEY_CHECKS = 0')
    for table in tables_of(db):
        ask(db, f'DROP TABLE `{table}`')
    ask(db, 'SET SESSION FOREIGN_KEY_CHECKS = 1')


def photo_names(path):
    with zipfile.ZipFile(path) as archive:
        # Only names the site itself makes, whatever the file says.
        return {n for n in archive.namelist() if re.fullmatch(r'photos/[0-9a-f]{32}\.jpg', n)}


def put_photos(path):
    settings.PROFILE_PHOTO_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as archive:
        for name in photo_names(path):
            (settings.PROFILE_PHOTO_DIR / name.removeprefix('photos/')).write_bytes(archive.read(name))


def restore(name):
    if name is None:
        raise Stop('Say which backup to bring back. Use "list" to see them.')
    path = choose(name)
    manifest = check_file(path)
    if not list((BASE_DIR / 'migrations' / 'versions').glob(f'{manifest["revision"]}_*.py')):
        raise Stop('This backup is from a newer version of WorkConnect. Update the project first.')
    with connect(settings.DB_NAME) as db:
        only_one(db)
        mine = db.thread_id()
        if any(row[0] != mine and row[3] == settings.DB_NAME for row in ask(db, 'SHOW PROCESSLIST')):
            raise Stop('WorkConnect is still running. Stop the backend and worker tabs with Ctrl+C, then try again.')
        has_data = bool(tables_of(db))

    print(f'Backup from {manifest["created"].replace("T", " ")}: {describe(manifest)}')
    print('This REPLACES everything in WorkConnect with that backup. Anything newer disappears from the site.')
    if manifest['training'] is None:
        print('This backup has no saved searches for improving the AI, so those will be empty.')
    print('Type RESTORE and press Enter to go on, or just press Enter to stop:', flush=True)
    if input().strip() != 'RESTORE':
        raise Stop('Nothing was changed.')

    before = None
    if has_data:
        # Read the chosen backup first: making a new one can remove the oldest.
        held = FOLDER / (path.name + '.restoring')
        shutil.copyfile(path, held)
        path = held
    try:
        if has_data:
            before, _ = make_backup('_before_restore')
            print(f'What you had until now is saved in {before.name}')
        with connect(settings.DB_NAME) as db:
            only_one(db)
            try:
                empty_database(db)
                load(db, path)
            except BaseException:
                if before is None:
                    raise
                print('The restore failed. Putting back what you had...')
                db.rollback()
                empty_database(db)
                load(db, before)
                print('Your data is back as it was before.')
                raise
        put_photos(path)
        if before is not None:
            for extra in photo_names(before) - photo_names(path):
                (settings.PROFILE_PHOTO_DIR / extra.removeprefix('photos/')).unlink(missing_ok=True)
    finally:
        if has_data:
            path.unlink(missing_ok=True)
    # Brings a backup from an older version up to date; otherwise does nothing.
    if subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], cwd=BASE_DIR,
                      env={**os.environ, 'DB_NAME': settings.DB_NAME}).returncode:
        raise Stop('The data is back, but updating the tables failed. Do not start the site yet.')
    print('Done. Start the backend and worker tabs again. Everyone has to sign in again.')


# ---------------------------------------------------------------- commands

def show_list():
    options = read_options()
    print(f'Backups in {FOLDER}, newest first:')
    for path in reversed(backups()):
        with zipfile.ZipFile(path) as archive:
            manifest = read_manifest(archive)
        print(f'  {path.name}  {path.stat().st_size / 1_000_000:.1f} MB  {describe(manifest)}')
    if not backups():
        print('  none yet')
    if options.get('copy_to'):
        last = options.get('last_copy', 'never').replace('T', ' ')
        print(f'Second copy: {options["copy_to"]}, last saved: {last}')
    else:
        print('Second copy: not set up. If this disk breaks, these backups are lost too.')


def back_up():
    path, manifest = make_backup()
    print(f'Backup saved: {path}\n  {describe(manifest)}')
    return copy_newest(path)


def scheduled():
    """Runs without a window, so it writes a log and shows a message on trouble."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    log = FOLDER / 'backup_log.txt'
    if log.exists() and log.stat().st_size > 200_000:
        log.unlink()
    with log.open('a', encoding='utf-8') as stream:
        sys.stdout = sys.stderr = stream
        print(f'--- {datetime.now():%Y-%m-%d %H:%M:%S}', flush=True)
        code = 0
        try:
            problem = back_up()
        except Exception as exc:
            code, problem = 1, f'The backup did not work: {explain(exc)}'
        if problem:
            print(problem, flush=True)
            if sys.platform == 'win32':
                ctypes.windll.user32.MessageBoxW(0, problem, 'WorkConnect backup', 0x10 | 0x40000)
        return code


def explain(exc):
    if isinstance(exc, pymysql.OperationalError) and exc.args[0] == 2003:
        return 'MySQL is not running.'
    return str(exc) if isinstance(exc, Stop) else f'{type(exc).__name__}: {exc}'


def main():
    parser = argparse.ArgumentParser(description='Back up WorkConnect, or bring a backup back')
    parser.add_argument('command', choices=('now', 'scheduled', 'list', 'test', 'restore', 'copy-to'))
    parser.add_argument('name', nargs='?')
    a = parser.parse_args()
    if a.command == 'scheduled':
        return scheduled()
    try:
        if a.command == 'now':
            problem = back_up()
            if problem:
                print(f'NOTE: {problem}')
        elif a.command == 'list':
            show_list()
        elif a.command == 'test':
            test_restore(a.name)
        elif a.command == 'restore':
            restore(a.name)
        elif not a.name:
            raise Stop('Add a folder, for example: copy-to E:\\WorkConnectBackups')
        else:
            set_copy(a.name)
    except (Stop, pymysql.MySQLError, OSError) as exc:
        print(f'STOPPED: {explain(exc)}')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
