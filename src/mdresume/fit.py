"""Tighten a resume until its PDF fits a number of pages."""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from .pdf import write_pdf

SMALLEST_TEXT = "8.5pt"
_SPACING_STEPS = 4
_TEXT_STEPS = 8
LAST_STEP = _SPACING_STEPS + _TEXT_STEPS


def fit_css(step: int) -> str:
    """Return the CSS for a step: spacing shrinks first, then text, down to SMALLEST_TEXT.

    It belongs between the theme and the local CSS. The selectors match those in base.css,
    so rules in the local CSS still win.
    """
    if not step:
        return ""
    spacing = min(step / _SPACING_STEPS, 1)
    text = max(step - _SPACING_STEPS, 0) / _TEXT_STEPS
    gap, line = 1 - 0.5 * spacing, 1 - 0.08 * spacing
    css = f"""
body {{ line-height: calc(var(--line-height) * {line:.3f}); }}
.section {{ margin-top: calc(var(--section-gap) * {gap:.3f}); }}
.entry + .entry, .section-body + .entry {{ margin-top: calc(var(--entry-gap) * {gap:.3f}); }}
.letter-body > * + * {{ margin-top: calc(var(--letter-gap) * {gap:.3f}); }}
:is(.intro, .section-body, .entry-body) li + li {{ margin-top: calc(var(--item-gap) * {gap:.3f}); }}
"""
    if text:
        # Text that is already smaller than the limit keeps its size.
        css += (f"body {{ font-size: calc(var(--font-size) * {1 - text:.3f} + "
                f"min(var(--font-size), {SMALLEST_TEXT}) * {text:.3f}); }}\n")
    return css


def describe(step: int) -> str:
    if not step:
        return ""
    return "tighter spacing" + (" and smaller text" if step > _SPACING_STEPS else "")


def write_fitted_pdf(render_step: Callable[[int], str], target: Path, limit: int) -> tuple[int, int, int]:
    """Write the PDF with the least tightening that fits in `limit` pages.

    Returns its page count, the step used, and the fewest pages reached. When nothing
    fits, the PDF keeps its normal look.
    """
    with tempfile.TemporaryDirectory(prefix="mdresume-fit-", ignore_cleanup_errors=True) as tmp:
        def pages_at(step: int) -> int:
            return write_pdf(render_step(step), Path(tmp, f"{step}.pdf"))

        best, pages = 0, pages_at(0)
        fewest = pages
        if pages > limit:
            fewest = pages_at(LAST_STEP)
            if fewest <= limit:
                best, pages = LAST_STEP, fewest
                low = 1  # every step below `low` is known to be too long
                while low < best:
                    middle = (low + best) // 2
                    count = pages_at(middle)
                    if count <= limit:
                        best, pages = middle, count
                    else:
                        low = middle + 1
        shutil.copyfile(Path(tmp, f"{best}.pdf"), target)
    return pages, best, fewest
