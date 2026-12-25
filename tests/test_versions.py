import pytest
from pypdf import PdfReader

from mdresume import ResumeError, cli, pdf
from mdresume.parser import parse
from mdresume.render import render

RESUME = """---
name: Jane
title: Engineer
sidebar: [Papers]
versions:
  backend:
    Title: Backend Engineer
  Data Science:
---

Shared intro.

Data intro. {for: data science}

## Work

### Dev | Acme | 2020 {for: backend}

- Shared
- Latency {for: backend}
  - Nested detail
- Pipeline **fast** {FOR: Backend, Data-Science}

#### Notes

### Analyst | Beta | 2021 {for: data science}

- Charts

## Papers {for: data science}

### One | 2019

## Hobbies

- Chess {for: data science}
"""


def html(version=None):
    return render(parse(RESUME, version))


def test_without_a_version_everything_is_shown_without_tags():
    page = html()
    for text in ("Data intro.", "Latency", "Nested", "Analyst", "Papers", "Chess"):
        assert text in page
    assert "{for" not in page.lower()


def test_version_keeps_shared_and_its_own_content():
    resume = parse(RESUME, "Backend")
    page = render(resume)
    assert resume.title == "Backend Engineer"
    assert resume.intro == "<p>Shared intro.</p>"
    # Hobbies has nothing left. Papers is gone even though the sidebar names it.
    assert [s.slug for s in resume.sections] == ["work"] and resume.sidebar == []
    assert [(e.title, e.date) for e in resume.sections[0].entries] == [("Dev", "2020")]
    for text in ("Shared", "Latency", "Nested detail", "<strong>fast</strong>", "Notes"):
        assert text in page
    assert "Charts" not in page and "{for" not in page.lower()


def test_heading_tag_covers_everything_under_it():
    resume = parse(RESUME, "data science")
    assert resume.title == "Engineer"
    assert [e.title for e in resume.sections[0].entries] == ["Analyst"]
    assert [s.slug for s in resume.sidebar] == ["papers"]
    assert "Notes" not in render(resume) and "Chess" in render(resume)


def test_nested_bullets_and_emptied_lists():
    text = "## A\n\n- One\n  - x {for: a}\n- Two {for: b}\n  - y\n\n> q {for: b}\n"
    body = parse(text, "a").sections[0].body
    assert "<li>x</li>" in body and "Two" not in body and "y" not in body and "blockquote" not in body
    body = parse(text, "b").sections[0].body
    assert body.count("<ul>") == 2 and "x" not in body and "<li>y</li>" in body


def test_tag_in_code_is_left_alone():
    assert "{for: a}" in parse("Use `{for: a}`").intro


@pytest.mark.parametrize(
    "text, version, message",
    [
        ("- x {for: a}", "b", "no version 'b'. Versions: a"),
        ("- x", "b", "Mark content with '{for: b}'"),
        ("- x {for: }", None, "needs a version name"),
        ("- x {for: a} y", None, "at the end of"),
        ("- x {for: a} {for: b}", None, "at the end of"),
        ("| a |\n|---|\n| b {for: a} |", None, "at the end of"),
        ("---\nversions:\n  a:\n---\n- x {for: aa}", None, "'{for: aa}' is not one of"),
        ("---\nversions: a\n---\n", None, "'versions' must"),
        ("---\nversions:\n  a: Title\n---\n", None, "'versions' must"),
    ],
)
def test_mistakes_are_reported(text, version, message):
    with pytest.raises(ResumeError) as error:
        parse(text, version)
    assert message in str(error.value)


def test_output_has_its_own_name(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "resume.md").write_text(RESUME)
    assert cli.main(["-f", "html", "--for", "Data Science"]) == 0
    assert [p.name for p in tmp_path.glob("*.html")] == ["resume-data-science.html"]
    assert cli.main(["-f", "html", "--for", "typo"]) == 1


@pytest.mark.skipif(not pdf.find_browser(), reason="no Chromium-based browser")
def test_version_pdf(tmp_path):
    (tmp_path / "cv.md").write_text(RESUME)
    assert cli.main([str(tmp_path / "cv.md"), "-f", "pdf", "--for", "backend"]) == 0
    text = PdfReader(tmp_path / "cv-backend.pdf").pages[0].extract_text()
    assert "Latency" in text and "Charts" not in text and "{for" not in text
