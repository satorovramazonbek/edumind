"""Yuklab olinadigan fayl: servislar ``ExportFile`` qaytaradi, view uni javobga aylantiradi."""

from dataclasses import dataclass

from django.http import HttpResponse


@dataclass(frozen=True)
class ExportFile:
    content: bytes
    filename: str
    content_type: str


def file_response(export: ExportFile) -> HttpResponse:
    response = HttpResponse(export.content, content_type=export.content_type)
    response["Content-Disposition"] = f'attachment; filename="{export.filename}"'
    return response
