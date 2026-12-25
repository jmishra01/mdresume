"""Print HTML to PDF with an installed Chromium-based browser."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pypdf import PdfReader

from . import ResumeError

_COMMANDS = (
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
    "microsoft-edge", "microsoft-edge-stable", "chrome", "msedge",
)
_MAC_APPS = ("Google Chrome", "Chromium", "Microsoft Edge", "Brave Browser")
_WINDOWS_APPS = (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe")


def find_browser() -> str | None:
    if chosen := os.environ.get("MDRESUME_BROWSER"):
        found = shutil.which(chosen)
        if not found:
            raise ResumeError(f"MDRESUME_BROWSER is set to '{chosen}', which is not a program I can run.")
        return found
    candidates: list[Path] = []
    if sys.platform == "darwin":
        for root in (Path("/Applications"), Path.home() / "Applications"):
            candidates += [root / f"{app}.app/Contents/MacOS/{app}" for app in _MAC_APPS]
    elif sys.platform == "win32":
        for var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            if root := os.environ.get(var):
                candidates += [Path(root) / app for app in _WINDOWS_APPS]
    for path in candidates:
        if path.is_file():
            return str(path)
    return next((p for c in _COMMANDS if (p := shutil.which(c))), None)


def read_pages(pdf: Path) -> list[str]:
    """Return the text of each page, much as a program that scans resumes would see it."""
    return [page.extract_text() for page in PdfReader(pdf).pages]


def write_pdf(html: str, target: Path, timeout: float = 60) -> int:
    """Write the PDF and return its page count."""
    browser = find_browser()
    if not browser:
        raise ResumeError(
            "PDF output needs Chrome, Edge or Chromium, and none was found. "
            "Install one, or set MDRESUME_BROWSER to its path."
        )
    with tempfile.TemporaryDirectory(prefix="mdresume-", ignore_cleanup_errors=True) as tmp:
        page, output = Path(tmp, "resume.html"), Path(tmp, "resume.pdf")
        page.write_text(html, encoding="utf-8")
        command = [
            browser, "--headless=new", "--disable-gpu", "--no-first-run",
            "--no-default-browser-check", "--disable-extensions",
            f"--user-data-dir={Path(tmp, 'profile')}",
            "--no-pdf-header-footer", f"--print-to-pdf={output}", page.as_uri(),
        ]
        detail = ""
        try:
            result = subprocess.run(command, capture_output=True, timeout=timeout)
            lines = result.stderr.decode(errors="replace").strip().splitlines()
            detail = f" {lines[-1]}" if lines else ""
        except subprocess.TimeoutExpired:
            detail = f" It did not finish within {timeout:g} seconds."
        except OSError as exc:
            detail = f" {exc}"
        try:
            pages = len(PdfReader(output).pages)
        except Exception as exc:  # missing or incomplete file
            raise ResumeError(f"The browser could not create the PDF.{detail}") from exc
        shutil.copyfile(output, target)
    return pages
