"""Set a new password for an administrator who is locked out.

Runs only on the computer that holds the database:
    python -m app.scripts.reset_admin_password --email you@example.com
The new password is typed twice and never shown, printed or logged.
"""
import argparse
import getpass

from sqlalchemy import select

from app.core.security import PasswordValidationError, hash_password
from app.models import User
from app.repositories import TokenRepository


def reset_admin_password(db, email: str, password: str) -> bool:
    """Return False when no administrator has this email."""
    user = db.scalar(
        select(User)
        .where(User.email == email.strip().lower(), User.is_admin.is_(True))
        .with_for_update()
    )
    if user is None:
        db.rollback()
        return False
    user.password_hash = hash_password(password)
    TokenRepository(db).revoke_all_for_user(user.id)
    db.commit()
    return True


def main() -> int:
    from app.database.connection import SessionLocal

    parser = argparse.ArgumentParser(description="Reset an administrator password")
    parser.add_argument("--email", required=True)
    email = parser.parse_args().email

    print("Nothing appears while you type. That is normal.")
    password = getpass.getpass("New password: ")
    if password != getpass.getpass("Type it again: "):
        print("The two passwords are different. Nothing was changed.")
        return 1
    try:
        with SessionLocal() as db:
            changed = reset_admin_password(db, email, password)
    except PasswordValidationError as exc:
        print(f"{exc}. Nothing was changed.")
        return 1
    if not changed:
        print("No admin account has that email. Nothing was changed.")
        return 1
    print("Password changed. Sign in with the new password.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
