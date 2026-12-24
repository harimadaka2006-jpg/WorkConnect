"""Outgoing email over SMTP. Off until SMTP_USERNAME and SMTP_PASSWORD are set."""
from __future__ import annotations

import logging
import re
import smtplib
import ssl

from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from app.core.config import settings


logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 20

# Reserved for tests and examples, so no mailbox can exist there.
UNREACHABLE = re.compile(
    r"[@.](example\.(com|net|org)|example|test|invalid|localhost)$",
    re.IGNORECASE,
)

PURPOSES = {
    "password_reset": (
        "Your WorkConnect password reset code",
        "Use this code to set a new password",
        "కొత్త పాస్‌వర్డ్ పెట్టుకోవడానికి ఈ కోడ్ వాడండి",
        "नया पासवर्ड बनाने के लिए यह कोड लिखें",
    ),
    "email_verification": (
        "Confirm your email for WorkConnect",
        "Use this code to confirm your email",
        "మీ ఇమెయిల్‌ను నిర్ధారించడానికి ఈ కోడ్ వాడండి",
        "अपना ईमेल पक्का करने के लिए यह कोड लिखें",
    ),
}


def deliver(
    to: str,
    subject: str,
    body: str,
    *,
    username: str | None = None,
    password: str | None = None,
) -> None:
    """Send one plain-text email, or raise."""

    username = username or settings.SMTP_USERNAME
    password = password or settings.SMTP_PASSWORD

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = formataddr(("WorkConnect", username))
    message["To"] = to
    message["Message-ID"] = make_msgid(domain=username.rpartition("@")[2])
    message.set_content(body)

    with smtplib.SMTP(
        settings.SMTP_HOST,
        settings.SMTP_PORT,
        timeout=TIMEOUT_SECONDS,
    ) as server:

        server.starttls(context=ssl.create_default_context())
        server.login(username, password)
        server.send_message(message)


def send_code(purpose: str, to: str, code: str) -> None:
    """Email a code in all three languages. Runs after the response is sent."""

    if UNREACHABLE.search(to):
        return

    subject, english, telugu, hindi = PURPOSES[purpose]

    body = (
        f"{code[:4]} {code[4:]}\n\n"
        f"{english}. It works for 30 minutes.\n"
        "If you did not ask for this, ignore this email. "
        "Never share the code with anyone.\n\n"
        f"{telugu}. ఇది 30 నిమిషాలు పనిచేస్తుంది.\n"
        "మీరు అడగకపోతే ఈ ఇమెయిల్‌ను పట్టించుకోకండి. "
        "ఈ కోడ్‌ను ఎవరికీ చెప్పకండి.\n\n"
        f"{hindi}। यह 30 मिनट तक काम करेगा।\n"
        "अगर आपने यह नहीं माँगा, तो इस ईमेल को अनदेखा करें। "
        "यह कोड किसी को न बताएँ।\n"
    )

    try:

        deliver(to, subject, body)

    except Exception as exc:

        # Neither the address nor the code belongs in the log.
        logger.error(
            "email_failed purpose=%s error_type=%s",
            purpose,
            type(exc).__name__,
        )
