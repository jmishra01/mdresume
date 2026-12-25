import http.client
import threading
import time

import pytest

from mdresume import cli
from mdresume.preview import Preview


@pytest.fixture
def preview(tmp_path):
    root = tmp_path / "cv"
    root.mkdir()
    server = Preview(root, port=0)
    server.start()
    yield server
    server.stop()


def get(server, path="/", host=None):
    connection = http.client.HTTPConnection("127.0.0.1", server.port, timeout=5)
    connection.request("GET", path, headers={"Host": host} if host else {})
    response = connection.getresponse()
    return response.status, response.read().decode("utf-8", "replace")


def test_error_is_shown_over_the_last_good_page(preview):
    preview.show("<p>Jane</p>")
    preview.fail("bad <date>")
    page = get(preview)[1]
    assert "<p>Jane</p>" in page and "bad &lt;date&gt;" in page
    preview.show("<p>Janet</p>")
    page = get(preview)[1]
    assert "Janet" in page and "bad" not in page


def test_open_tab_is_told_about_a_change(preview):
    connection = http.client.HTTPConnection("127.0.0.1", preview.port, timeout=5)
    connection.request("GET", "/.mdresume/events")
    stream = connection.getresponse()
    first = stream.readline()
    stream.readline()
    assert first.decode().split()[1] in get(preview)[1]
    preview.show("<p>new</p>")
    second = stream.readline()
    assert second != first
    assert second.decode().split()[1] in get(preview)[1]
    connection.close()


def test_page_loads_the_script_that_shows_sheets(preview):
    path = "/.mdresume/pages.js"
    assert f'import {{ showPages }} from "{path}"' in get(preview)[1]
    status, script = get(preview, path)
    assert status == 200 and "export function showPages" in script


def test_preview_is_tightened_like_the_pdf(preview, monkeypatch):
    source = preview.root / "resume.md"
    source.write_text("# Jane\n")
    steps = iter([6, 6, 0])
    monkeypatch.setattr(cli, "write_fitted_pdf", lambda *args: (1, next(steps), 1))
    shown = []
    monkeypatch.setattr(preview, "show", shown.append)
    args = cli.argparse.Namespace(
        file=source, css=None, version=None, theme=None, public=False, output_dir=None,
        format="pdf", fit=1, max_pages=None,
    )
    for _ in range(3):
        cli.build(args, preview)
    # Later builds start from the last step, so the preview changes only when the step does.
    assert ["8.5pt" in html for html in shown] == [False, True, True, True, False]


def test_serves_only_page_assets_inside_the_folder(preview):
    (preview.root / "my photo.png").write_text("photo")
    (preview.root / "notes.txt").write_text("private")
    (preview.root.parent / "outside.png").write_text("private")
    assert get(preview, "/my%20photo.png") == (200, "photo")
    for path in ("/notes.txt", "/../outside.png", "/%2e%2e/outside.png", "/gone.png", "/%00.png"):
        assert get(preview, path)[0] == 404, path


def test_refuses_other_host_names(preview):
    assert get(preview, host="evil.example")[0] == 403
    assert get(preview, host=f"localhost:{preview.port}")[0] == 200


def test_uses_another_port_when_taken(preview, tmp_path):
    second = Preview(tmp_path, port=preview.port)
    assert second.port != preview.port
    second.server_close()


def test_watch_opens_browser_and_follows_edits(tmp_path, monkeypatch):
    source = tmp_path / "resume.md"
    source.write_text("# Jane\n")
    servers, opened, stop = [], [], threading.Event()

    class Recorded(Preview):
        def __init__(self, root):
            super().__init__(root, port=0)
            servers.append(self)

    def sleep(_):
        if stop.wait(0.01):
            raise KeyboardInterrupt

    def wait_for(text):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if servers and opened and text in get(servers[0])[1]:
                return True
            stop.wait(0.02)
        return False

    monkeypatch.setattr(cli, "Preview", Recorded)
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    monkeypatch.setattr(cli, "time", type("Clock", (), {"sleep": staticmethod(sleep)}))
    watcher = threading.Thread(target=cli.main, args=([str(source), "-f", "html", "--watch"],), daemon=True)
    watcher.start()
    try:
        assert wait_for("Jane")
        assert opened == [servers[0].url]
        source.write_text("# Someone Else\n")
        assert wait_for("Someone Else")
        source.unlink()
        assert wait_for("was not found")
        assert "EventSource" not in (tmp_path / "resume.html").read_text("utf-8")
    finally:
        stop.set()
        watcher.join(5)
    assert not watcher.is_alive()
