import pytest
import yaml
from importlib.resources import files
from pypdf import PdfReader

from mdresume import ResumeError, cli, pdf
from mdresume.parser import parse
from mdresume.public import check_hidden, hide_private
from mdresume.render import render

DETAILS = """name: Jane
email: jane@example.com
phone: +49 (170) 123-4567
location: Berlin
website: https://jane.example
links:
  - GitHub: https://github.com/j
  - Mail me: mailto:other@example.com
  - Call: tel:+15550100
"""


def public(extra="", body=""):
    resume = parse(f"---\n{DETAILS}{extra}\n---\n{body}")
    hidden = hide_private(resume)
    check_hidden(render(resume), hidden)
    return [c.text for c in resume.contacts]


@pytest.mark.parametrize("extra, kept", [
    ("", ["Berlin", "jane.example", "GitHub"]),
    ("private: [Phone, location]", ["jane@example.com", "jane.example", "GitHub", "Mail me"]),
    ("private: website", ["jane@example.com", "+49 (170) 123-4567", "Berlin", "GitHub", "Mail me", "Call"]),
])
def test_leaves_out_private_details(extra, kept):
    assert public(extra) == kept


def test_nothing_is_left_out_when_the_list_is_empty():
    assert len(public("private: []")) == len(public("private:")) == 7


@pytest.mark.parametrize("value", ["[address]", "{a: b}", "[[email]]"])
def test_bad_list_is_reported(value):
    with pytest.raises(ResumeError, match="'private'"):
        public(f"private: {value}")


@pytest.mark.parametrize("body, kind", [
    ("Write to JANE@example.com", "email"),
    ("[Mail](mailto:jane%40example.com)", "email"),
    ("<!-- jane@example.com -->", "email"),
    ("Call 0170 1234567", "phone"),
    ("Call 0170/123 45 67", "phone"),
])
def test_stops_when_a_hidden_detail_is_in_the_text(body, kind):
    with pytest.raises(ResumeError, match=f"Your {kind} is still"):
        public(body=body)


def test_other_numbers_and_addresses_are_fine():
    public(body="Handled 1234567 events, 2014 – 2018, for team@example.com")


def test_public_files_have_their_own_name(tmp_path, capsys):
    source = tmp_path / "cv.md"
    source.write_text(f"---\n{DETAILS}---\n\nHi {{for: ops}}\n")
    assert cli.main([str(source), "-f", "html", "--public", "--for", "ops"]) == 0
    assert "jane@" not in (tmp_path / "cv-ops-public.html").read_text("utf-8")

    source.write_text(f"---\n{DETAILS}---\n\njane@example.com\n")
    assert cli.main([str(source), "-f", "html", "--public"]) == 1
    assert "no public version was created" in capsys.readouterr().err
    assert not (tmp_path / "cv-public.html").exists()


@pytest.mark.skipif(not pdf.find_browser(), reason="no Chromium-based browser")
def test_public_pdf(tmp_path):
    (tmp_path / "cv.md").write_text(f"---\n{DETAILS}---\n")
    assert cli.main([str(tmp_path / "cv.md"), "-f", "pdf", "--public"]) == 0
    reader = PdfReader(tmp_path / "cv-public.pdf")
    links = [a.get_object()["/A"]["/URI"] for a in reader.pages[0]["/Annots"]]
    text = reader.pages[0].extract_text()
    assert "Berlin" in text and "jane@" not in text and "4567" not in text
    assert links and not any(link.startswith(("mailto:", "tel:")) for link in links)


def test_the_website_uses_the_public_version():
    workflow = yaml.safe_load((files("mdresume") / "sample" / "workflow.yml").read_text("utf-8"))
    builds = [s["run"] for s in workflow["jobs"]["build"]["steps"] if "_site" in s.get("run", "")]
    assert len(builds) == 1 and "mdresume resume.md --public --output-dir _site" in builds[0]
