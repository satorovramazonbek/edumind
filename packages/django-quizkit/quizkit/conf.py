"""quizkit sozlamalari.

Loyiha ``settings.QUIZKIT`` lug'ati orqali istalgan kalitni qayta belgilaydi,
qolganlari quyidagi ``DEFAULTS`` dan olinadi::

    from quizkit.conf import quizkit_settings
    quizkit_settings.DEFAULT_SCORING
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.signals import setting_changed

DEFAULTS: dict[str, Any] = {
    # Standart baholash usuli: all_or_nothing | partial | negative
    "DEFAULT_SCORING": "all_or_nothing",
    # Manfiy baholashda noto'g'ri javob uchun ayiriladigan ulush
    "NEGATIVE_MARKING_PENALTY": 0.25,
    # Savollar "mavzu" bilan bog'lanadigan model ("app_label.Model") yoki None
    "TOPIC_MODEL": None,
    # Test topshirish vaqti tugagandan keyin qo'shimcha imtiyoz (soniya)
    "GRACE_PERIOD_SECONDS": 5,
    # Bazaviy shablon (loyiha o'z shablonini berishi mumkin)
    "BASE_TEMPLATE": "quizkit/base.html",
}


class QuizkitSettings:
    def __init__(self, defaults: dict[str, Any]):
        self._defaults = defaults
        self._cache: dict[str, Any] = {}

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_") or name not in self._defaults:
            raise AttributeError(f"Noma'lum QUIZKIT sozlamasi: {name!r}")
        if name not in self._cache:
            user = getattr(settings, "QUIZKIT", {}) or {}
            self._cache[name] = user.get(name, self._defaults[name])
        return self._cache[name]

    def reload(self) -> None:
        self._cache.clear()


quizkit_settings = QuizkitSettings(DEFAULTS)


def _reload(*, setting: str, **kwargs: Any) -> None:
    if setting == "QUIZKIT":
        quizkit_settings.reload()


setting_changed.connect(_reload)


def get_topic_model():
    """``QUIZKIT["TOPIC_MODEL"]`` dagi model klassi yoki ``None``."""
    from django.apps import apps
    from django.core.exceptions import ImproperlyConfigured

    label = quizkit_settings.TOPIC_MODEL
    if not label:
        return None
    try:
        return apps.get_model(label, require_ready=False)
    except (LookupError, ValueError) as exc:
        raise ImproperlyConfigured(
            f"QUIZKIT['TOPIC_MODEL'] = {label!r}: model topilmadi ('app_label.Model' kerak)"
        ) from exc
