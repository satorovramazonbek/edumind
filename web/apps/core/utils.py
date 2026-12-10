import secrets
import string

INVITE_ALPHABET = string.ascii_uppercase + string.digits
# Chalkashtiriladigan belgilar olib tashlangan
INVITE_ALPHABET = "".join(c for c in INVITE_ALPHABET if c not in "O0I1")


def generate_code(length: int = 8, alphabet: str = INVITE_ALPHABET) -> str:
    """Kriptografik xavfsiz tasodifiy kod (masalan, kurs taklif kodi)."""
    return "".join(secrets.choice(alphabet) for _ in range(length))
