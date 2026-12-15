"""Servis qatlami xatolarini DRF javoblariga aylantirish."""

from contextlib import contextmanager

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers, status
from rest_framework.exceptions import APIException

from apps.assessment.services import AssessmentError, InvalidAnswerError


class Conflict(APIException):
    """So'rov to'g'ri, lekin obyektning hozirgi holatida bajarib bo'lmaydi."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "Amalni hozirgi holatda bajarib bo'lmaydi."
    default_code = "conflict"


@contextmanager
def service_errors(field: str = "non_field_errors"):
    """``ValidationError`` / ``InvalidAnswerError`` -> 400, boshqa ``AssessmentError`` -> 409."""
    try:
        yield
    except DjangoValidationError as exc:
        raise serializers.ValidationError({field: exc.messages}) from exc
    except InvalidAnswerError as exc:
        raise serializers.ValidationError({field: [str(exc)]}) from exc
    except AssessmentError as exc:
        raise Conflict(str(exc)) from exc
