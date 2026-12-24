from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.config import settings
from app.database.connection import SessionLocal
from app.main import app
from app.models.user import User
from app.services import ProfileService
from app.services.profile_photo import MAX_PHOTO_BYTES, photo_path

PHOTO = "/api/v1/profiles/me/photo"
PROFILE = "/api/v1/profiles/me"
JPEG = b"\xff\xd8\xff\xe0first\xff\xd9"
OTHER_JPEG = b"\xff\xd8\xff\xe0second\xff\xd9"


@pytest.fixture
def photos(tmp_path, monkeypatch):
    folder = tmp_path / "photos"
    monkeypatch.setattr(settings, "PROFILE_PHOTO_DIR", folder)
    return lambda: sorted(p.read_bytes() for p in folder.glob("*"))


@pytest.fixture
def register(photos):
    emails = []
    with TestClient(app) as client:
        def create():
            email = f"{uuid4().hex}@example.com"
            emails.append(email)
            response = client.post("/api/v1/auth/register", json={
                "full_name": "Photo Test User", "email": email,
                "password": "MarketplaceE2ETest123!",
            })
            assert response.status_code == 201
            client.headers["Authorization"] = (
                "Bearer " + response.json()["access_token"]
            )
            return client
        try:
            yield create
        finally:
            with SessionLocal() as db:
                db.execute(delete(User).where(User.email.in_(emails)))
                db.commit()


def test_add_change_and_remove(register, photos):
    client = register()
    assert client.get(PHOTO).status_code == 404

    first = client.put(PHOTO, content=JPEG)
    assert first.status_code == 200
    shown = client.get(PHOTO)
    assert shown.content == JPEG
    assert shown.headers["content-type"] == "image/jpeg"
    assert shown.headers["cache-control"] == "no-store"
    missing = client.get(f"{PROFILE}/completeness").json()["missing_fields"]
    assert "profile_image_url" not in missing

    second = client.put(PHOTO, content=OTHER_JPEG)
    assert second.json()["profile_image_url"] != first.json()["profile_image_url"]
    assert client.get(PHOTO).content == OTHER_JPEG
    assert photos() == [OTHER_JPEG]

    removed = client.delete(PHOTO)
    assert removed.status_code == 200
    assert removed.json()["profile_image_url"] is None
    assert client.get(PHOTO).status_code == 404
    assert photos() == []
    assert client.delete(PHOTO).status_code == 200


def test_photo_is_private(register):
    register().put(PHOTO, content=JPEG)
    client = register()
    assert client.get(PHOTO).status_code == 404
    del client.headers["Authorization"]
    for method in ("GET", "PUT", "DELETE"):
        assert client.request(method, PHOTO).status_code == 401


@pytest.mark.parametrize("data", [
    b"", b"<html></html>", b"\x89PNG\r\n\x1a\n", JPEG[:-1],
    b"\xff\xd8\xff" + b"0" * MAX_PHOTO_BYTES + b"\xff\xd9",
])
def test_bad_files_keep_the_current_photo(register, photos, data):
    client = register()
    client.put(PHOTO, content=JPEG)
    assert client.put(PHOTO, content=data).status_code == 400
    assert client.get(PHOTO).content == JPEG
    assert photos() == [JPEG]


def test_other_profile_edits_keep_the_photo(register, photos):
    client = register()
    client.put(PHOTO, content=JPEG)
    assert client.patch(PROFILE, json={"bio": "Mason"}).status_code == 200
    assert client.get(PHOTO).content == JPEG
    assert client.patch(PROFILE, json={"profile_image_url": None}).status_code == 200
    assert photos() == []


def test_failed_save_keeps_the_old_photo(register, photos, monkeypatch):
    client = register()
    client.put(PHOTO, content=JPEG)
    user_id = client.get(PROFILE).json()["user_id"]
    with SessionLocal() as db:
        monkeypatch.setattr(db, "commit", lambda: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            ProfileService(db).set_photo(user_id, OTHER_JPEG)
    assert client.get(PHOTO).content == JPEG
    assert photos() == [JPEG]


@pytest.mark.parametrize("url", [
    None, "https://example.com/me.jpg", "/api/v1/profiles/me/photo?v=../../.env",
])
def test_only_our_own_addresses_name_a_file(url):
    assert photo_path(url) is None
