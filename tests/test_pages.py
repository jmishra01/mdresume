"""The sheets in the preview must hold the same content as the pages of the PDF."""

import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from importlib.resources import files

import pytest
from pypdf import PdfReader

from mdresume import pdf
from mdresume.parser import parse
from mdresume.render import render, themes

pytestmark = pytest.mark.skipif(not pdf.find_browser(), reason="no Chromium-based browser")
SCRIPT = (files("mdresume") / "templates" / "pages.js").read_text("utf-8").replace("export function", "function")
# Report the numbered items that can be seen on each sheet, and its size.
REPORT = """
showPages(document);
const root = document.querySelector("[data-pages]")?.shadowRoot;
const sheets = [...(root?.querySelectorAll("[data-sheet]") ?? [])].map((sheet) => ({
  size: [sheet.offsetWidth, sheet.offsetHeight],
  items: [...sheet.querySelectorAll("h3, li, p")].filter((e) => getComputedStyle(e).visibility === "visible")
    .flatMap((e) => e.textContent.match(/N\\d+N/g) ?? []),
}));
document.body.replaceChildren(Object.assign(document.createElement("pre"), { id: "report", textContent: JSON.stringify(sheets) }));
"""


def sheets(html, folder):
    page = folder / "page.html"
    page.write_text(f'{html}<script type="module">{SCRIPT}{REPORT}</script>', encoding="utf-8")
    result = subprocess.run(
        [pdf.find_browser(), "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={folder / 'profile'}",
         "--window-size=1000,800", "--virtual-time-budget=3000", "--dump-dom", page.as_uri()],
        capture_output=True, timeout=60,
    )
    found = re.search(r'<pre id="report">(.*?)</pre>', result.stdout.decode("utf-8"), re.S)
    assert found, result.stderr.decode(errors="replace")[-500:]
    return json.loads(unescape(found[1]))


def printed(html, folder):
    pdf.write_pdf(html, folder / "out.pdf")
    pages = PdfReader(folder / "out.pdf").pages
    return [{"size": [float(p.mediabox.width) * 96 / 72, float(p.mediabox.height) * 96 / 72],
             "items": re.findall(r"N\d+N", p.extract_text())} for p in pages]


def resume(details="", count=26):
    numbers = iter(range(10000))
    n = lambda: f"N{next(numbers)}N"  # noqa: E731
    jobs = "".join(
        f"### {n()} Role | Firm | Berlin | {2000 + i}\n\n" + (f"{n()} A short text about the job.\n\n" if i % 3 == 0 else "")
        + "".join(f"- {n()} " + "did some useful work " * (1 + (i * k) % 7) + "\n" for k in range(1, 5)) + "\n"
        for i in range(count)
    )
    skills = "".join(f"- {n()} Skill\n" for _ in range(60))
    return f"---\nname: Jane\n{details}\n---\n\nHello.\n\n## Work\n\n{jobs}\n## Skills\n\n{skills}"


LETTER = "@page { size: letter; margin: 0.5in 20mm 1in } @media screen { li { display: none } } @media print { li { color: red } }"
CASES = [
    *((theme, "", "") for theme in themes()),
    *((theme, "sidebar: [Skills]", "") for theme in themes()),
    ("classic", "sidebar: [Skills]\nsidebar-position: left", LETTER),
    ("modern", "", LETTER),
]


def test_sheets_match_the_pdf(tmp_path):
    def compare(case):
        number, (theme, details, css) = case
        folder = tmp_path / str(number)
        folder.mkdir()
        html = render(parse(resume(details)), theme, css)
        shown, expected = sheets(html, folder), printed(html, folder)
        assert len(expected) > 2
        assert [s["items"] for s in shown] == [p["items"] for p in expected], (theme, details, css)
        assert [s["size"] for s in shown] == [pytest.approx(p["size"], abs=2) for p in expected]

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(compare, enumerate(CASES)))


def test_printing_the_preview_gives_the_usual_pdf(tmp_path):
    html = render(parse(resume()))
    usual = printed(html, tmp_path)
    assert printed(f'{html}<script type="module">{SCRIPT} showPages(document);</script>', tmp_path) == usual


def test_one_page(tmp_path):
    html = render(parse("---\nname: Jane\n---\n\n## A\n\n- N1N\n"))
    assert [s["items"] for s in sheets(html, tmp_path)] == [["N1N"]]
