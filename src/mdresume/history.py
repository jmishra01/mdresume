"""Start a git history for a resume folder."""

from __future__ import annotations

import shutil
import subprocess
from importlib.resources import files
from pathlib import Path

from . import ResumeError

WORKFLOW = Path(".github", "workflows", "resume.yml")


def _git(folder: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=folder, capture_output=True, text=True, errors="replace"
    )


def _add(target: Path, sample: str) -> bool:
    """Copy a sample file, unless the target exists."""
    if target.exists():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text((files("mdresume") / "sample" / sample).read_text(encoding="utf-8"), encoding="utf-8")
    return True


def start_history(folder: Path, names: list[str]) -> str:
    """Create a repository, commit only `names` and the files added here, and return a message."""
    if not shutil.which("git"):
        return "Git is not installed, so no history was started."
    if _git(folder, "rev-parse", "--is-inside-work-tree").stdout.strip() == "true":
        return (
            "Already in a git project, so git was left as it is.\n"
            "To have GitHub rebuild your resume on every push, run: mdresume init --publish"
        )
    if folder.resolve() == Path.home().resolve():
        return "This is your home folder, so no git project was created. Use a separate folder for your resume."

    result = _git(folder, "init")
    if result.returncode:
        return f"Git could not start a history: {_last_line(result)}"
    ignore = folder / ".gitignore"
    _add(ignore, "gitignore")
    _add(folder / WORKFLOW, "workflow.yml")
    names = [*names, ignore.name, WORKFLOW.as_posix()]
    result = _git(folder, "add", "--", *names)
    if not result.returncode:
        result = _git(folder, "commit", "-m", "Start resume", "--", *names)
    if result.returncode:
        if _git(folder, "var", "GIT_AUTHOR_IDENT").returncode:
            return (
                "Created a git project, but git needs your name and email before the first commit:\n"
                '  git config --global user.name "Your Name"\n'
                '  git config --global user.email "you@example.com"\n'
                '  git commit -m "Start resume"'
            )
        return f"Created a git project, but the first commit failed: {_last_line(result)}"
    return "Created a git project with a first commit"


def add_workflow(folder: Path) -> str:
    """Add the GitHub workflow to an existing repository, without committing it."""
    if not shutil.which("git"):
        raise ResumeError("Git is not installed.")
    if _git(folder, "rev-parse", "--is-inside-work-tree").stdout.strip() != "true":
        raise ResumeError("This is not a git project. Run 'mdresume init' to start one, with the workflow in it.")
    if _git(folder, "rev-parse", "--show-prefix").stdout.strip():
        raise ResumeError("GitHub only runs workflows from the top folder of a project, so run this there.")
    target = folder / WORKFLOW
    if not _add(target, "workflow.yml"):
        return f"Kept existing {target}"
    return f"Created {target}. Commit and push it to have GitHub rebuild your resume on every push."


def _last_line(result: subprocess.CompletedProcess) -> str:
    lines = (result.stderr.strip() or result.stdout.strip()).splitlines()
    return lines[-1] if lines else "unknown error"
