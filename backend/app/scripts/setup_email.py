"""Let WorkConnect send email from a Gmail account.

Run it on the computer that runs the backend:
    python -m app.scripts.setup_email
It asks for the address and its Google app password, sends a test email to that
same address, and only then saves both in backend/.env (which Git ignores).
The password is not shown while typing. Use --off to stop sending email.
"""
import argparse
import getpass
import smtplib

from pathlib import Path

from app.core.config import BASE_DIR
from app.services.email_sender import deliver

ENV_FILE = BASE_DIR / ".env"
NAMES = ("SMTP_USERNAME", "SMTP_PASSWORD")


def save(path: Path, values: dict[str, str]) -> None:
    """Replace these settings in the file and leave every other line alone."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    kept = [line for line in lines if line.partition("=")[0].strip() not in NAMES]
    kept += [f"{name}={value}" for name, value in values.items()]
    temporary = path.with_name(path.name + ".new")
    temporary.write_text("\n".join(kept) + "\n", encoding="utf-8")
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Set up outgoing email")
    parser.add_argument("--off", action="store_true", help="stop sending email")
    if parser.parse_args().off:
        save(ENV_FILE, {})
        print("Email sending is off. Restart the backend tab.")
        return 0

    username = input("Gmail address: ").strip().lower()
    print("Paste the 16-letter app password. Nothing appears while you paste. That is normal.")
    # Google shows the app password in groups with spaces between them.
    password = "".join(getpass.getpass("App password: ").split())
    if "@" not in username or len(password) != 16 or not password.isascii() or not password.isalnum():
        print("That is not a Gmail address and a 16-letter app password. Nothing was saved.")
        return 1

    print("Sending a test email...")
    try:
        deliver(username, "WorkConnect email test", "WorkConnect can send email now.\n",
                username=username, password=password)
    except smtplib.SMTPAuthenticationError:
        print("Google refused the sign-in. Check the address and the app password. Nothing was saved.")
        return 1
    except (OSError, smtplib.SMTPException) as exc:
        print(f"The email could not be sent ({type(exc).__name__}). Nothing was saved.")
        return 1

    save(ENV_FILE, {"SMTP_USERNAME": username, "SMTP_PASSWORD": password})
    print(f"Saved. Check the inbox of {username} for the test email, then restart the backend tab.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
