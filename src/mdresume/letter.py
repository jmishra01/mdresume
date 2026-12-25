"""Parse a cover letter, which borrows its header and style from the resume."""

from __future__ import annotations

from dataclasses import dataclass, field

from markdown_it import MarkdownIt

from . import ResumeError
from .parser import detail, split_front_matter


@dataclass
class Letter:
    to: list[str] = field(default_factory=list)
    date: str = ""
    subject: str = ""
    body: str = ""  # HTML
    version: str | None = None
    theme: str = ""


def parse_letter(text: str) -> Letter:
    meta, body = split_front_matter(text.removeprefix("\ufeff").replace("\r\n", "\n"))
    to = meta.get("to") or []
    if isinstance(to, str):
        to = to.splitlines()
    if not isinstance(to, list) or not all(isinstance(line, str) for line in to):
        raise ResumeError("'to' at the top of the letter must be a list of lines, for example '[Acme Corp, Berlin]'. "
                          "Put quotes around lines that contain ': '.")
    return Letter(
        to=[line.strip() for line in to if line.strip()],
        date=detail(meta, "date"),
        subject=detail(meta, "subject"),
        body=MarkdownIt("commonmark").enable(["table", "strikethrough"]).render(body).strip(),
        version=detail(meta, "for") or None,
        theme=detail(meta, "theme"),
    )
