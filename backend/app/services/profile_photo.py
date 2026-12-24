"""Profile photos kept as private files on this computer.

The database stores only the photo's address. The random ID in it names the
file and changes with every upload, so the site never shows an old photo.
"""
import logging
import re
from pathlib import Path
from uuid import uuid4

from app.core.config import settings
from app.services.exceptions import InvalidProfilePhotoError

logger = logging.getLogger(__name__)

MAX_PHOTO_BYTES = 512 * 1024
PHOTO_URL = "/api/v1/profiles/me/photo?v="


def check_photo(data: bytes) -> None:

    if len(data) > MAX_PHOTO_BYTES:
        raise InvalidProfilePhotoError("Photo is too large")

    if not (
        data.startswith(b"\xff\xd8\xff")
        and data.endswith(b"\xff\xd9")
    ):
        raise InvalidProfilePhotoError("Photo must be a JPEG image")


def photo_path(url: str | None) -> Path | None:
    """File behind a stored address, or None when it is not one of ours."""

    if not url or not url.startswith(PHOTO_URL):
        return None

    photo_id = url[len(PHOTO_URL):]

    if not re.fullmatch(r"[0-9a-f]{32}", photo_id):
        return None

    return settings.PROFILE_PHOTO_DIR / f"{photo_id}.jpg"


def save_photo(data: bytes) -> str:

    url = PHOTO_URL + uuid4().hex
    path = photo_path(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)

    return url


def delete_photo(url: str | None) -> None:

    path = photo_path(url)

    if path is None:
        return

    try:
        path.unlink(missing_ok=True)
    except OSError:
        # The profile is already correct; only a stray file is left behind.
        logger.warning("Could not delete an old profile photo file")
