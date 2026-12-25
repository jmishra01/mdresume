"""Start a git history for a resume folder."""

from __future__ import annotations

import shutil
import subprocess
from importlib.resources import files
from pathlib import Path


def _git(folder: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=folder, capture_output=True, text=True, errors="replace"
    )


def start_history(folder: Path, names: list[str]) -> str:
    """Create a repository, commit only `names` and .gitignore, and return a message."""
    if not shutil.which("git"):
        return "Git is not installed, so no history was started."
    if _git(folder, "rev-parse", "--is-inside-work-tree").stdout.strip() == "true":
        return "Already in a git project, so git was left as it is."
    if folder.resolve() == Path.home().resolve():
        return "This is your home folder, so no git project was created. Use a separate folder for your resume."

    result = _git(folder, "init")
    if result.returncode:
        return f"Git could not start a history: {_last_line(result)}"
    ignore = folder / ".gitignore"
    if not ignore.exists():
        content = (files("mdresume") / "sample" / "gitignore").read_text(encoding="utf-8")
        ignore.write_text(content, encoding="utf-8")
    names = [*names, ignore.name]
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


def _last_line(result: subprocess.CompletedProcess) -> str:
    lines = (result.stderr.strip() or result.stdout.strip()).splitlines()
    return lines[-1] if lines else "unknown error"
