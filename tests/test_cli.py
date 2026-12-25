import subprocess

import pytest
from pypdf import PdfReader

from mdresume import cli, pdf
from mdresume.render import themes


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    # Use a known git identity, not the settings of whoever runs the tests.
    (tmp_path / "home").mkdir()
    config = tmp_path / "home" / "gitconfig"
    config.write_text("[user]\n\tname = Test\n\temail = test@example.com\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    return tmp_path


def test_init_then_default_build(folder):
    assert cli.main(["init"]) == 0
    assert cli.main(["-f", "html"]) == 0
    assert "Jane Doe" in (folder / "resume.html").read_text("utf-8")


def test_init_keeps_existing_files(folder):
    (folder / "resume.md").write_text("mine")
    assert cli.main(["init"]) == 0
    assert (folder / "resume.md").read_text() == "mine"


def git(folder, *args):
    return subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True).stdout


def test_init_commits_only_resume_files(folder):
    (folder / "private.txt").write_text("x")
    assert cli.main(["init"]) == 0
    assert git(folder, "log", "--format=%s").split("\n")[0] == "Start resume"
    assert git(folder, "ls-files").split() == [
        ".github/workflows/resume.yml", ".gitignore", "resume.css", "resume.md",
    ]
    cli.main(["-f", "html"])
    assert "resume.html" not in git(folder, "status", "--porcelain")


def test_init_leaves_an_existing_git_project_alone(folder, capsys):
    git(folder, "init")
    assert cli.main(["init", "cv"]) == 0
    assert not (folder / "cv" / ".git").exists()
    assert not (folder / "cv" / ".gitignore").exists()
    assert git(folder, "diff", "--cached", "--name-only") == ""
    assert "Already in a git project" in capsys.readouterr().out
    assert not (folder / "cv" / ".github").exists()


def test_init_publish_adds_only_the_workflow(folder, capsys):
    workflow = folder / ".github" / "workflows" / "resume.yml"
    (folder / "resume.md").write_text("mine")
    assert cli.main(["init", "--publish"]) == 1  # not a git project
    git(folder, "init")
    assert cli.main(["init", "--publish"]) == 0
    assert "mdresume resume.md" in workflow.read_text("utf-8")
    assert not (folder / "resume.css").exists()
    assert git(folder, "diff", "--cached", "--name-only") == ""

    workflow.write_text("mine")
    assert cli.main(["init", "--publish"]) == 0
    assert workflow.read_text() == "mine"
    assert "Kept existing" in capsys.readouterr().out


def test_init_publish_needs_the_top_folder_and_a_resume(folder, capsys):
    git(folder, "init")
    assert cli.main(["init", "--publish"]) == 1
    assert "resume.md was not found" in capsys.readouterr().err
    (folder / "cv").mkdir()
    (folder / "cv" / "resume.md").write_text("mine")
    assert cli.main(["init", "cv", "--publish"]) == 1
    assert "top folder" in capsys.readouterr().err
    assert not (folder / "cv" / ".github").exists()


def test_init_no_git(folder):
    assert cli.main(["init", "--no-git"]) == 0
    assert not (folder / ".git").exists() and not (folder / ".gitignore").exists()


def test_init_skips_home_folder(folder, monkeypatch):
    monkeypatch.setattr("pathlib.Path.home", lambda: folder)
    assert cli.main(["init"]) == 0
    assert not (folder / ".git").exists()


def test_init_without_git_identity_explains(folder, capsys):
    (folder / "home" / "gitconfig").write_text("[user]\n\tuseConfigOnly = true\n")
    assert cli.main(["init"]) == 0
    assert "user.email" in capsys.readouterr().out
    assert (folder / "resume.md").exists()


def test_missing_default_file_suggests_init(folder, capsys):
    assert cli.main([]) == 1
    assert "mdresume init" in capsys.readouterr().err


def test_css_order_and_override(folder):
    (folder / "jane.md").write_text("# Jane <b>\n\n## Skills\n")
    (folder / "resume.css").write_text("/* LOCAL */ </style>")
    assert cli.main(["jane.md", "-f", "html", "-t", "modern", "-o", "out"]) == 0
    html = (folder / "out" / "jane.html").read_text("utf-8")
    assert html.index("@page { size") < html.index("bold name, accent") < html.index("LOCAL")
    assert html.count("<style>") == html.count("</style>") == 3
    assert "section-skills" in html

    (folder / "other.css").write_text("/* OTHER */")
    assert cli.main(["jane.md", "-f", "html", "--css", "other.css"]) == 0
    html = (folder / "jane.html").read_text("utf-8")
    assert "OTHER" in html and "LOCAL" not in html


def test_missing_css_and_unknown_theme_fail(folder):
    (folder / "resume.md").write_text("---\nname: J\ntheme: nope\n---\n")
    assert cli.main(["-f", "html"]) == 1
    assert cli.main(["-f", "html", "-t", "classic", "--css", "gone.css"]) == 1


def test_without_browser_html_is_still_written(folder, monkeypatch, capsys):
    monkeypatch.setattr(pdf, "find_browser", lambda: None)
    cli.main(["init"])
    assert cli.main([]) == 1
    assert (folder / "resume.html").exists()
    assert "needs Chrome" in capsys.readouterr().err


@pytest.mark.skipif(not pdf.find_browser(), reason="no Chromium-based browser")
@pytest.mark.parametrize("theme", themes())
def test_pdf(folder, theme):
    cli.main(["init"])
    assert cli.main(["-f", "pdf", "-t", theme, "--max-pages", "1"]) == 0
    pages = PdfReader(folder / "resume.pdf").pages
    assert len(pages) == 1
    # Fonts differ between systems, so lines can wrap in different places.
    text = " ".join(pages[0].extract_text().split())
    assert text.index("Jane Doe") < text.index("Acme Corp") < text.index("Example University")
    assert "Senior Backend Engineer" in text
    assert "first design" in text
    assert not any("\ufb00" <= char <= "\ufb06" for char in text)  # ligatures such as "fi"


@pytest.mark.skipif(not pdf.find_browser(), reason="no Chromium-based browser")
def test_page_limit_warning(folder, capsys):
    (folder / "resume.md").write_text("# J\n\n## A\n\n" + "Line\n\n" * 200)
    assert cli.main(["-f", "pdf", "--max-pages", "1"]) == 0
    assert "over your limit of 1" in capsys.readouterr().err


@pytest.mark.skipif(not pdf.find_browser(), reason="no Chromium-based browser")
@pytest.mark.parametrize("position", ["left", "right"])
@pytest.mark.parametrize("theme", themes())
def test_sidebar_pdf_keeps_columns_apart(folder, theme, position):
    jobs = "".join(f"### Role {n} | Firm | {2000 + n}\n\n- Did useful work\n- And more\n\n" for n in range(24))
    (folder / "resume.md").write_text(
        f"---\nname: J\nsidebar: [Skills]\nsidebar-position: {position}\n---\n\n## Skills\n\n- Python\n- Go\n\n## Work\n\n" + jobs
    )
    assert cli.main(["-f", "pdf", "-t", theme]) == 0
    pages = [page.extract_text() for page in PdfReader(folder / "resume.pdf").pages]
    assert len(pages) > 1
    first = [line.strip().lower() for line in pages[0].splitlines()]
    assert first.index("work") < first.index("skills")
    assert "python" in first[first.index("skills") + 1]
    assert "Role 23" in pages[-1]
