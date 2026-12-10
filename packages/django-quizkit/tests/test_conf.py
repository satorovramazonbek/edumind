import pytest

from quizkit import __version__
from quizkit.conf import DEFAULTS, quizkit_settings


def test_version():
    assert __version__ == "0.1.0"


def test_defaults_used_when_not_overridden():
    assert quizkit_settings.DEFAULT_SCORING == DEFAULTS["DEFAULT_SCORING"]


def test_project_override(settings):
    settings.QUIZKIT = {"DEFAULT_SCORING": "partial"}
    assert quizkit_settings.DEFAULT_SCORING == "partial"
    # boshqa kalitlar standart qiymatda qoladi
    assert quizkit_settings.GRACE_PERIOD_SECONDS == DEFAULTS["GRACE_PERIOD_SECONDS"]


def test_unknown_setting_raises():
    with pytest.raises(AttributeError):
        getattr(quizkit_settings, "DOES_NOT_EXIST")  # noqa: B009
