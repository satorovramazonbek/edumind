import secrets
import string
from decimal import ROUND_HALF_UP, Decimal

INVITE_ALPHABET = string.ascii_uppercase + string.digits
# Chalkashtiriladigan belgilar olib tashlangan
INVITE_ALPHABET = "".join(c for c in INVITE_ALPHABET if c not in "O0I1")


def generate_code(length: int = 8, alphabet: str = INVITE_ALPHABET) -> str:
    """Kriptografik xavfsiz tasodifiy kod (masalan, kurs taklif kodi)."""
    return "".join(secrets.choice(alphabet) for _ in range(length))


def percent(part, whole) -> int | None:
    """Butun foiz, yarmi yuqoriga yaxlitlanadi (62,5 -> 63); ``whole`` 0 bo'lsa ``None``.

    Barcha foizlar shu yerda hisoblanadi: ``round()`` yarmini juft songa yaxlitlaydi
    (62,5 -> 62) va sahifalarda har xil son chiqishiga olib keladi.
    """
    if part is None or not whole:
        return None
    value = Decimal(100) * Decimal(part) / Decimal(whole)
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))
