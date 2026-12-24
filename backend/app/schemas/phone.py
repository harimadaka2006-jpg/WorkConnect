import re


INVALID_PHONE_MESSAGE = (
    "Enter a valid 10-digit Indian mobile number"
)


def normalize_indian_mobile(value):
    """Return +91 and 10 digits, or None when the value is blank.

    Used on requests only. Responses must not use it, because older
    accounts can still hold numbers saved before this rule.
    """

    if value is None or not isinstance(value, str):
        return value

    value = re.sub(r"[\s()-]", "", value)

    if not value:
        return None

    match = re.fullmatch(
        r"(?:\+?91)?([6-9][0-9]{9})",
        value,
    )

    if match is None:
        raise ValueError(INVALID_PHONE_MESSAGE)

    return "+91" + match.group(1)
