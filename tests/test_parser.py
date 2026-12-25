import pytest

from mdresume import ResumeError
from mdresume.parser import parse


def entry(heading):
    return parse(f"## S\n\n### {heading}\n").sections[0].entries[0]


def test_header_and_contacts_keep_values_as_written():
    r = parse(
        "---\nName: Jane\nphone: +15550100\nemail: j@x.com\nwebsite: www.x.com\n"
        "links:\n  - GitHub: https://github.com/j\n  - x.com/j\n---\n"
    )
    assert r.name == "Jane"
    assert [(c.text, c.url) for c in r.contacts] == [
        ("j@x.com", "mailto:j@x.com"),
        ("+15550100", "tel:+15550100"),
        ("www.x.com", "https://www.x.com"),
        ("GitHub", "https://github.com/j"),
        ("x.com/j", "https://x.com/j"),
    ]


@pytest.mark.parametrize(
    "heading, expected",
    [
        ("Dev | Acme | Berlin | 2020 – Present", ("Dev", "Acme", "Berlin", "2020 – Present")),
        ("Dev | Acme | 2020", ("Dev", "Acme", "", "2020")),
        ("Tool | 2023", ("Tool", "", "", "2023")),
        ("Dev | Acme", ("Dev", "Acme", "", "")),
        ("Dev", ("Dev", "", "", "")),
        (r"A \| B | Acme", ("A | B", "Acme", "", "")),
    ],
)
def test_entry_heading(heading, expected):
    e = entry(heading)
    assert (e.title, e.org, e.location, e.date) == expected


def test_structure():
    r = parse("# Jane\n\nHello\n\n## Work & Life\n\nText\n\n### A\n\n- one\n\n### B\n\n## Next\n\nEnd")
    assert r.name == "Jane"
    assert r.intro == "<p>Hello</p>"
    assert [s.slug for s in r.sections] == ["work-life", "next"]
    assert r.sections[0].body == "<p>Text</p>"
    assert "<li>one</li>" in r.sections[0].entries[0].body
    assert r.sections[0].entries[1].body == ""
    assert r.sections[1].body == "<p>End</p>"


def test_windows_line_endings():
    assert parse("\ufeff---\r\nname: Jane\r\n---\r\n\r\n## A\r\n").name == "Jane"


def test_reference_link_in_heading():
    r = parse("## S\n\n### [Tool][t] | 2020\n\n[t]: https://x.com\n")
    assert 'href="https://x.com"' in r.sections[0].entries[0].title


@pytest.mark.parametrize("meta", ["name: a: b", "- x", "name: [a]", "links: x", "links:\n  - [a]"])
def test_bad_details_give_a_clear_error(meta):
    with pytest.raises(ResumeError):
        parse(f"---\n{meta}\n---\n")


SIDEBAR = "---\nsidebar: {}\n---\n\n## Work\n\n## Skills & Tools\n\n## Education\n"


def test_sidebar_moves_sections_in_the_order_given():
    resume = parse(SIDEBAR.format("[education, SKILLS & Tools, Education]"))
    assert [s.slug for s in resume.sections] == ["work"]
    assert [s.slug for s in resume.sidebar] == ["education", "skills-tools"]
    assert [s.slug for s in parse(SIDEBAR.format("Education")).sidebar] == ["education"]
    assert parse(SIDEBAR.format("")).sidebar == []


@pytest.mark.parametrize("value, message", [("[Hobbies]", "'Hobbies'.*work"), ("{a: b}", "must be a list")])
def test_bad_sidebar_is_reported(value, message):
    with pytest.raises(ResumeError, match=message):
        parse(SIDEBAR.format(value))


def test_sidebar_position():
    assert parse(SIDEBAR.format("[Education]")).sidebar_position == "right"
    assert parse(SIDEBAR.format("[Education]\nsidebar-position: Left")).sidebar_position == "left"
    with pytest.raises(ResumeError, match="'left' or 'right'"):
        parse(SIDEBAR.format("[Education]\nsidebar-position: top"))
