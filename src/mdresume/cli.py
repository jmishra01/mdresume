"""The `mdresume` command."""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
import webbrowser
from collections.abc import Callable
from datetime import date
from importlib.resources import files
from pathlib import Path

from . import ResumeError, __version__
from .check import check
from .fit import SMALLEST_TEXT, describe, fit_css, write_fitted_pdf
from .history import add_workflow, start_history
from .letter import parse_letter
from .match import match, resume_text
from .parser import Resume, parse
from .pdf import read_text, write_pdf
from .preview import Preview
from .public import check_hidden, hide_private
from .render import DEFAULT_THEME, render, themes
from .versions import slug

DEFAULT_INPUT = "resume.md"
LOCAL_CSS = "resume.css"
DEFAULT_LETTER = "letter.md"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        if argv[:1] == ["init"]:
            return _init(argv[1:])
        if argv[:1] == ["check"]:
            return _check(argv[1:])
        if argv[:1] == ["match"]:
            return _match(argv[1:])
        if argv[:1] == ["letter"]:
            return _letter(argv[1:])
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


def _add_file_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("file", nargs="?", type=Path, default=Path(DEFAULT_INPUT),
                        help="Markdown file (default: resume.md)")
    parser.add_argument("--for", dest="version", metavar="NAME",
                        help="use a tailored version, leaving out content tagged only for others")


def _add_style_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("-t", "--theme", choices=themes(),
                        help=f"built-in theme (default: {DEFAULT_THEME})")
    parser.add_argument("-c", "--css", type=Path,
                        help="local CSS file (default: resume.css beside the Markdown file)")


def _add_output_options(parser: argparse.ArgumentParser) -> None:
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


def _check_output_options(parser: argparse.ArgumentParser, args) -> None:
    if args.max_pages and args.format == "html":
        parser.error("--max-pages needs PDF output")
    if args.fit and args.format == "html":
        parser.error("--fit needs PDF output")


def _check(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="mdresume check",
        description="Read the PDF back as text, as a resume scanner would, and report problems. "
                    "No files are created. The exit code is 1 if there are problems.",
    )
    _add_file_options(parser)
    _add_style_options(parser)
    parser.add_argument("--text", action="store_true", help="only print the text found in the PDF")
    args = parser.parse_args(argv)
    resume, theme, css = _load(args)
    with tempfile.TemporaryDirectory(prefix="mdresume-check-", ignore_cleanup_errors=True) as tmp:
        target = Path(tmp, "resume.pdf")
        pages = write_pdf(render(resume, theme, css, _base_url(args.file)), target)
        text = read_text(target)
    if args.text:
        print(text)
        return 0

    findings = check(resume, text)
    print(f"Checked {args.file} as a PDF ({pages} page{'s' if pages != 1 else ''})")
    for finding in findings:
        print(f"{'Problem' if finding.problem else 'Suggestion'}: {finding.message}")
    problems = sum(f.problem for f in findings)
    if not problems:
        print("No problems found. Scanners differ, so this cannot promise that every one reads it correctly.")
    return 1 if problems else 0


def _match(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="mdresume match",
        description="List the skills and words of a job posting that your resume does and does not have. "
                    "It runs on this computer only, and works best with postings in English.",
    )
    parser.add_argument("job", help="text file with the job posting, or - to read what you paste or pipe in")
    _add_file_options(parser)
    args = parser.parse_args(argv)
    if args.job == "-":
        if sys.stdin.isatty():
            print("Paste the job posting, then press Ctrl+D (on Windows, Ctrl+Z and Enter):", flush=True)
        posting = sys.stdin.read()
    else:
        if not Path(args.job).is_file():
            raise ResumeError(f"{args.job} was not found. Save the text of the job posting in a file, or use -.")
        posting = _read(Path(args.job))
    if not posting.strip():
        raise ResumeError("The job posting is empty.")

    source = _read_source(args.file)
    full = parse(source)
    resume = parse(source, args.version) if args.version is not None else full
    result = match(posting, resume_text(resume))
    if not result.found and not result.missing and not result.repeated:
        print("No skills or repeated words were found in the job posting.")
        return 0

    everywhere = match(posting, resume_text(full))
    left_out = [name for name in result.missing if name in everywhere.found]
    missing = [name for name in result.missing if name not in left_out]
    count = len(result.found) + len(result.missing)
    if count:
        print(f"Your resume has {len(result.found)} of the {count} skills and names in the job posting.")
    else:
        print("No skills or names were found in the job posting, only repeated words.")
    for label, names in (
        ("In your resume", result.found),
        (f"In {args.file}, but not in the '{args.version}' version", left_out),
        ("Not in your resume", missing),
        ("Other words the posting repeats, not in your resume", [f"{w} ({n} times)" for w, n in result.repeated]),
    ):
        if names:
            print(f"\n{label}:\n  {', '.join(names)}")
    if args.version is None and full.versions and count:
        print("\nBy version:")
        for version in full.versions:
            found = len(match(posting, resume_text(parse(source, version))).found)
            print(f"  --for {version}: {found} of {count}")
    print("\nThis compares words, not meaning, so it can miss some and list a few that do not matter. "
          "Add only what is true.")
    return 0


def _build_command(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="mdresume",
        description="Turn a Markdown file into a PDF and HTML resume.",
        epilog="Run 'mdresume init' to create a sample resume.md and resume.css, "
               "'mdresume check' to look for problems in your resume, "
               "'mdresume match job.txt' to compare it with a job posting, "
               "or 'mdresume letter' to build a cover letter.",
    )
    _add_file_options(parser)
    _add_style_options(parser)
    parser.add_argument("--public", action="store_true",
                        help="leave out your email and phone number, for posting online")
    _add_output_options(parser)
    parser.add_argument("--version", action="version", version=f"mdresume {__version__}")
    args = parser.parse_args(argv)
    _check_output_options(parser, args)
    if not args.watch:
        build(args)
        return 0
    return _watch(args, build, [args.file, _css_path(args)])


def _letter(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="mdresume letter",
        description="Turn a Markdown cover letter into a PDF and HTML, with the header and style of your resume.",
    )
    parser.add_argument("letter", nargs="?", type=Path, default=Path(DEFAULT_LETTER),
                        help="Markdown file with the letter (default: letter.md)")
    parser.add_argument("--new", action="store_true", help="create a sample letter to edit, and stop")
    parser.add_argument("-r", "--resume", dest="file", type=Path,
                        help="the resume to take the header from (default: resume.md beside the letter)")
    _add_style_options(parser)
    _add_output_options(parser)
    args = parser.parse_args(argv)
    _check_output_options(parser, args)
    args.file = args.file or args.letter.parent / DEFAULT_INPUT
    if args.new:
        return _new_letter(args.letter)
    if not args.watch:
        build_letter(args)
        return 0
    return _watch(args, build_letter, [args.letter, args.file, _css_path(args)])


def _new_letter(target: Path) -> int:
    today = date.today()
    sample = (files("mdresume") / "sample" / "letter.md").read_text(encoding="utf-8")
    try:
        with target.open("x", encoding="utf-8") as handle:
            handle.write(sample.replace("{date}", f"{today.day} {today:%B %Y}"))
    except FileExistsError:
        raise ResumeError(f"{target} already exists. To start another, name it: "
                          "mdresume letter --new letter-acme.md") from None
    build_it = "mdresume letter" + ("" if target == Path(DEFAULT_LETTER) else f" {target}")
    print(f"Created {target}\nEdit it, then run: {build_it}")
    return 0


def _css_path(args) -> Path:
    return args.css or args.file.parent / LOCAL_CSS


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ResumeError(f"{path} is not a UTF-8 text file.") from exc


def _base_url(source: Path) -> str:
    """The PDF is printed from a temporary folder, so point relative images and fonts back here."""
    return source.resolve().parent.as_uri() + "/"


def _read_source(source: Path) -> str:
    if not source.is_file():
        hint = " Run 'mdresume init' to create one." if source == Path(DEFAULT_INPUT) else ""
        raise ResumeError(f"{source} was not found.{hint}")
    return _read(source)


def _load(args) -> tuple[Resume, str, str]:
    """Return the parsed resume, its theme and the local CSS."""
    text = _read_source(args.file)
    css_path = _css_path(args)
    if args.css and not css_path.is_file():
        raise ResumeError(f"CSS file {css_path} was not found.")

    resume = parse(text, args.version)
    if not resume.name:
        _warn("Warning: no name found. Add 'name: Your Name' at the top of the file.")
    theme = args.theme or resume.meta.get("theme") or DEFAULT_THEME
    css = _read(css_path) if css_path.is_file() else ""
    return resume, theme, css


def build(args, preview: Preview | None = None) -> None:
    source: Path = args.file
    resume, theme, css = _load(args)
    hidden = hide_private(resume) if args.public else {}
    check_hidden(render(resume, theme, css), hidden)
    stem = f"{source.stem}-{slug(args.version)}" if args.version is not None else source.stem
    if args.public:
        stem += "-public"
    _write(args, source, stem, "resume", theme, preview,
           lambda base_url="", tighter="": render(resume, theme, css, base_url, tighter))


def build_letter(args, preview: Preview | None = None) -> None:
    source: Path = args.letter
    if not source.is_file():
        raise ResumeError(f"{source} was not found. Run 'mdresume letter --new' to create a sample letter.")
    letter = parse_letter(_read(source))
    if not letter.body:
        raise ResumeError(f"{source} has no text.")
    args.version = letter.version
    resume, theme, css = _load(args)
    theme = args.theme or letter.theme or theme
    _write(args, source, source.stem, "letter", theme, preview,
           lambda base_url="", tighter="": render(resume, theme, css, base_url, tighter, letter))


def _write(args, source: Path, stem: str, what: str, theme: str, preview: Preview | None,
           page: Callable[..., str]) -> None:
    """Write the HTML and PDF of `page`, which takes a base URL and CSS that tightens the layout."""
    if preview:  # before the PDF, which takes a few seconds
        preview.show(page(tighter=fit_css(preview.fit_step)))
    out_dir = args.output_dir or source.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.format != "pdf":
        target = out_dir / f"{stem}.html"
        if target.resolve() == source.resolve():
            raise ResumeError(f"The output would overwrite {source}. Rename it to end in .md.")
        target.write_text(page(), encoding="utf-8")
        print(f"Created {target}")
    if args.format != "html":
        target = out_dir / f"{stem}.pdf"
        base_url = _base_url(source)
        step = 0
        if args.fit:
            pages, step, fewest = write_fitted_pdf(
                lambda step: page(base_url, fit_css(step)), target, args.fit
            )
        else:
            pages = write_pdf(page(base_url), target)
        if preview and step != preview.fit_step:
            preview.fit_step = step
            preview.show(page(tighter=fit_css(step)))
        how = f", fitted with {describe(step)}" if step else ""
        print(f"Created {target} ({pages} page{'s' if pages != 1 else ''}{how})")
        if args.fit and pages > args.fit:
            _warn(f"Warning: the {what} does not fit {args.fit} page{'s' if args.fit != 1 else ''}. "
                  f"It still takes {fewest} with the text at {SMALLEST_TEXT}, so it was left at its normal size. "
                  "Trim it" + ("." if theme == "compact" else " or try --theme compact."))
        if args.max_pages and pages > args.max_pages:
            _warn(f"Warning: the {what} is {pages} pages, over your limit of {args.max_pages}. "
                  "Trim it or try --theme compact.")


def _snapshot(paths: list[Path]) -> tuple:
    def stamp(path: Path):
        try:
            stat = path.stat()
            return stat.st_mtime_ns, stat.st_size
        except OSError:
            return None

    return tuple(stamp(path) for path in paths)


def _watch(args, build: Callable[..., None], paths: list[Path]) -> int:
    """Run `build` whenever one of `paths` changes. The first is the file being written."""
    preview = Preview(paths[0].parent)
    preview.start()
    print(f"Watching {', '.join(map(str, paths[:-1]))} and {paths[-1]}. Press Ctrl+C to stop.")
    print(f"Preview: {preview.url}", flush=True)
    seen = None
    try:
        webbrowser.open(preview.url)
        while True:
            current = _snapshot(paths)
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
