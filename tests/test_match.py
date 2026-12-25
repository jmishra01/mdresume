import io

import pytest

from mdresume import cli
from mdresume.match import match, resume_text
from mdresume.parser import parse

POSTING = """Senior Backend Engineer

About the role
We are looking for an engineer. You'll build services with Python/Django, Postgres and Kubernetes (k8s).

REQUIREMENTS
- terraform, CI/CD and gRPC
- Experience with Go or C++, and R for analysis
Your Profile:
- You value reliability. Reliability matters on Mondays and Friday.
Apply at https://Jobs.Acme.test/Now or Jobs@Acme.test
"""


def names(posting, resume=""):
    result = match(posting, resume)
    return result.found + result.missing


def test_finds_skills_and_leaves_out_ordinary_words():
    assert names(POSTING) == [
        "Backend Engineer", "Python", "Django", "Postgres", "Kubernetes", "terraform", "CI/CD", "gRPC", "Go", "C++", "R",
    ]
    assert match(POSTING, "").repeated == [("reliability", 2)]


@pytest.mark.parametrize("wanted, resume", [
    ("We use Kubernetes", "Ran k8s clusters"),
    ("We use k8s", "Kubernetes"),
    ("We use PostgreSQL", "Postgres"),
    ("Strong project management", "Project-Management"),
    ("We use REST APIs", "Built a REST API"),
    ("We write Golang", "Services in Go"),
    ("You know Google Cloud", "Moved to Google Cloud Platform"),
])
def test_the_same_skill_written_differently(wanted, resume):
    result = match(wanted, resume)
    assert len(result.found) == 1 and not result.missing


@pytest.mark.parametrize("wanted, resume", [
    ("We use Java", "JavaScript"),
    ("We write Golang", "We go to market"),
    ("We use C++", "Vitamin C"),
    ("We use React", "Reactive systems"),
])
def test_different_words_do_not_match(wanted, resume):
    assert not match(wanted, resume).found


def test_repeated_words_match_in_other_forms():
    posting = "Mentor engineers. Mentoring matters. Forecasts and a forecast."
    assert [word for word, _ in match(posting, "").repeated] == ["mentor", "forecasts"]
    assert match(posting, "Mentored two people, forecasting sales").repeated == []


def test_resume_text_has_all_parts():
    text = resume_text(parse(
        "---\ntitle: Lead\nsidebar: [Skills]\n---\n\nIntro\n\n## Work\n\n### Dev | Acme & Co | Berlin | 2020\n\n- **Go**\n\n"
        "## Skills\n\n- Rust\n"
    ))
    for word in ("Lead", "Intro", "Dev", "Acme & Co", "Go", "Rust"):
        assert word in text


RESUME = """---
name: J
versions:
  backend:
  data:
---
## Work

- Python
- Postgres {for: backend}
- Terraform {for: backend, data}
"""


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "resume.md").write_text(RESUME)
    (tmp_path / "job.txt").write_text(POSTING, encoding="utf-8")
    return tmp_path


def test_command_compares_versions(folder, capsys):
    assert cli.main(["match", "job.txt"]) == 0
    out = capsys.readouterr().out
    assert "has 3 of the 11" in out
    assert "--for backend: 3 of 11" in out and "--for data: 2 of 11" in out
    assert "reliability (2 times)" in out
    assert sorted(p.name for p in folder.iterdir()) == ["job.txt", "resume.md"]


def test_command_shows_what_a_version_leaves_out(folder, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(POSTING))
    assert cli.main(["match", "-", "--for", "data"]) == 0
    out = capsys.readouterr().out
    assert "not in the 'data' version:\n  Postgres\n" in out
    assert "By version" not in out


def test_command_mistakes(folder, capsys):
    assert cli.main(["match", "gone.txt"]) == 1
    assert "gone.txt was not found" in capsys.readouterr().err
    (folder / "job.txt").write_text(" \n")
    assert cli.main(["match", "job.txt"]) == 1
    assert "is empty" in capsys.readouterr().err
    (folder / "job.txt").write_text("We are looking for you.")
    assert cli.main(["match", "job.txt"]) == 0
    assert "No skills" in capsys.readouterr().out
