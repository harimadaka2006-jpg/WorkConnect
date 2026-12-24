"""Password reset and email verification through the real API and database."""
import smtplib

from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, verify_password
from app.database.connection import engine, get_db
from app.main import app
from app.models import EmailVerification, PasswordReset, User
from app.scripts import setup_email
from app.scripts.reset_admin_password import reset_admin_password
from app.services import email_sender
from app.services.one_time_code import MAX_EMAILS_PER_WINDOW, now

AUTH = "/api/v1/auth"
ADMIN = "/api/v1/admin/password-resets"
OLD = "OldPassword123!"
NEW = "NewPassword456!"
JOB = {
    "title": "Paddy harvesting worker",
    "description": "Harvest mature rice crops in paddy fields.",
    "category": "Agriculture",
    "wage_amount": 500,
    "wage_type": "daily",
    "location": "Guntur, Andhra Pradesh",
}


@pytest.fixture
def db():
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def email_off(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_USERNAME", "")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "")


@pytest.fixture
def outbox(monkeypatch):
    """Turn email on and collect (purpose, address, code) instead of sending."""
    sent = []
    monkeypatch.setattr(settings, "SMTP_USERNAME", "site@gmail.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "x" * 16)
    monkeypatch.setattr(email_sender, "send_code", lambda *message: sent.append(message))
    return sent


def register(client):
    response = client.post(f"{AUTH}/register", json={
        "full_name": "Code Test", "email": f"{uuid4().hex}@example.com", "password": OLD})
    assert response.status_code == 201, response.text
    data = response.json()
    return SimpleNamespace(
        id=data["user"]["id"], email=data["user"]["email"], refresh=data["refresh_token"],
        headers={"Authorization": f"Bearer {data['access_token']}"})


def make_admin(client, db):
    admin = register(client)
    db.get(User, admin.id).is_admin = True
    db.commit()
    return admin


def forgot(client, email):
    response = client.post(f"{AUTH}/forgot-password", json={"email": email})
    assert response.status_code == 200
    return response.json()


def reset(client, email, code, password=NEW):
    return client.post(f"{AUTH}/reset-password", json={
        "email": email, "code": code, "new_password": password})


def login_status(client, email, password):
    return client.post(f"{AUTH}/login", json={"email": email, "password": password}).status_code


def confirm(client, user, code):
    return client.post(f"{AUTH}/email-verification/confirm", json={"code": code}, headers=user.headers)


def wrong(code):
    return f"{(int(code) + 1) % 10**8:08d}"


# ---------------------------------------- password reset, handed over by the admin

def test_admin_code_resets_password_once_and_ends_sessions(client, db, email_off):
    admin, user = make_admin(client, db), register(client)
    assert forgot(client, user.email.upper()) == {"delivery": "admin"}
    items = client.get(ADMIN, headers=admin.headers).json()["items"]
    item = next(i for i in items if i["user_id"] == user.id)
    assert item["email"] == user.email and item["code_expires_at"] is None

    issued = client.post(f"{ADMIN}/{user.id}/code", headers=admin.headers)
    assert issued.headers["Cache-Control"] == "no-store"
    code = issued.json()["code"]
    assert len(code) == 8 and code.isdigit()
    assert code not in db.get(PasswordReset, user.id).code_hash

    assert reset(client, user.email, f"{code[:4]} {code[4:]}").status_code == 200
    assert login_status(client, user.email, OLD) == 401
    assert login_status(client, user.email, NEW) == 200
    assert client.post(f"{AUTH}/refresh", json={"refresh_token": user.refresh}).status_code == 401
    assert reset(client, user.email, code, OLD).status_code == 400


def test_only_admins_can_list_or_issue(client, db, email_off):
    user = register(client)
    forgot(client, user.email)
    assert client.get(ADMIN).status_code == 401
    assert client.get(ADMIN, headers=user.headers).status_code == 403
    assert client.post(f"{ADMIN}/{user.id}/code", headers=user.headers).status_code == 403


def test_code_needs_a_request_and_never_an_admin_or_inactive_account(client, db, email_off):
    admin, other_admin = make_admin(client, db), make_admin(client, db)
    user, inactive = register(client), register(client)
    db.get(User, inactive.id).is_active = False
    db.commit()
    forgot(client, other_admin.email)
    forgot(client, inactive.email)
    for target in (user, other_admin, inactive):
        assert client.post(f"{ADMIN}/{target.id}/code", headers=admin.headers).status_code == 404
    assert db.get(PasswordReset, other_admin.id) is None


def test_five_wrong_codes_cancel_the_code(client, db, email_off):
    admin, user = make_admin(client, db), register(client)
    forgot(client, user.email)
    code = client.post(f"{ADMIN}/{user.id}/code", headers=admin.headers).json()["code"]
    for _ in range(5):
        assert reset(client, user.email, wrong(code)).status_code == 400
    assert reset(client, user.email, code).status_code == 400
    assert login_status(client, user.email, OLD) == 200


def test_expired_code_and_weak_password_are_refused(client, db, email_off):
    admin, user = make_admin(client, db), register(client)
    forgot(client, user.email)
    code = client.post(f"{ADMIN}/{user.id}/code", headers=admin.headers).json()["code"]
    assert reset(client, user.email, code, "short").status_code == 422
    db.get(PasswordReset, user.id).code_expires_at = now() - timedelta(seconds=1)
    db.commit()
    assert reset(client, user.email, code).status_code == 400


def test_unknown_email_gets_the_same_answers(client, email_off):
    unknown = f"{uuid4().hex}@example.com"
    known = register(client).email
    assert forgot(client, unknown) == forgot(client, known)
    a, b = reset(client, unknown, "12345678"), reset(client, known, "12345678")
    assert (a.status_code, a.json()) == (b.status_code, b.json())


# ---------------------------------------- password reset by email

def test_emailed_reset_code_works(client, outbox):
    user = register(client)
    outbox.clear()
    assert forgot(client, user.email) == {"delivery": "email"}
    [(purpose, address, code)] = outbox
    assert (purpose, address) == ("password_reset", user.email)
    assert reset(client, user.email, code).status_code == 200


def test_emails_to_one_account_are_limited(client, db, outbox):
    user = register(client)
    outbox.clear()
    forgot(client, user.email)
    forgot(client, user.email)
    assert len(outbox) == 1
    for _ in range(MAX_EMAILS_PER_WINDOW + 2):
        db.get(PasswordReset, user.id).last_emailed_at = now() - timedelta(minutes=2)
        db.commit()
        forgot(client, user.email)
    assert len(outbox) == MAX_EMAILS_PER_WINDOW
    # The last code that was sent still works.
    assert reset(client, user.email, outbox[-1][2]).status_code == 200


# ---------------------------------------- email verification

def test_new_account_must_confirm_before_posting_or_applying(client, db, outbox):
    user = register(client)
    [(purpose, address, code)] = outbox
    assert (purpose, address) == ("email_verification", user.email)

    blocked = client.post("/api/v1/jobs", json=JOB, headers=user.headers)
    assert (blocked.status_code, blocked.json()["detail"]) == (403, "Email not verified")

    assert confirm(client, user, wrong(code)).status_code == 400
    assert confirm(client, user, code).json() == {
        "email": user.email, "verified": True, "required": False, "available": True}
    posted = client.post("/api/v1/jobs", json=JOB, headers=user.headers)
    assert posted.status_code == 201, posted.text

    worker = register(client)
    apply_url = f"/api/v1/jobs/{posted.json()['id']}/applications"
    blocked = client.post(apply_url, json={}, headers=worker.headers)
    assert blocked.json()["detail"] == "Email not verified"
    confirm(client, worker, outbox[-1][2])
    # Past the email check now: the draft job itself is what stops it.
    assert client.post(apply_url, json={}, headers=worker.headers).json()["detail"] != "Email not verified"


def test_older_accounts_are_not_blocked(client, db, email_off, request):
    user = register(client)
    outbox = request.getfixturevalue("outbox")
    status = client.get(f"{AUTH}/email-verification", headers=user.headers).json()
    assert status == {"email": user.email, "verified": False, "required": False, "available": True}
    # Asking for a code voluntarily does not turn the block on.
    assert client.post(f"{AUTH}/email-verification/send", headers=user.headers).json()["required"] is False
    assert client.post("/api/v1/jobs", json=JOB, headers=user.headers).status_code == 201
    assert confirm(client, user, outbox[-1][2]).json()["verified"] is True


def test_nobody_is_blocked_while_email_is_off(client, db, outbox, monkeypatch):
    user = register(client)
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "")
    assert client.post("/api/v1/jobs", json=JOB, headers=user.headers).status_code == 201
    assert client.post(f"{AUTH}/email-verification/send", headers=user.headers).status_code == 503


def test_mistyped_email_can_be_corrected_until_confirmed(client, db, outbox):
    user, taken = register(client), register(client)
    first_code = outbox[0][2]
    forgot(client, user.email)
    new_email = f"{uuid4().hex}@example.com"

    def change(email, password=OLD):
        return client.post(f"{AUTH}/email-verification/change-email",
                           json={"email": email, "password": password}, headers=user.headers)

    assert change(new_email, "WrongPassword1!").status_code == 403
    assert change(taken.email).status_code == 409
    assert change(new_email).json()["email"] == new_email
    assert outbox[-1][:2] == ("email_verification", new_email)
    assert db.get(PasswordReset, user.id) is None
    assert confirm(client, user, first_code).status_code == 400
    assert confirm(client, user, outbox[-1][2]).status_code == 200
    assert change(f"{uuid4().hex}@example.com").status_code == 409


def test_admin_can_let_an_account_work_unconfirmed(client, db, outbox):
    admin, user = make_admin(client, db), register(client)
    url = f"/api/v1/admin/email-verifications/{user.id}/waive"
    assert client.post(url, headers=user.headers).status_code == 403
    assert client.post(url, headers=admin.headers).json()["required"] is False
    assert db.get(EmailVerification, user.id).required is False
    assert client.post("/api/v1/jobs", json=JOB, headers=user.headers).status_code == 201


# ---------------------------------------- sending and scripts

def test_email_contents_and_failures(monkeypatch, caplog):
    sent = []
    monkeypatch.setattr(email_sender, "deliver", lambda *args: sent.append(args))
    email_sender.send_code("password_reset", "a@example.com", "12345678")
    email_sender.send_code("password_reset", "a@x.test", "12345678")
    assert sent == []
    email_sender.send_code("password_reset", "a@gmail.com", "12345678")
    [(to, subject, body)] = sent
    assert to == "a@gmail.com" and "1234 5678" in body and "1234" not in subject

    def refuse(*args):
        raise smtplib.SMTPServerDisconnected("a@gmail.com 12345678")

    monkeypatch.setattr(email_sender, "deliver", refuse)
    email_sender.send_code("password_reset", "a@gmail.com", "12345678")
    assert "SMTPServerDisconnected" in caplog.text
    assert "a@gmail.com" not in caplog.text and "12345678" not in caplog.text


def test_setup_saves_only_after_a_test_email(monkeypatch, tmp_path, capsys):
    env = tmp_path / ".env"
    env.write_text("DB_NAME=shop\nSMTP_PASSWORD=old\n", encoding="utf-8")
    monkeypatch.setattr(setup_email, "ENV_FILE", env)
    monkeypatch.setattr("sys.argv", ["setup_email"])
    monkeypatch.setattr("builtins.input", lambda _: "Me@Gmail.com ")
    monkeypatch.setattr("getpass.getpass", lambda _: "abcd efgh ijkl mnop")

    def refuse(*args, **kwargs):
        raise smtplib.SMTPAuthenticationError(535, b"no")

    monkeypatch.setattr(setup_email, "deliver", refuse)
    assert setup_email.main() == 1
    assert "SMTP_PASSWORD=old" in env.read_text()

    monkeypatch.setattr(setup_email, "deliver", lambda *args, **kwargs: None)
    assert setup_email.main() == 0
    assert env.read_text().splitlines() == [
        "DB_NAME=shop", "SMTP_USERNAME=me@gmail.com", "SMTP_PASSWORD=abcdefghijklmnop"]
    assert "abcdefghijklmnop" not in capsys.readouterr().out

    monkeypatch.setattr("sys.argv", ["setup_email", "--off"])
    assert setup_email.main() == 0
    assert env.read_text() == "DB_NAME=shop\n"


def test_admin_script_changes_admins_only(client, db):
    admin, user = make_admin(client, db), register(client)
    assert reset_admin_password(db, user.email, NEW) is False
    assert reset_admin_password(db, admin.email.upper(), NEW) is True
    assert verify_password(NEW, db.get(User, admin.id).password_hash)
    assert client.post(f"{AUTH}/refresh", json={"refresh_token": admin.refresh}).status_code == 401
