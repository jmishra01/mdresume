import pytest
from pypdf import PdfReader

from mdresume import ResumeError, cli, pdf
from mdresume.letter import parse_letter
from mdresume.render import themes

RESUME = """---
name: Jane Doe
title: Engineer
email: jane@jane.test
theme: modern
sidebar: [Skills]
versions:
  backend:
    title: Backend Engineer
---

Resume intro.

## Skills

- Python
"""
LETTER = """---
to: [Hiring Team, "Acme <Corp>"]
date: 25 December 2026
subject: Application
{}
---

Dear team,

I **like** it.
"""


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "resume.md").write_text(RESUME)
    (tmp_path / "resume.css").write_text("/* LOCAL */")
    (tmp_path / "letter.md").write_text(LETTER.format(""))
    return tmp_path


def html(folder, name="letter.html"):
    return (folder / name).read_text("utf-8")


def test_letter_uses_the_resume_header_and_style(folder):
    assert cli.main(["letter", "-f", "html"]) == 0
    page = html(folder)
    for text in ("Jane Doe – Cover letter", '<p class="title">Engineer', "jane@jane.test", "theme-modern", "LOCAL",
                 "Hiring Team<br>Acme &lt;Corp&gt;", "25 December 2026", "Application", "<strong>like</strong>"):
        assert text in page
    # Nothing of the resume below its header, including its sidebar.
    for text in ("Resume intro", "Python", "has-sidebar"):
        assert text not in page


def test_details_can_change_the_version_and_theme(folder):
    (folder / "letter-acme.md").write_text(LETTER.format("for: backend\ntheme: swiss"))
    assert cli.main(["letter", "letter-acme.md", "-f", "html"]) == 0
    page = html(folder, "letter-acme.html")
    assert "Backend Engineer" in page and 'class="theme-swiss is-letter"' in page
    assert cli.main(["letter", "letter-acme.md", "-f", "html", "-t", "compact"]) == 0
    assert "theme-compact" in html(folder, "letter-acme.html")


def test_resume_in_another_folder(folder):
    (folder / "jobs").mkdir()
    (folder / "jobs" / "letter.md").write_text("Hi\n")
    assert cli.main(["letter", "jobs/letter.md", "-f", "html"]) == 1
    assert cli.main(["letter", "jobs/letter.md", "-f", "html", "--resume", "resume.md"]) == 0
    assert "Jane Doe" in html(folder, "jobs/letter.html")


def test_new_creates_a_letter_that_builds(folder, capsys):
    assert cli.main(["letter", "--new"]) == 1
    assert "already exists" in capsys.readouterr().err
    assert "Dear team" in (folder / "letter.md").read_text()

    assert cli.main(["letter", "--new", "letter-acme.md"]) == 0
    assert "mdresume letter letter-acme.md" in capsys.readouterr().out
    assert "{date}" not in (folder / "letter-acme.md").read_text("utf-8")
    assert cli.main(["letter", "letter-acme.md", "-f", "html"]) == 0


@pytest.mark.parametrize("text", ["---\nto: {a: b}\n---\nHi", "---\nto:\n  - Attn: Sam\n---\nHi", "---\ndate: [a]\n---\nHi"])
def test_bad_details_are_reported(text):
    with pytest.raises(ResumeError):
        parse_letter(text)


def test_missing_and_empty_letters(folder, capsys):
    (folder / "letter.md").write_text("---\nsubject: x\n---\n")
    assert cli.main(["letter"]) == 1
    assert "has no text" in capsys.readouterr().err
    (folder / "letter.md").unlink()
    assert cli.main(["letter"]) == 1
    assert "mdresume letter --new" in capsys.readouterr().err


def test_address_can_be_one_text():
    assert parse_letter("---\nto: |\n  Acme\n\n  Berlin\n---\nHi").to == ["Acme", "Berlin"]
    assert parse_letter("Hi").to == []


def test_watch_follows_the_letter_the_resume_and_the_css(folder, monkeypatch):
    seen = []
    monkeypatch.setattr(cli, "_watch", lambda args, build, paths: seen.append((build, [p.name for p in paths])) or 0)
    assert cli.main(["letter", "--watch"]) == 0
    assert seen == [(cli.build_letter, ["letter.md", "resume.md", "resume.css"])]


@pytest.mark.skipif(not pdf.find_browser(), reason="no Chromium-based browser")
def test_letter_pdf_in_every_theme(folder):
    for theme in themes():
        assert cli.main(["letter", "-f", "pdf", "-t", theme]) == 0
        pages = PdfReader(folder / "letter.pdf").pages
        text = pages[0].extract_text()
        assert len(pages) == 1
        assert text.index("Jane Doe") < text.index("Hiring Team") < text.index("Application") < text.index("Dear team")


@pytest.mark.skipif(not pdf.find_browser(), reason="no Chromium-based browser")
def test_long_letter_can_be_fitted(folder, capsys):
    (folder / "letter.md").write_text("Dear team,\n\n" + "A short line.\n\n" * 34)
    assert cli.main(["letter", "-f", "pdf"]) == 0
    assert "(2 pages)" in capsys.readouterr().out
    assert cli.main(["letter", "-f", "pdf", "--fit", "1"]) == 0
    assert "(1 page, fitted" in capsys.readouterr().out
