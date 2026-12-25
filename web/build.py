"""Build the web app into a folder that GitHub Pages can serve.

    python web/build.py [folder]     (default: _site)
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WEB = Path(__file__).resolve().parent
PACKAGE = WEB.parent / "src" / "mdresume"
# Pyodide supplies the other dependencies. These two are pure Python, so they are bundled.
BUNDLED = ["markdown-it-py==4.0.0", "mdurl==0.1.2"]
STATIC = ["index.html", "style.css", "app.js", "worker.js"]


def main() -> None:
    site = Path(sys.argv[1] if len(sys.argv) > 1 else "_site").resolve()
    site.mkdir(parents=True, exist_ok=True)
    for name in STATIC:
        shutil.copy(WEB / name, site / name)
    shutil.copy(PACKAGE / "templates" / "pages.js", site / "pages.js")
    for name in ("resume.md", "resume.css"):
        shutil.copy(PACKAGE / "sample" / name, site / f"sample-{name}")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["uv", "pip", "install", "--quiet", "--no-deps", "--python", sys.executable,
                        "--target", tmp, *BUNDLED], check=True)
        shutil.rmtree(Path(tmp, "bin"), ignore_errors=True)
        shutil.copytree(PACKAGE, Path(tmp, "mdresume"), ignore=shutil.ignore_patterns("__pycache__"))
        shutil.make_archive(str(site / "python"), "zip", tmp)
    print(f"Built {site}")


if __name__ == "__main__":
    main()
