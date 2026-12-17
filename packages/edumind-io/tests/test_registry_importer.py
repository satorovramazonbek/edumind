"""Factory (registry), Template Method (BaseImporter) va convert()."""

import io

import pytest

from edumind_io import (
    BaseImporter,
    QuestionDTO,
    UnknownFormatError,
    available_formats,
    convert,
    get_format,
    get_format_for_path,
    register,
)
from edumind_io.formats import AikenFormat, CsvFormat, FormatAdapter, XlsxFormat
from edumind_io.registry import _REGISTRY


def test_available_formats():
    assert available_formats() == ["aiken", "csv", "gift", "xlsx"]


@pytest.mark.parametrize(
    ("key", "cls"),
    [
        ("xlsx", XlsxFormat),
        ("CSV", CsvFormat),
        ("aiken", AikenFormat),
        (".txt", AikenFormat),
    ],
)
def test_get_format(key, cls):
    assert isinstance(get_format(key), cls)


def test_get_format_for_path():
    assert isinstance(get_format_for_path("dir/savollar.XLSX"), XlsxFormat)
    with pytest.raises(UnknownFormatError, match="kengaytmasi yo'q"):
        get_format_for_path("savollar")


def test_unknown_format_lists_available():
    with pytest.raises(UnknownFormatError, match="aiken, csv, gift, xlsx"):
        get_format("docx")


def test_register_custom_format():
    @register
    class LinesFormat(FormatAdapter):
        """Har bir qator — qisqa javobli savol: ``savol = javob``."""

        name = "lines"
        label = "Lines"
        extensions = ("lines",)

        def read_rows(self, source):
            text = source.read().decode()
            for no, line in enumerate(text.splitlines(), 1):
                q, _, a = line.partition("=")
                yield no, QuestionDTO(text=q.strip(), type="short", answers=[a.strip()])

        def write(self, questions, target):
            return 0

    try:
        (q,) = get_format("lines").read(io.BytesIO(b"2+2 = 4"))
        assert q.answers == ["4"]
    finally:
        _REGISTRY.pop("lines")


class ListImporter(BaseImporter):
    """Saqlashni ro'yxatga yozadigan sinov importeri."""

    def __init__(self, fmt, allowed_topics=None):
        super().__init__(fmt)
        self.saved: list[QuestionDTO] = []
        self.previewed = None
        self.allowed_topics = allowed_topics

    def check(self, question):
        if self.allowed_topics is not None and question.topic not in self.allowed_topics:
            return [f"Mavzu kursda yo'q: {question.topic}"]
        return []

    def preview(self, result):
        self.previewed = result

    def save(self, questions):
        self.saved.extend(questions)
        return len(questions)


def test_importer_runs_all_steps(data_dir):
    importer = ListImporter("csv")
    report = importer.run(data_dir / "questions.csv")
    assert report.ok and not report.dry_run
    assert report.saved == 4 == len(importer.saved)
    assert importer.previewed is report.result


def test_importer_dry_run_does_not_save(data_dir):
    importer = ListImporter(get_format("csv"))
    report = importer.run(data_dir / "questions.csv", dry_run=True)
    assert report.dry_run and report.saved == 0 and importer.saved == []
    assert len(report.result.entries) == 4


def test_importer_all_or_nothing_on_errors(data_dir):
    importer = ListImporter("csv")
    report = importer.run(data_dir / "broken.csv")
    assert not report.ok and report.saved == 0 and importer.saved == []


def test_importer_partial_and_extra_check(data_dir):
    importer = ListImporter("csv", allowed_topics={"Geografiya", "Matematika"})
    importer.allow_partial = True
    report = importer.run(data_dir / "questions.csv")
    assert report.saved == 3
    assert [str(e) for e in report.result.errors] == ["4-qator: Mavzu kursda yo'q: Astronomiya"]


def test_convert_csv_to_aiken(data_dir, tmp_path):
    dst = tmp_path / "out.txt"
    report = convert(data_dir / "questions.csv", dst)
    assert (report.read, report.written, report.skipped) == (4, 2, 2)
    assert len(get_format("aiken").read(dst)) == 2


def test_convert_strict_writes_nothing_on_errors(data_dir, tmp_path):
    dst = tmp_path / "out.xlsx"
    report = convert(data_dir / "broken.csv", dst, strict=True)
    assert len(report.errors) == 5 and report.written == 0
    assert not dst.exists()


def test_convert_with_explicit_formats(data_dir, tmp_path):
    dst = tmp_path / "out.data"
    report = convert(data_dir / "questions.txt", dst, src_format="aiken", dst_format="csv")
    assert report.written == 2
    assert len(get_format("csv").read(dst)) == 2
