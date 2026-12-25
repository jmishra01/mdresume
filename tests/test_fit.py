import pytest
from pypdf import PdfReader

from mdresume import cli, fit, pdf
from mdresume.parser import parse
from mdresume.render import render

needs_browser = pytest.mark.skipif(not pdf.find_browser(), reason="no Chromium-based browser")


@pytest.mark.parametrize("first_fit", range(fit.LAST_STEP + 2))
def test_uses_the_least_tightening_that_fits(tmp_path, monkeypatch, first_fit):
    prints = []

    def fake_write(html, target):
        prints.append(html)
        target.write_text(html)
        return 1 if int(html) >= first_fit else 2

    monkeypatch.setattr(fit, "write_pdf", fake_write)
    target = tmp_path / "out.pdf"
    pages, step, fewest = fit.write_fitted_pdf(str, target, 1)
    if first_fit > fit.LAST_STEP:
        assert (pages, step, fewest) == (2, 0, 2)
    else:
        assert (pages, step) == (1, first_fit)
    assert target.read_text() == str(step)
    assert len(prints) == len(set(prints)) <= 6


def test_local_css_comes_after_the_fitting_rules():
    page = render(parse("# J"), local_css="/* LOCAL */", fit_css=fit.fit_css(fit.LAST_STEP))
    assert page.index("8.5pt") < page.index("LOCAL")
    assert fit.fit_css(0) == ""
    assert "font-size" not in fit.fit_css(1)


@pytest.mark.parametrize("args", [["--fit", "1", "-f", "html"], ["--fit", "1", "--max-pages", "1"], ["--fit", "0"]])
def test_bad_options(args):
    with pytest.raises(SystemExit):
        cli.main(args)


def resume(tmp_path, jobs, css=""):
    text = "".join(f"### Role {n} | Firm | {2000 + n}\n\n- Did useful work\n- And more\n\n" for n in range(jobs))
    (tmp_path / "resume.md").write_text("# Jane\n\n## Work\n\n" + text)
    (tmp_path / "resume.css").write_text(css)
    return str(tmp_path / "resume.md")


def text_sizes(path):
    sizes = set()

    def visit(text, cm, tm, font, size):
        if "useful" in text:
            sizes.add(round(size * abs(tm[3] * cm[3]), 1))

    for page in PdfReader(path).pages:
        page.extract_text(visitor_text=visit)
    return sizes


@needs_browser
def test_fits_a_slightly_long_resume(tmp_path, capsys):
    source = resume(tmp_path, 12)  # the middle of the range that needs fitting and can fit
    assert cli.main([source, "-f", "pdf"]) == 0
    assert "(2 pages)" in capsys.readouterr().out
    assert cli.main([source, "-f", "pdf", "--fit", "1"]) == 0
    captured = capsys.readouterr()
    assert "(1 page, fitted with tighter spacing" in captured.out and not captured.err
    pages = PdfReader(tmp_path / "resume.pdf").pages
    assert len(pages) == 1 and "Role 11" in pages[0].extract_text()


@needs_browser
def test_keeps_the_normal_size_when_it_cannot_fit(tmp_path, capsys):
    assert cli.main([resume(tmp_path, 40), "-f", "pdf", "--fit", "1"]) == 0
    captured = capsys.readouterr()
    assert "fitted" not in captured.out and "does not fit 1 page." in captured.err
    assert text_sizes(tmp_path / "resume.pdf") == {10.0}


@needs_browser
@pytest.mark.parametrize("css, size", [
    ("", 8.5),
    (":root { --font-size: 12pt; }", 8.5),
    (":root { --font-size: 8pt; }", 8.0),
    ("body { font-size: 11pt; }", 11.0),
])
def test_smallest_text(tmp_path, css, size):
    source = resume(tmp_path, 1, css)
    html = render(parse(open(source).read()), local_css=css, fit_css=fit.fit_css(fit.LAST_STEP))
    pdf.write_pdf(html, tmp_path / "out.pdf")
    assert text_sizes(tmp_path / "out.pdf") == {size}
