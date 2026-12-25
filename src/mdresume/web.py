"""Build a resume for the web app in `web/`, which runs this package in the browser."""

from __future__ import annotations

from . import ResumeError
from .parser import parse
from .render import DEFAULT_THEME, render, themes


def build(text: str, css: str = "", theme: str = "", version: str = "") -> dict:
    """Return the page and what the app's menus need, or an `error` to show.

    Empty `theme` and `version` mean the file's own theme and the full resume.
    """
    try:
        resume = parse(text)
        versions = resume.versions
        if version in versions:
            resume = parse(text, version)
        else:  # its last tag was just edited away
            version = ""
        file_theme = resume.meta.get("theme") or DEFAULT_THEME
        return {
            "html": render(resume, theme or file_theme, css),
            "name": resume.name,
            "version": version,
            "versions": versions,
            "themes": themes(),
        }
    except ResumeError as exc:
        return {"error": str(exc)}
