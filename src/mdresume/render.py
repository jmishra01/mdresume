"""Render a parsed resume to a single HTML page with its CSS embedded."""

from __future__ import annotations

import re
from importlib.resources import files

from jinja2 import Environment
from markupsafe import Markup

from . import ResumeError
from .letter import Letter
from .parser import Resume

DEFAULT_THEME = "classic"
_ROOT = files("mdresume")


def themes() -> list[str]:
    names = (p.name for p in (_ROOT / "themes").iterdir())
    return sorted(n[:-4] for n in names if n.endswith(".css") and n != "base.css")


def _theme_css(name: str) -> str:
    return (_ROOT / "themes" / f"{name}.css").read_text(encoding="utf-8")


def render(
    resume: Resume, theme: str = DEFAULT_THEME, local_css: str = "", base_url: str = "", fit_css: str = "",
    letter: Letter | None = None,
) -> str:
    """Return the page for a resume, or for a cover letter with the resume's header."""
    if theme not in themes():
        raise ResumeError(f"Unknown theme '{theme}'. Choose from: {', '.join(themes())}.")
    # Separate <style> blocks keep an @import at the top of the local file valid.
    styles = [_theme_css("base"), _theme_css(theme)]
    if fit_css:
        styles.append(fit_css)
    if local_css.strip():
        styles.append(local_css)
    env = Environment(autoescape=True, trim_blocks=True, lstrip_blocks=True)
    env.filters["html"] = Markup
    template = env.from_string((_ROOT / "templates" / "resume.html").read_text(encoding="utf-8"))
    return template.render(
        resume=resume,
        letter=letter,
        theme=theme,
        base_url=base_url,
        lang=resume.meta.get("lang") or "en",
        styles=[re.sub(r"</(?=style)", r"<\\/", css, flags=re.I) for css in styles],
    )
