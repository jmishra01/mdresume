"""Parse resume Markdown into a header, sections and entries."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import yaml
from markdown_it import MarkdownIt

from . import ResumeError
from .versions import select, slug as _slug, version_details

_FRONT_MATTER = re.compile(r"\A---[ \t]*\n(.*?)^---[ \t]*(?:\n|\Z)", re.S | re.M)
_SEPARATOR = re.compile(r"\s+(?<!\\)\|\s+")
_DATE = re.compile(r"\b(?:19|20)\d{2}\b|\b(?:present|current|ongoing|now)\b", re.I)


@dataclass
class Entry:
    """A `### Title | Organisation | Location | Dates` block. Fields hold HTML."""

    title: str
    org: str = ""
    location: str = ""
    date: str = ""
    body: str = ""


@dataclass
class Section:
    title: str
    slug: str
    body: str = ""
    entries: list[Entry] = field(default_factory=list)


@dataclass
class Contact:
    kind: str
    text: str
    url: str = ""


@dataclass
class Resume:
    name: str = ""
    title: str = ""
    contacts: list[Contact] = field(default_factory=list)
    intro: str = ""
    sections: list[Section] = field(default_factory=list)
    sidebar: list[Section] = field(default_factory=list)
    sidebar_position: str = "right"
    versions: list[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)


def parse(text: str, version: str | None = None) -> Resume:
    """Parse the whole resume, or only what belongs in `version`."""
    text = text.removeprefix("\ufeff").replace("\r\n", "\n")
    meta, body = split_front_matter(text)
    versions = version_details(meta)
    if version is not None:
        version = _slug(version)
        meta = {**meta, **versions.get(version, {})}
    resume = Resume(
        name=detail(meta, "name"),
        title=detail(meta, "title"),
        contacts=_contacts(meta),
        meta=meta,
    )

    md = MarkdownIt("commonmark", {"typographer": False}).enable(["table", "strikethrough"])
    env: dict = {}
    tokens = md.parse(body, env)
    selected, resume.versions = select(tokens, md, env, versions, version)
    # A sidebar may name a section that this version leaves out.
    all_sections = _section_slugs(tokens) if version else set()
    tokens = selected

    def inline(source: str) -> str:
        return md.renderInline(source, env)

    pending: list = []
    section: Section | None = None
    entry: Entry | None = None

    def flush() -> None:
        html = md.renderer.render(pending, md.options, env).strip()
        pending.clear()
        if entry is not None:
            entry.body = html
        elif section is not None:
            section.body = html
        else:
            resume.intro = html

    i = 0
    while i < len(tokens):
        token = tokens[i]
        # Only top-level headings define structure, not ones inside quotes or lists.
        if token.type == "heading_open" and token.level == 0:
            source = tokens[i + 1].content
            if token.tag == "h1" and not resume.name and section is None:
                resume.name = _plain(tokens[i + 1])
                i += 3
                continue
            if token.tag == "h2":
                flush()
                entry = None
                section = Section(inline(source), _slug(_plain(tokens[i + 1])))
                resume.sections.append(section)
                i += 3
                continue
            if token.tag == "h3" and section is not None:
                flush()
                entry = _entry(source, inline)
                section.entries.append(entry)
                i += 3
                continue
        pending.append(token)
        i += 1
    flush()
    if version:
        resume.sections = [s for s in resume.sections if s.body or s.entries]
    _move_to_sidebar(resume, all_sections - {s.slug for s in resume.sections})
    return resume


def _section_slugs(tokens: list) -> set[str]:
    return {
        _slug(_plain(tokens[i + 1]))
        for i, token in enumerate(tokens)
        if token.type == "heading_open" and token.level == 0 and token.tag == "h2"
    }


def _move_to_sidebar(resume: Resume, left_out: set[str]) -> None:
    """Move the sections named by `sidebar` out of the main column, in the order given."""
    resume.sidebar_position = detail(resume.meta, "sidebar-position").lower() or "right"
    if resume.sidebar_position not in ("left", "right"):
        raise ResumeError("'sidebar-position' must be 'left' or 'right'.")
    names = resume.meta.get("sidebar") or []
    if isinstance(names, str):
        names = [names]
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise ResumeError("'sidebar' must be a list of section headings, for example '[Skills, Education]'.")
    headings = ", ".join(s.slug.replace("-", " ") for s in resume.sections) or "none"
    for slug in dict.fromkeys(_slug(n) for n in names):
        if slug in left_out:
            continue
        found = [s for s in resume.sections if s.slug == slug]
        if not found:
            name = next(n for n in names if _slug(n) == slug)
            raise ResumeError(f"'sidebar' lists '{name}', but there is no such section. Sections: {headings}.")
        resume.sidebar += found
        resume.sections = [s for s in resume.sections if s.slug != slug]


def split_front_matter(text: str) -> tuple[dict, str]:
    match = _FRONT_MATTER.match(text)
    if not match:
        return {}, text
    try:
        # BaseLoader keeps every value as written, so a phone number such as
        # +15550100 is not turned into an integer.
        meta = yaml.load(match.group(1), Loader=yaml.BaseLoader)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" on line {mark.line + 2}" if mark else ""
        problem = getattr(exc, "problem", None) or "invalid YAML"
        raise ResumeError(
            f"The details at the top of the file are not valid{where}: {problem}. "
            "Put quotes around values that contain ': '."
        ) from exc
    if not meta:
        return {}, text[match.end():]
    if not isinstance(meta, dict):
        raise ResumeError("The details at the top of the file must be 'key: value' lines.")
    return {str(k).lower(): v for k, v in meta.items()}, text[match.end():]


def detail(meta: dict, key: str) -> str:
    """Return a single value from the details at the top of a file."""
    value = meta.get(key, "")
    if not isinstance(value, str):
        raise ResumeError(f"'{key}' at the top of the file must be a single value.")
    return value.strip()


def _contacts(meta: dict) -> list[Contact]:
    contacts = []
    if email := detail(meta, "email"):
        contacts.append(Contact("email", email, f"mailto:{email}"))
    if phone := detail(meta, "phone"):
        contacts.append(Contact("phone", phone, "tel:" + re.sub(r"[^\d+]", "", phone)))
    if location := detail(meta, "location"):
        contacts.append(Contact("location", location))
    if website := detail(meta, "website"):
        contacts.append(Contact("website", _bare(website), _url(website)))

    links = meta.get("links") or []
    if isinstance(links, dict):
        links = [links]
    if not isinstance(links, list):
        raise ResumeError("'links' must be a list, for example '- GitHub: https://github.com/you'.")
    for link in links:
        if isinstance(link, str):
            contacts.append(Contact("link", _bare(link), _url(link)))
        elif isinstance(link, dict) and all(isinstance(v, str) for v in link.values()):
            contacts.extend(Contact("link", label, _url(url)) for label, url in link.items())
        else:
            raise ResumeError("Each item in 'links' must look like '- GitHub: https://github.com/you'.")
    return contacts


def _url(value: str) -> str:
    return value if re.match(r"[a-z][a-z0-9+.-]*:", value, re.I) else f"https://{value}"


def _bare(value: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", value).rstrip("/")


def _entry(source: str, inline) -> Entry:
    parts = [p.strip() for p in _SEPARATOR.split(source) if p.strip()] or [""]
    title, *rest = parts
    date = rest.pop() if rest and _DATE.search(rest[-1]) else ""
    org = rest.pop(0) if rest else ""
    return Entry(inline(title), inline(org), inline(", ".join(rest)), inline(date))


def _plain(token) -> str:
    return "".join(
        " " if t.type in ("softbreak", "hardbreak") else t.content
        for t in token.children or []
        if t.type in ("text", "code_inline", "softbreak", "hardbreak")
    ).strip()
