from concurrent.futures import ThreadPoolExecutor

import pytest

from mdresume import cli, pdf
from mdresume.check import check
from mdresume.parser import parse
from mdresume.render import render, themes

needs_browser = pytest.mark.skipif(not pdf.find_browser(), reason="no Chromium-based browser")
RESUME = """---
name: Zoë Müller
title: Engineer
email: zoe@mueller.test
---

Mentored engineers and shipped projects.

## Work & Life

### Senior Engineer | Größe GmbH | Berlin | 2022 – Present

- Led three engineers

### Engineer | Acme | 2018 – 2022

- Built it

## Skills

- Go
"""
TEXT = """Zoë Müller
Engineer
zoe@mueller.test
Mentored engineers and shipped projects.
WORK & LIFE
Senior Engineer
Größe GmbH · Berlin
2022 – Present
Led three engineers
Engineer
Acme
2018 – 2022
Built it
SKILLS
Go
"""


def messages(source=RESUME, text=TEXT, problem=True):
    return [f.message for f in check(parse(source), text) if f.problem == problem]


def content(body, details="name: J\nemail: j@j.test", problem=True):
    resume = parse(f"---\n{details}\n---\n{body}")
    text = " ".join(_words(resume))
    return " / ".join(f.message for f in check(resume, text) if f.problem == problem)


def _words(resume):
    yield from (resume.name, resume.title, *(c.text for c in resume.contacts))
    for s in resume.sections:
        yield s.title
        for e in s.entries:
            yield from (e.title, e.org, e.location, e.date)


def test_a_good_resume_has_no_findings():
    assert check(parse(RESUME), TEXT) == []


@pytest.mark.parametrize("old, new, expected", [
    ("zoe@mueller.test", "", "The email 'zoe@mueller.test' is missing"),
    ("2018 – 2022", "", "The date '2018 – 2022' is missing"),
    ("SKILLS\nGo", "", "The heading 'Skills' is missing"),
    ("Go", "\ue001 \ufb01", "cannot read (U+E001, U+FB01)"),
])
def test_missing_or_unreadable_text(old, new, expected):
    found = messages(text=TEXT.replace(old, new))
    assert len(found) == 1 and expected in found[0]


def test_text_in_the_wrong_order():
    text = "SKILLS\nGo\n" + TEXT.replace("SKILLS\nGo\n", "")
    assert messages(text=text) == ["In the PDF's text, the heading 'Skills' comes before 'Engineer', not after it."]
    assert messages(text=" \n") == ["The PDF has no text that a program can read."]


def test_scripts_that_cannot_be_read_back_are_skipped():
    source = RESUME + "\n## कौशल\n\n- x\n\n## مهارات\n\n- y\n"
    assert messages(source) == []
    assert ["not checked" in m for m in messages(source, problem=False)] == [True]


@pytest.mark.parametrize("body, expected", [
    ("## A", "The section 'A' is empty"),
    ("## A\n\n### X | 2022 – 2018", "run backwards: 2022 – 2018"),
    ("## A\n\nCut cost by XX%", "still a 'XX%' in 'A'"),
    ("## A\n\n### X | TODO | 2020", "still a 'TODO' in 'X'"),
    ("Hi", "no sections"),
])
def test_content_problems(body, expected):
    found = content(body)
    assert expected in found and " / " not in found


def test_missing_and_example_details():
    found = content("## A\n\nb", "location: Berlin")
    assert "no name" in found and "no email or phone" in found
    assert "'j@example.com' is still an example" in content("## A\n\nb", "name: J\nemail: j@example.com")


@pytest.mark.parametrize("body, expected", [
    ("## A\n\n### X | 2020\n\n### Y", "'Y' has no date, unlike"),
    ("## A\n\n### X | Mar 2020 – May 2021\n\n### Y | March 2019", "such as 'Mar 2020' and 'March 2019'"),
    ("## A\n\n### X | 03/2020\n\n### Y | 2019", "such as '03/2020' and '2019'"),
    ("## A\n\n- short\n  - " + "word " * 41, "has 41 words"),
])
def test_suggestions(body, expected):
    found = content(body, problem=False)
    assert expected in found and " / " not in found and content(body) == ""


@pytest.mark.parametrize("body", [
    "## A\n\n### X\n\n### Y",
    "## A\n\nBuilt a todo app and a TODO list",
    "## A\n\n### X | May 2020 – Jun 2021\n\n### Y | Sept. 2019 – present",
    "## A\n\n### X | 2018 – 2022\n\n### Y | Summer 2017\n\n## B\n\n### Z | June 2012",
])
def test_no_needless_suggestions(body):
    assert content(body, problem=False) == content(body) == ""


@needs_browser
def test_real_pdfs_are_read_without_false_problems(tmp_path):
    long = RESUME.replace("title: Engineer", "title: Engineer\nsidebar: [Skills]") + "\n## More\n\n" + "".join(
        f"### Role {n} with a title that is long enough to wrap in the narrow column | Firm | {2000 + n}\n\n- Did it\n\n"
        for n in range(24)
    )

    def problems(job):
        number, (theme, source) = job
        resume = parse(source)
        target = tmp_path / f"{number}.pdf"
        pdf.write_pdf(render(resume, theme), target)
        return theme, [f.message for f in check(resume, "\n".join(pdf.read_pages(target))) if f.problem]

    jobs = [(theme, source) for theme in themes() for source in (RESUME, long)]
    with ThreadPoolExecutor(2) as pool:
        assert [r for r in pool.map(problems, enumerate(jobs)) if r[1]] == []


@needs_browser
def test_command(tmp_path, capsys):
    source = tmp_path / "resume.md"
    source.write_text(RESUME, encoding="utf-8")
    assert cli.main(["check", str(source)]) == 0
    assert "No problems found" in capsys.readouterr().out

    (tmp_path / "resume.css").write_text(".entry-date { display: none; }")
    assert cli.main(["check", str(source)]) == 1
    out = capsys.readouterr().out
    assert "Problem: The date '2018 – 2022' is missing" in out and "No problems" not in out

    assert cli.main(["check", str(source), "--text"]) == 0
    assert "Größe GmbH" in capsys.readouterr().out
    assert sorted(p.name for p in tmp_path.iterdir()) == ["resume.css", "resume.md"]
