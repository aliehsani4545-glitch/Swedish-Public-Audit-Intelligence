"""Tests for the PDF reader. All PDFs are small files created by the tests."""

import pymupdf
import pytest

from audit_intelligence.pdf_reader import PdfReadError, main, read_pdf


def make_pdf(path, texts, title="", labels=None, **save_options):
    """Create a PDF with one page per text. An empty text gives a page without text."""
    document = pymupdf.open()
    for text in texts:
        page = document.new_page()
        if text:
            page.insert_text((72, 72), text)
    if title:
        document.set_metadata({"title": title})
    if labels:
        document.set_page_labels(labels)
    document.save(path, **save_options)
    document.close()
    return path


def test_each_page_keeps_its_own_text_and_number(tmp_path):
    report = read_pdf(make_pdf(tmp_path / "r.pdf", ["Första sidan", "Andra sidan", "Tredje sidan"], title="Rapport"))

    assert [(p.number, p.text) for p in report.pages] == [
        (1, "Första sidan"),
        (2, "Andra sidan"),
        (3, "Tredje sidan"),
    ]
    assert report.page(2).text == "Andra sidan"
    assert report.title == "Rapport"
    assert report.file_name == "r.pdf"
    assert report.repaired is False


def test_swedish_characters_are_preserved(tmp_path):
    text = "Åtgärder för ökad säkerhet: 1,5 miljoner"
    assert read_pdf(make_pdf(tmp_path / "r.pdf", [text])).page(1).text == text


def test_page_without_text_is_reported_and_does_not_shift_numbers(tmp_path):
    report = read_pdf(make_pdf(tmp_path / "r.pdf", ["Ett", "", "Tre"]))

    assert report.empty_pages == [2]
    assert report.page(3).text == "Tre"


def test_page_labels_are_kept_apart_from_pdf_page_numbers(tmp_path):
    labels = [
        {"startpage": 0, "prefix": "", "style": "r", "firstpagenum": 1},
        {"startpage": 2, "prefix": "", "style": "D", "firstpagenum": 1},
    ]
    report = read_pdf(make_pdf(tmp_path / "r.pdf", ["a", "b", "c"], labels=labels))

    assert [(p.number, p.label) for p in report.pages] == [(1, "i"), (2, "ii"), (3, "1")]


@pytest.mark.parametrize("number", [0, -1, 3])
def test_page_that_does_not_exist_is_refused(tmp_path, number):
    report = read_pdf(make_pdf(tmp_path / "r.pdf", ["Ett", "Två"]))
    with pytest.raises(ValueError, match="does not exist"):
        report.page(number)


def test_missing_file(tmp_path):
    with pytest.raises(PdfReadError, match="File not found"):
        read_pdf(tmp_path / "missing.pdf")


@pytest.mark.parametrize("content", [b"", b"This is a text file", b"<html>Not found</html>"])
def test_file_that_is_not_a_pdf(tmp_path, content):
    path = tmp_path / "fake.pdf"
    path.write_bytes(content)
    with pytest.raises(PdfReadError, match="not a PDF"):
        read_pdf(path)


def test_damaged_pdf_without_usable_content(tmp_path):
    path = tmp_path / "damaged.pdf"
    path.write_bytes(b"%PDF-1.7\nthis is not valid PDF content")
    with pytest.raises(PdfReadError):
        read_pdf(path)


def test_repaired_pdf_is_flagged(tmp_path):
    path = make_pdf(tmp_path / "r.pdf", ["Ett", "Två"])
    data = path.read_bytes()
    path.write_bytes(data[: data.rindex(b"xref")])  # Remove the index at the end of the file.
    assert read_pdf(path).repaired is True


def test_password_protected_pdf(tmp_path):
    path = make_pdf(
        tmp_path / "locked.pdf", ["Hemligt"], encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="u", owner_pw="o"
    )
    with pytest.raises(PdfReadError, match="password-protected"):
        read_pdf(path)


def test_pdf_without_any_text(tmp_path):
    with pytest.raises(PdfReadError, match="no readable text"):
        read_pdf(make_pdf(tmp_path / "scanned.pdf", ["", ""]))


def test_command_line_summary_and_page(tmp_path, capsys):
    path = str(make_pdf(tmp_path / "r.pdf", ["Ett", "", "Tre"]))

    assert main([path]) == 0
    summary = capsys.readouterr().out
    assert "Pages:              3" in summary
    assert "Pages without text: 2" in summary

    assert main([path, "--page", "3"]) == 0
    assert capsys.readouterr().out == "--- PDF page 3 ---\nTre\n"


def test_command_line_error_has_no_traceback(tmp_path, capsys):
    assert main([str(tmp_path / "missing.pdf")]) == 1
    assert capsys.readouterr().err.startswith("Error: File not found")
