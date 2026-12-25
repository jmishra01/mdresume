"""Build tailored versions of a resume from `{for: name}` tags."""

from __future__ import annotations

import re

from . import ResumeError

_TAG = re.compile(r"\s*\{for:([^{}]*)\}\s*\Z", re.I)
_CONTAINERS = ("bullet_list", "ordered_list", "list_item", "blockquote")


def slug(value: str) -> str:
    return re.sub(r"[\W_]+", "-", value.lower()).strip("-") or "untitled"


def version_details(meta: dict) -> dict[str, dict]:
    """Return the `versions` listed at the top of the file, by slug."""
    versions = meta.get("versions") or {}
    if not isinstance(versions, dict) or not all(isinstance(v, dict) or v == "" for v in versions.values()):
        raise ResumeError("'versions' must list names, each with its own details, for example 'backend:' "
                          "and below it an indented 'title: Backend Engineer'.")
    return {slug(name): {str(k).lower(): v for k, v in (details or {}).items()}
            for name, details in versions.items()}


def select(tokens: list, md, env: dict, listed: dict, version: str | None) -> tuple[list, list[str]]:
    """Remove the tags and, when `version` is given, everything tagged only for others.

    Returns the remaining tokens and the names of all versions."""
    tags = _take_tags(tokens, md, env)
    used = {name for names in tags.values() for name in names}
    if listed and (unknown := used - listed.keys()):
        raise ResumeError(f"'{{for: {min(unknown)}}}' is not one of the names under 'versions': "
                          f"{', '.join(listed)}.")
    known = sorted(used | listed.keys())
    if version is None:
        return tokens, known
    if version not in known:
        raise ResumeError(f"There is no version '{version}'. " + (
            f"Versions: {', '.join(known)}." if known
            else f"Mark content with '{{for: {version}}}' to create it."))

    kept: list = []
    i = 0
    while i < len(tokens):
        if i in tags and version not in tags[i]:
            i = _end(tokens, i)
            continue
        token = tokens[i]
        i += 1
        # Drop a list or quote that has nothing left in it.
        if (token.nesting == -1 and kept and kept[-1].nesting == 1
                and token.type.removesuffix("_close") in _CONTAINERS):
            kept.pop()
            continue
        kept.append(token)
    return kept, known


def _take_tags(tokens: list, md, env: dict) -> dict[int, set[str]]:
    """Strip each tag from the text and return its names by the index of the block it marks."""
    tags = {}
    for i, token in enumerate(tokens):
        if token.type != "inline":
            continue
        match = _TAG.search(token.content)
        if match and tokens[i - 1].type in ("heading_open", "paragraph_open"):
            names = {slug(name) for name in match.group(1).split(",") if name.strip()}
            if not names:
                raise ResumeError("'{for: }' needs a version name, for example '{for: backend}'.")
            token.content = token.content[:match.start()]
            token.children = md.parseInline(token.content, env)[0].children
            start = i - 1
            # A tag on a bullet's own text covers the bullet and anything nested in it.
            if start and tokens[start - 1].type == "list_item_open":
                start -= 1
            tags[start] = names
        if any(c.type == "text" and "{for:" in c.content.lower() for c in token.children or []):
            raise ResumeError(f"'{{for: ...}}' only works once, at the end of a heading, paragraph or bullet: "
                              f"{token.content}")
    return tags


def _end(tokens: list, start: int) -> int:
    """Return the index after the block that begins at `start`."""
    first = tokens[start]
    end = start + 1
    while tokens[end].nesting != -1 or tokens[end].level != first.level:
        end += 1
    end += 1
    # A section or entry heading also covers what follows, up to the next heading of its rank.
    if first.type == "heading_open" and first.level == 0 and first.tag != "h1":
        while end < len(tokens) and not (
            tokens[end].type == "heading_open" and tokens[end].level == 0 and tokens[end].tag <= first.tag
        ):
            end += 1
    return end
