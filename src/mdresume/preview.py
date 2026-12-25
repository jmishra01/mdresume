"""Serve the resume on this computer and reload the page after each build."""

from __future__ import annotations

import json
import os
import threading
from html import escape
from http.server import BaseHTTPRequestHandler
from importlib.resources import files
from pathlib import Path
from socketserver import ThreadingTCPServer
from urllib.parse import unquote, urlsplit

HOST = "127.0.0.1"
PORT = 8765
_EVENTS = "/.mdresume/events"
# Only files a resume page can use are served, not everything in the folder.
_ASSETS = {
    ".avif": "image/avif", ".gif": "image/gif", ".ico": "image/x-icon", ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg", ".png": "image/png", ".svg": "image/svg+xml", ".webp": "image/webp",
    ".otf": "font/otf", ".ttf": "font/ttf", ".woff": "font/woff", ".woff2": "font/woff2",
    ".css": "text/css; charset=utf-8",
}
_SCRIPT = (files("mdresume") / "templates" / "preview.js").read_text(encoding="utf-8")
_ERROR = """
<pre style="position: fixed; inset: auto 0 0; margin: 0; padding: 12px 16px; background: #8a1c1c;
color: #fff; font: 14px/1.4 monospace; white-space: pre-wrap">%s</pre>
"""


class Preview(ThreadingTCPServer):
    daemon_threads = True
    block_on_close = False
    # On Windows this option would let two servers share one port.
    allow_reuse_address = os.name != "nt"

    def __init__(self, root: Path, port: int = PORT):
        self.root = root.resolve()
        self._html = "<!DOCTYPE html><title>Resume</title><p>Building…</p>"
        self._error = ""
        self._pages: list[str] | None = None
        self._changed = threading.Condition()
        self._set_version()
        try:
            super().__init__((HOST, port), _Handler)
        except OSError:  # port in use: take any free one
            super().__init__((HOST, 0), _Handler)
        self.port = self.server_address[1]
        self.url = f"http://{HOST}:{self.port}/"

    def start(self) -> None:
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def stop(self) -> None:
        self.shutdown()
        self.server_close()

    def show(self, html: str) -> None:
        self._update(html, "", None)

    def fail(self, message: str) -> None:
        """Show an error over the last good page."""
        self._update(self._html, message, self._pages)

    def show_pages(self, texts: list[str]) -> None:
        """Mark where the PDF's pages begin, given the text of each. Open tabs do not reload."""
        with self._changed:
            self._pages = texts
            self._changed.notify_all()

    def _update(self, html: str, error: str, pages: list[str] | None) -> None:
        with self._changed:
            self._html, self._error, self._pages = html, error, pages
            self._set_version()
            self._changed.notify_all()

    def _set_version(self) -> None:
        # Random, so a tab left open from an earlier run also reloads.
        self._version = os.urandom(8).hex()

    def page(self) -> str:
        with self._changed:
            error = _ERROR % escape(self._error) if self._error else ""
            script = _SCRIPT.replace("{{version}}", self._version).replace("{{events}}", _EVENTS)
            return f"{self._html}{error}\n<script>\n{script}</script>\n"

    def wait(self, seen: tuple, timeout: float) -> tuple[str, list[str] | None]:
        """Return the current version and its PDF pages, waiting for a change from `seen`."""
        with self._changed:
            self._changed.wait_for(lambda: (self._version, self._pages) != seen, timeout)
            return self._version, self._pages

    def handle_error(self, request, client_address) -> None:
        pass  # usually a closed tab; a traceback would only hide the build output


class _Handler(BaseHTTPRequestHandler):
    server: Preview

    def do_GET(self) -> None:
        # Refuse other host names, so a website cannot read the resume by
        # pointing its own domain at this computer.
        if self.headers.get("Host") not in (f"{HOST}:{self.server.port}", f"localhost:{self.server.port}"):
            self.send_error(403)
            return
        path = unquote(urlsplit(self.path).path)
        if path == "/":
            self._send(self.server.page().encode("utf-8"), "text/html; charset=utf-8")
        elif path == _EVENTS:
            self._events()
        else:
            self._asset(path)

    def _send(self, body: bytes, kind: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _asset(self, path: str) -> None:
        kind = _ASSETS.get(Path(path).suffix.lower())
        try:
            target = (self.server.root / path.lstrip("/")).resolve()
            if not kind or not target.is_relative_to(self.server.root):
                raise FileNotFoundError
            body = target.read_bytes()
        except (OSError, ValueError):
            self.send_error(404)
            return
        self._send(body, kind)

    def _events(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        seen: tuple = ("", None)
        while True:
            version, pages = current = self.server.wait(seen, timeout=15)
            message = ""
            if version != seen[0]:
                message += f"data: {version}\n\n"
            if pages is not None and current != seen:
                message += f"event: pages\ndata: {json.dumps({'version': version, 'pages': pages})}\n\n"
            # The comment line finds out whether the tab is still open.
            self.wfile.write((message or ": ping\n\n").encode())
            seen = current

    def log_message(self, *args) -> None:
        pass
