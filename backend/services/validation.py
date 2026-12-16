import re

_EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)
_PHONE_PATTERN = re.compile(r"\\+?[\\d\\s().-]+\\Z")


def validate_email(email: str | None) -> bool:
    if not isinstance(email, str) or not email.strip():
        return False
    value = email.strip()
    return len(value) <= 254 and bool(_EMAIL_PATTERN.fullmatch(value))


def validate_indian_phone(phone: str | None) -> bool:
    """Accept a 10-digit Indian mobile number with optional +91/91/0 prefix."""
    if not isinstance(phone, str) or not phone.strip():
        return False
    value = phone.strip()
    if not _PHONE_PATTERN.fullmatch(value):
        return False

    digits = re.sub(r"\\D", "", value)
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    return len(digits) == 10 and digits[0] in "6789"


def validate_phone(phone: str | None) -> bool:
    """Validate a general international phone number for chat/AI extraction."""
    if not isinstance(phone, str) or not phone.strip():
        return False
    value = phone.strip()
    if not _PHONE_PATTERN.fullmatch(value):
        return False
    digits = re.sub(r"\\D", "", value)
    return 7 <= len(digits) <= 15


def validate_lead(lead: dict) -> list[str]:
    """Return format errors only; absent optional details are reported separately."""
    if not isinstance(lead, dict):
        return ["Extracted lead must be a JSON object."]

    errors = []
    email = lead.get("email")
    phone = lead.get("phone")

    if email and not validate_email(email):
        errors.append("Invalid email address")
    if phone and not validate_phone(phone):
        errors.append("Invalid phone number")

    return errors
