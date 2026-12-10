import subprocess
import sys

from edumind_io import get_format
from edumind_io.cli import EXIT_FAILURE, EXIT_OK, EXIT_ROW_ERRORS, main


def test_formats(capsys):
    assert main(["formats"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "aiken" in out and ".xlsx" in out


def test_validate_ok(data_dir, capsys):
    assert main(["validate", str(data_dir / "questions.csv")]) == EXIT_OK
    assert "To'g'ri savollar: 4, xato qatorlar: 0" in capsys.readouterr().out


def test_validate_with_errors(data_dir, capsys):
    path = data_dir / "broken.txt"
    assert main(["validate", str(path), "--format", "aiken"]) == EXIT_ROW_ERRORS
    captured = capsys.readouterr()
    assert "xato qatorlar: 4" in captured.out
    assert "13-qator" in captured.err


def test_convert(data_dir, tmp_path, capsys):
    dst = tmp_path / "questions.xlsx"
    assert main(["convert", str(data_dir / "questions.csv"), str(dst)]) == EXIT_OK
    assert "4 ta savol yozildi" in capsys.readouterr().out
    assert len(get_format("xlsx").read(dst)) == 4


def test_convert_reports_skipped(data_dir, tmp_path, capsys):
    dst = tmp_path / "q.aiken"
    assert main(["convert", str(data_dir / "questions.csv"), str(dst)]) == EXIT_OK
    assert "2 ta savol bu formatda saqlanmaydi" in capsys.readouterr().out


def test_convert_with_row_errors(data_dir, tmp_path, capsys):
    dst = tmp_path / "out.csv"
    assert main(["convert", str(data_dir / "broken.csv"), str(dst)]) == EXIT_ROW_ERRORS
    assert "5 ta xato qator o'tkazib yuborildi" in capsys.readouterr().out
    assert dst.exists()


def test_convert_strict(data_dir, tmp_path, capsys):
    dst = tmp_path / "out.csv"
    args = ["convert", str(data_dir / "broken.csv"), str(dst), "--strict"]
    assert main(args) == EXIT_ROW_ERRORS
    assert "fayl yozilmadi" in capsys.readouterr().err
    assert not dst.exists()


def test_unknown_format_and_missing_file(tmp_path, capsys):
    assert main(["validate", "x.docx"]) == EXIT_FAILURE
    assert main(["validate", str(tmp_path / "yoq.csv")]) == EXIT_FAILURE
    assert capsys.readouterr().err.count("Xato:") == 2


def test_python_dash_m(data_dir, tmp_path):
    dst = tmp_path / "q.aiken"
    proc = subprocess.run(
        [sys.executable, "-m", "edumind_io", "convert", str(data_dir / "questions.txt"), str(dst)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert dst.read_text(encoding="utf-8").count("ANSWER:") == 2
