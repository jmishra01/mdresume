"""Look for problems in a resume: in the text of its PDF, and in what it says."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from html import unescape

from .parser import Entry, Resume, Section

LONG_BULLET = 40  # words
_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august",
           "september", "october", "november", "december")
_SHORT_MONTHS = {m[:3] for m in _MONTHS} | {"sept"}
_DATE = re.compile(
    r"(?P<iso>\b(?:19|20)\d\d[-/.](?:0[1-9]|1[0-2])\b)|(?P<number>\b\d{1,2}[/.](?:19|20)\d\d\b)"
    r"|(?:(?P<word>[^\W\d_]+)\.?,?\s+)?\b(?:19|20)\d\d\b"
)
_PLACEHOLDER = re.compile(r"\bTODO\b(?! (?:app|list))|\bTBD\b|\bFIXME\b|\b(?i:lorem ipsum)\b|\bXX+%")
_SAMPLE = re.compile(r"\bexample\.(?:com|org|net)\b", re.I)


@dataclass
class Finding:
    message: str
    problem: bool = True  # otherwise only a suggestion


def check(resume: Resume, pdf_text: str) -> list[Finding]:
    """Return the problems first, then the suggestions."""
    findings = [*_check_pdf(resume, pdf_text), *_check_content(resume)]
    return sorted(findings, key=lambda f: not f.problem)


# --- What the PDF's text looks like to a program ---


class _Text:
    """PDF text that can be searched whatever its line breaks, spacing and letter case."""

    def __init__(self, text: str):
        self.text, self.line_starts = "", set()
        for line in text.splitlines():
            self.line_starts.add(len(self.text))
            self.text += _squash(line)

    def find(self, value: str, start: int = 0) -> int:
        """Return where `value` begins, preferring the beginning of a line, or -1."""
        first = at = self.text.find(value, start)
        while at != -1 and at not in self.line_starts:
            at = self.text.find(value, at + 1)
        return first if at == -1 else at


def _squash(value: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value)).casefold()


def _plain(html: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]*>", "", html)).split())


def _unreadable(value: str) -> bool:
    """Whether PDF text extraction reorders the letters, as in Arabic, Hebrew and Hindi."""
    return any(
        unicodedata.category(c) in ("Mn", "Mc") or unicodedata.bidirectional(c) in ("R", "AL")
        for c in unicodedata.normalize("NFC", value)
    )


def _check_pdf(resume: Resume, pdf_text: str) -> list[Finding]:
    if not pdf_text.strip():
        return [Finding("The PDF has no text that a program can read.")]
    findings = []
    text = _Text(pdf_text)
    skipped = False

    def locate(kind: str, value: str, start: int = 0, after: str = "") -> int:
        """Return the position after `value`, or `start` when it is not where it should be."""
        nonlocal skipped
        value = _plain(value)
        wanted = _squash(value)
        if not wanted:
            return start
        if _unreadable(value):
            skipped = True
            return start
        at = text.find(wanted, start)
        if at != -1:
            return at + len(wanted)
        if start and wanted in text.text:
            findings.append(Finding(f"In the PDF's text, the {kind} '{value}' comes before '{after}', not after it."))
        else:
            findings.append(Finding(f"The {kind} '{value}' is missing from the PDF's text."))
        return start

    locate("name", resume.name)
    locate("title", resume.title)
    for contact in resume.contacts:
        locate("link" if contact.kind == "link" else contact.kind, contact.text)
    # Each column is read on its own, because a sidebar can come between two pages of the main one.
    for column in (resume.sections, resume.sidebar):
        at, before = 0, ""
        for section in column:
            at = locate("heading", section.title, at, before)
            before = _plain(section.title)
            for entry in section.entries:
                at = locate("entry", entry.title, at, before)
                before = _plain(entry.title)
                for kind, value in (("organisation", entry.org), ("location", entry.location), ("date", entry.date)):
                    locate(kind, value, at, before)

    if odd := sorted({c for c in pdf_text if c == "\ufffd" or unicodedata.category(c) == "Co"
                      or "\ufb00" <= c <= "\ufb06"}):
        codes = ", ".join(f"U+{ord(c):04X}" for c in odd[:5])
        findings.append(Finding(f"The PDF's text has characters that programs cannot read ({codes}). "
                                "They often come from icon fonts or ligatures."))
    if skipped:
        findings.append(Finding("Some text is in a script this check cannot read back from a PDF, "
                                "so it was not checked.", problem=False))
    if resume.sidebar:
        findings.append(Finding("Some resume scanners mix up two columns. One column is safer for online "
                                "applications.", problem=False))
    return findings


# --- What the resume says ---


def _check_content(resume: Resume) -> list[Finding]:
    findings = []
    sections = [*resume.sections, *resume.sidebar]
    if not resume.name:
        findings.append(Finding("There is no name."))
    if not any(c.kind in ("email", "phone") for c in resume.contacts):
        findings.append(Finding("There is no email or phone number."))
    if not sections:
        findings.append(Finding("There are no sections. Start one with a '## Heading'."))

    for contact in resume.contacts:
        if _SAMPLE.search(contact.url):
            findings.append(Finding(f"The {contact.kind} '{contact.text}' is still an example address."))
    for where, html in _texts(resume, sections):
        for match in dict.fromkeys(_PLACEHOLDER.findall(_plain(html))):
            findings.append(Finding(f"There is still a '{match}' in {where}."))

    for section in sections:
        findings += _check_section(section)
    return findings


def _texts(resume: Resume, sections: list[Section]):
    yield "the introduction", resume.intro
    for section in sections:
        title = _plain(section.title)
        yield f"'{title}'", section.body
        for entry in section.entries:
            yield f"'{_plain(entry.title)}'", " ".join((entry.title, entry.org, entry.location, entry.date, entry.body))


def _check_section(section: Section) -> list[Finding]:
    title = _plain(section.title)
    if not section.body and not section.entries:
        return [Finding(f"The section '{title}' is empty.")]
    findings = []
    dated = [e for e in section.entries if e.date]
    for entry in section.entries:
        name = _plain(entry.title)
        years = [int(y) for y in re.findall(r"\b(?:19|20)\d\d\b", _plain(entry.date))]
        if years and years[0] > years[-1]:
            findings.append(Finding(f"The dates of '{name}' run backwards: {_plain(entry.date)}."))
        if dated and not entry.date:
            findings.append(Finding(f"'{name}' has no date, unlike other entries in '{title}'.", problem=False))
    styles = _date_styles(dated)
    if len(styles) > 1:
        examples = " and ".join(f"'{example}'" for example in list(styles.values())[:2])
        findings.append(Finding(f"Dates in '{title}' are written in different ways, such as {examples}.", problem=False))
    for html in (section.body, *(e.body for e in section.entries)):
        for bullet in re.findall(r"<li>(.*?)(?=<li>|</li>|<ul|<ol)", html, re.S):
            words = _plain(bullet).split()
            if len(words) > LONG_BULLET:
                findings.append(Finding(f"A bullet in '{title}' has {len(words)} words: "
                                        f"'{' '.join(words[:6])} …'. Shorter ones are easier to scan.", problem=False))
    return findings


def _date_styles(entries: list[Entry]) -> dict[str, str]:
    """Return an example of each way that dates are written."""
    styles: dict[str, str] = {}
    for entry in entries:
        for match in _DATE.finditer(_plain(entry.date)):
            word = (match["word"] or "").lower()
            if match["iso"]:
                style = "iso"
            elif match["number"]:
                style = "number"
            elif word == "may":  # both the short and the full name
                continue
            elif word in _MONTHS:
                style = "full month"
            elif word in _SHORT_MONTHS:
                style = "short month"
            else:
                style = "year"
            styles.setdefault(style, match[0] if style != "year" else match[0].split()[-1])
    return styles
