from mdresume.parser import parse
from mdresume.render import render
from mdresume.web import build

TEXT = """---
name: Jane
theme: modern
versions:
  backend:
  data:
    theme: swiss
---

## Work

- Shared
- Latency {for: backend}
"""


def test_matches_the_command_line_output():
    result = build(TEXT, ".x { color: red }")
    assert result["html"] == render(parse(TEXT), "modern", ".x { color: red }")
    assert result["name"] == "Jane"
    assert result["versions"] == ["backend", "data"]
    assert "swiss" in result["themes"]


def test_theme_and_version():
    data = build(TEXT, version="data")
    assert "Latency" not in data["html"]
    assert 'class="theme-swiss"' in data["html"]
    assert 'class="theme-compact"' in build(TEXT, theme="compact", version="data")["html"]


def test_a_version_that_is_gone_falls_back_to_the_full_resume():
    result = build(TEXT, version="old")
    assert result["version"] == ""
    assert "Latency" in result["html"]


def test_errors_are_returned():
    assert "sidebar" in build("---\nsidebar: [Nope]\n---\n")["error"]
    assert "Unknown theme" in build("---\ntheme: nope\n---\n")["error"]
