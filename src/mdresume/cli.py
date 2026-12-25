"""The `mdresume` command."""

from __future__ import annotations

import argparse
import sys
import time
import webbrowser
from importlib.resources import files
from pathlib import Path

from . import ResumeError, __version__
from .fit import SMALLEST_TEXT, describe, fit_css, write_fitted_pdf
from .history import add_workflow, start_history
from .parser import parse
from .pdf import write_pdf
from .preview import Preview
from .public import check_hidden, hide_private
from .render import DEFAULT_THEME, render, themes
from .versions import slug

DEFAULT_INPUT = "resume.md"
LOCAL_CSS = "resume.css"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        if argv[:1] == ["init"]:
            return _init(argv[1:])
        return _build_command(argv)
    except ResumeError as exc:
        _warn(f"Error: {exc}")
    except OSError as exc:
        _warn(f"Error: {exc.strerror or exc}: {exc.filename}" if exc.filename else f"Error: {exc}")
    except KeyboardInterrupt:
        return 130
    return 1


def _warn(message: str) -> None:
    print(message, file=sys.stderr)


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def _init(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="mdresume init", description="Create a sample resume.md and resume.css, with a git history."
    )
    parser.add_argument("directory", nargs="?", type=Path, default=Path("."))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--no-git", action="store_true", help="do not create a git project")
    group.add_argument("--publish", action="store_true",
                       help="only add the GitHub workflow that rebuilds resume.md on every push, to an existing git project")
    args = parser.parse_args(argv)
    if args.publish:
        if not (args.directory / DEFAULT_INPUT).is_file():
            raise ResumeError(f"{args.directory / DEFAULT_INPUT} was not found. The workflow builds that file.")
        print(add_workflow(args.directory))
        return 0
    args.directory.mkdir(parents=True, exist_ok=True)
    names = [DEFAULT_INPUT, LOCAL_CSS]
    for name in names:
        target = args.directory / name
        content = (files("mdresume") / "sample" / name).read_text(encoding="utf-8")
        try:
            with target.open("x", encoding="utf-8") as handle:
                handle.write(content)
            print(f"Created {target}")
        except FileExistsError:
            print(f"Kept existing {target}")
    if not args.no_git:
        print(start_history(args.directory, names))
    print("Edit resume.md, then run: mdresume")
    return 0


def _build_command(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="mdresume",
        description="Turn a Markdown file into a PDF and HTML resume.",
        epilog="Run 'mdresume init' to create a sample resume.md and resume.css.",
    )
    parser.add_argument("file", nargs="?", type=Path, default=Path(DEFAULT_INPUT),
                        help="Markdown file (default: resume.md)")
    parser.add_argument("--for", dest="version", metavar="NAME",
                        help="build a tailored version, leaving out content tagged only for others")
    parser.add_argument("--public", action="store_true",
                        help="leave out your email and phone number, for posting online")
    parser.add_argument("-t", "--theme", choices=themes(),
                        help=f"built-in theme (default: {DEFAULT_THEME})")
    parser.add_argument("-c", "--css", type=Path,
                        help="local CSS file (default: resume.css beside the Markdown file)")
    parser.add_argument("-o", "--output-dir", type=Path,
                        help="where to write the results (default: beside the Markdown file)")
    parser.add_argument("-f", "--format", choices=("all", "pdf", "html"), default="all",
                        help="what to create (default: all)")
    length = parser.add_mutually_exclusive_group()
    length.add_argument("--fit", type=_positive, metavar="N",
                        help="tighten the spacing, then shrink the text, until the PDF fits N pages")
    length.add_argument("--max-pages", type=_positive, metavar="N",
                        help="warn if the PDF is longer than N pages")
    parser.add_argument("-w", "--watch", action="store_true",
                        help="rebuild whenever the Markdown or CSS changes, with a live preview in your browser")
    parser.add_argument("--version", action="version", version=f"mdresume {__version__}")
    args = parser.parse_args(argv)
    if args.max_pages and args.format == "html":
        parser.error("--max-pages needs PDF output")
    if args.fit and args.format == "html":
        parser.error("--fit needs PDF output")

    if not args.watch:
        build(args)
        return 0
    return _watch(args)


def _css_path(args) -> Path:
    return args.css or args.file.parent / LOCAL_CSS


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ResumeError(f"{path} is not a UTF-8 text file.") from exc


def build(args, preview: Preview | None = None) -> None:
    source: Path = args.file
    if not source.is_file():
        hint = " Run 'mdresume init' to create one." if source == Path(DEFAULT_INPUT) else ""
        raise ResumeError(f"{source} was not found.{hint}")
    css_path = _css_path(args)
    if args.css and not css_path.is_file():
        raise ResumeError(f"CSS file {css_path} was not found.")

    resume = parse(_read(source), args.version)
    hidden = hide_private(resume) if args.public else {}
    if not resume.name:
        _warn("Warning: no name found. Add 'name: Your Name' at the top of the file.")
    theme = args.theme or resume.meta.get("theme") or DEFAULT_THEME
    css = _read(css_path) if css_path.is_file() else ""
    check_hidden(render(resume, theme, css), hidden)
    if preview:  # before the PDF, which takes a few seconds
        preview.show(render(resume, theme, css))

    out_dir = args.output_dir or source.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{source.stem}-{slug(args.version)}" if args.version is not None else source.stem
    if args.public:
        stem += "-public"

    if args.format != "pdf":
        target = out_dir / f"{stem}.html"
        if target.resolve() == source.resolve():
            raise ResumeError(f"The output would overwrite {source}. Rename it to end in .md.")
        target.write_text(render(resume, theme, css), encoding="utf-8")
        print(f"Created {target}")
    if args.format != "html":
        target = out_dir / f"{stem}.pdf"
        # The page is printed from a temporary folder, so point relative
        # images and fonts back at the Markdown file's folder.
        base_url = source.resolve().parent.as_uri() + "/"
        step = 0
        if args.fit:
            pages, step, fewest = write_fitted_pdf(
                lambda step: render(resume, theme, css, base_url, fit_css(step)), target, args.fit
            )
        else:
            pages = write_pdf(render(resume, theme, css, base_url), target)
        how = f", fitted with {describe(step)}" if step else ""
        print(f"Created {target} ({pages} page{'s' if pages != 1 else ''}{how})")
        if args.fit and pages > args.fit:
            _warn(f"Warning: the resume does not fit {args.fit} page{'s' if args.fit != 1 else ''}. "
                  f"It still takes {fewest} with the text at {SMALLEST_TEXT}, so it was left at its normal size. "
                  "Trim it" + ("." if theme == "compact" else " or try --theme compact."))
        if args.max_pages and pages > args.max_pages:
            _warn(f"Warning: the resume is {pages} pages, over your limit of {args.max_pages}. "
                  "Trim it or try --theme compact.")


def _snapshot(args) -> tuple:
    def stamp(path: Path):
        try:
            stat = path.stat()
            return stat.st_mtime_ns, stat.st_size
        except OSError:
            return None

    return stamp(args.file), stamp(_css_path(args))


def _watch(args) -> int:
    preview = Preview(args.file.parent)
    preview.start()
    print(f"Watching {args.file} and {_css_path(args)}. Press Ctrl+C to stop.")
    print(f"Preview: {preview.url}", flush=True)
    seen = None
    try:
        webbrowser.open(preview.url)
        while True:
            current = _snapshot(args)
            if current != seen:
                seen = current
                try:
                    build(args, preview)
                except (ResumeError, OSError) as exc:
                    _warn(f"Error: {exc}")
                    preview.fail(f"Error: {exc}")
                sys.stdout.flush()
            time.sleep(0.4)
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0
    finally:
        preview.stop()
