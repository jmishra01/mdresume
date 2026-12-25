"""Leave private contact details out of a resume that will be posted online."""

from __future__ import annotations

import re
from html import unescape
from urllib.parse import unquote

from . import ResumeError
from .parser import Resume

DEFAULT_PRIVATE = ["email", "phone"]
_KINDS = ("email", "phone", "location", "website")
_SCHEMES = {"email": "mailto:", "phone": "tel:"}
_NUMBER = re.compile(r"\d(?:[\s().+/\-\u2010-\u2013]*\d){5,}")


def hide_private(resume: Resume) -> dict[str, str]:
    """Remove the details listed under `private`, and return the email and phone removed."""
    private = resume.meta.get("private", DEFAULT_PRIVATE)
    if isinstance(private, str):
        private = [private] if private else []
    if not isinstance(private, list) or not all(isinstance(p, str) for p in private):
        raise ResumeError("'private' must be a list, for example '[email, phone]'.")
    private = [p.strip().lower() for p in private]
    if unknown := [p for p in private if p not in _KINDS]:
        raise ResumeError(f"'private' lists '{unknown[0]}'. Choose from: {', '.join(_KINDS)}.")

    hidden = {c.kind: c.text for c in resume.contacts if c.kind in private and c.kind in _SCHEMES}
    schemes = tuple(_SCHEMES[p] for p in private if p in _SCHEMES)
    resume.contacts = [
        c for c in resume.contacts
        if c.kind not in private and not (schemes and c.url.lower().startswith(schemes))
    ]
    return hidden


def check_hidden(html: str, hidden: dict[str, str]) -> None:
    """Stop if a hidden email or phone number is still somewhere in the page."""
    page = unquote(unescape(html)).lower()
    for kind, value in hidden.items():
        if kind == "email":
            found = value.lower() in page
        else:
            # Compare the last digits, since the country code may be written differently.
            digits = re.sub(r"\D", "", value)[-8:]
            found = len(digits) > 5 and any(digits in re.sub(r"\D", "", n) for n in _NUMBER.findall(page))
        if found:
            raise ResumeError(
                f"Your {kind} is still in the text of the resume, so no public version was created. "
                f"Remove it there. To show it on purpose, set 'private' at the top of the file "
                f"to a list without '{kind}'."
            )
