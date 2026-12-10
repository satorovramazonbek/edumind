"""Yordamchi funksiyalar."""

_APOSTROPHES = str.maketrans({"ʻ": "'", "ʼ": "'", "‘": "'", "’": "'", "`": "'"})


def normalize_answer(value: str | None) -> str:
    """Matnli javobni solishtirish uchun: kichik harf, bitta bo'shliq, bir xil apostrof."""
    if not value:
        return ""
    return " ".join(value.translate(_APOSTROPHES).casefold().split())
