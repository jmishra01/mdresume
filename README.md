# mdresume

Turn a Markdown file into a well-structured PDF and HTML resume, styled with CSS.

## Use it in your browser

The web app at <https://jmishra01.github.io/mdresume/> needs no install. Write on one side, see
the resume on the other as sheets of paper, and save it as a PDF, HTML or Markdown file. Your text stays in your
browser. It takes the same Markdown and CSS as the command below, except that images need a
full `https://` address.

## Install

```bash
uv tool install mdresume-cli
```

Or with pip: `pip install mdresume-cli`. The package is called `mdresume-cli`, and the command is
`mdresume`.

PDF output uses an installed Chrome, Edge, Chromium or (on macOS) Brave. Without one, you still
get the HTML. To pick a specific browser, set `MDRESUME_BROWSER` to its path.

## Use

```bash
mdresume init
```

This creates a sample `resume.md` and `resume.css`. It never overwrites existing files.

It also starts a git project with a first commit, so you can keep a history of your resume.
The generated PDF and HTML are left out through `.gitignore`. Inside an existing git project,
git is left alone. Use `mdresume init --no-git` to skip this. To save a new version later:

```bash
git commit -am "Update experience"
```

Edit them, then run:

```bash
mdresume
```

| Command | What it does |
|---|---|
| `mdresume jane.md` | Build another file |
| `mdresume --for backend` | Build a tailored version. See [below](#tailored-versions) |
| `mdresume --public` | Leave out your email and phone number. See [below](#public-version) |
| `mdresume --theme modern` | Use a theme: `classic`, `modern`, `compact` or `swiss` |
| `mdresume --css my.css` | Use another CSS file |
| `mdresume --output-dir out` | Write the results to another folder |
| `mdresume --format pdf` | Create only `pdf` or only `html` |
| `mdresume --fit 1` | Tighten the PDF until it fits one page. See [below](#fit-to-pages) |
| `mdresume --max-pages 1` | Only warn when the PDF is too long |
| `mdresume check` | Look for problems before you send it. See [below](#check-your-resume) |
| `mdresume match job.txt` | Compare your resume with a job posting. See [below](#match-a-job-posting) |
| `mdresume letter` | Build a matching cover letter. See [below](#cover-letter) |
| `mdresume --watch` | Rebuild on every save, with a live preview in your browser |

`--watch` opens a preview tab in your default browser and reloads it each time you save the
Markdown or CSS. The preview is served only on your own computer, normally at
`http://127.0.0.1:8765/`. Build errors show at the bottom of the page. Press Ctrl+C to stop.

The preview shows separate sheets of paper, broken where the PDF breaks. It is laid out by your
own browser, so its fonts can still move a line. A browser that cannot do this shows one
continuous page instead. The HTML file is always one continuous page.

### Check your resume

`mdresume check` makes the PDF, reads its text back as a resume scanner would, and reports what it
finds. It does not create or change any files.

- **Problems:** names, contact details, headings or dates that are missing or out of order in the
  PDF's text, unreadable characters, empty sections, dates that run backwards, and leftovers such
  as `TODO` or an `example.com` address. The exit code is then 1, so scripts can stop.
- **Suggestions:** entries without a date, dates written in different ways, bullets over 40 words,
  and two columns.

Add `--for backend`, `--theme` or `--css` to check what you will send. `mdresume check --text`
prints the text it read. Scanners differ, so a clean result is not a promise that every one reads
your resume correctly. Text in scripts such as Arabic, Hebrew and Hindi is skipped, because it
cannot be read back reliably.

### Match a job posting

Save the text of a job posting in a file, then run:

```bash
mdresume match job.txt
```

It lists the skills and names in the posting that your resume has, the ones it does not, and other
words the posting repeats. If you use [tailored versions](#tailored-versions), it also shows how
many each version covers. With `--for backend`, it points out what is in your file but not in that
version. Use `mdresume match -` to paste the posting instead.

Nothing leaves your computer. It compares words, not meaning, so read the list with care and add
only what is true. It works best with postings in English.

### Cover letter

```bash
mdresume letter --new
```

This creates a sample `letter.md` beside your resume. Edit it, then run `mdresume letter` to get
`letter.pdf` and `letter.html`. The name, contact details, theme and CSS come from `resume.md`, so
the two always match.

```markdown
---
to:
  - Hiring Team
  - Acme Corp
date: 25 December 2026
subject: Application for Backend Engineer
for: backend
---

Dear Hiring Team,
```

All details at the top are optional. `for` takes the title and contact details from a
[tailored version](#tailored-versions), and `theme` changes the theme for this letter only.

For several jobs, give each letter a name: `mdresume letter --new letter-acme.md`, then
`mdresume letter letter-acme.md`. If the resume is elsewhere, add `--resume path/to/resume.md`.
`--theme`, `--css`, `--output-dir`, `--format`, `--fit`, `--max-pages` and `--watch` work as they
do for the resume. `{for: ...}` tags do not work inside a letter.

### Fit to pages

`mdresume --fit 1` first tightens the spacing, then shrinks the text, and stops as soon as the
PDF fits. The main text never goes below 8.5pt. If the resume still does not fit, you get a
warning and the PDF keeps its normal size, so trim some content.

Only the PDF and the live preview change, not the HTML. Page margins stay as they are, and so do
sizes and gaps you set directly in `resume.css`, rather than through its variables. Fitting
prints the PDF up to six times, so it takes longer than a normal build.

### Public version

`mdresume --public` leaves out your email and phone number, so the result is safer to post online.
It creates `resume-public.pdf` and `resume-public.html`, and works with `--for` too.

To choose what to leave out, list any of `email`, `phone`, `location` and `website` at the top of
the file:

```yaml
private: [email, phone, location]
```

If your hidden email or phone number is also written elsewhere in the resume, the build stops with
an error. A location or website written elsewhere is not checked. Post only the `-public` files:
`resume.md` still has everything.

## Edit on GitHub

`mdresume init` also adds a GitHub workflow, `.github/workflows/resume.yml`. Once your project is
on GitHub, you can edit your resume there with nothing installed: open `resume.md`, click the
pencil, and commit to `main` or `master`. GitHub then rebuilds the PDF and HTML.

- **Download them:** open the **Actions** tab, choose the latest run, and get the `resume` file
  under **Artifacts**.
- **Or publish them:** set **Settings > Pages > Source** to **GitHub Actions**, then choose
  **Actions > Resume > Run workflow**. Your resume becomes a website, with the PDF at
  `resume.pdf`, and each later commit updates it.
- **Or keep a copy in a release:** choose **Releases > Draft a new release**, pick a new tag such
  as `v1.0`, and publish it. GitHub builds the PDF and attaches it to the release. The newest one
  is always at `https://github.com/you/your-project/releases/latest/download/resume.pdf`.

Anyone can open the website, normally even when the project is private, so it uses the
[public version](#public-version), without your email and phone number. The download and the
release PDF keep them. On a free GitHub plan, Pages needs a public project, and that shows
`resume.md` and its whole history, including any contact details in it, along with your releases.

For a project you already have, run this in its top folder, then commit and push the new file. It
expects your resume to be called `resume.md`:

```bash
mdresume init --publish
```

If that project already publishes a website through GitHub Actions, the resume would replace it, so
give your resume its own project. The PDF is made on Linux, whose fonts differ, so lines may wrap
in other places than on your computer.

## Markdown format

```markdown
---
name: Jane Doe
title: Backend Engineer
email: jane@example.com
phone: +1 555 010 0199
location: Berlin, Germany
website: https://example.com
links:
  - GitHub: https://github.com/example
theme: modern
---

A short introduction.

## Experience

### Senior Engineer | Acme Corp | Berlin | 2022 – Present

- Cut API latency by 40%
```

All details at the top are optional. `lang` is also accepted (default `en`). Without a
`name`, the first `# Heading` is used.

- `##` starts a section. Use any names, in any order.
- `###` starts an entry: `Title | Organisation | Location | Dates`. Everything after the
  title is optional. The last part counts as the date if it has a year or a word like
  "Present". Write `\|` for a literal bar.
- `sidebar` in the details at the top moves sections to a second column. See below.
- HTML inside the Markdown is passed through, so build only files you trust.

### Two columns

List the sections to show in a narrow column. This works with every theme:

```yaml
sidebar: [Skills, Education]
sidebar-position: left
```

`sidebar-position` is `left` or `right`. Without it, the sidebar is on the right.

They appear in the order you list them, and the other sections stay in the main column. Case
does not matter. In the PDF's text, the main column comes before the sidebar, but some resume
scanners still handle columns badly, so one column is the safer choice for online applications.

### Tailored versions

Keep everything in one file and mark what belongs only in some versions, with `{for: ...}` at
the end of a heading, paragraph or bullet:

```markdown
### Senior Engineer | Acme Corp | 2022 – Present

- Mentored three engineers
- Cut API latency by 40% {for: backend}
- Built the event pipeline {for: backend, data}

## Publications {for: data}
```

`mdresume --for backend` then creates `resume-backend.pdf` and `resume-backend.html`. Content
without a tag is in every version. A tag on a `##` or `###` heading covers everything under it,
and one on a bullet covers the bullets nested in it. Sections left with nothing in them are
dropped.

Without `--for`, you get the full resume with everything in it. The tags are never shown.

A version can also change any of the details at the top:

```yaml
title: Software Engineer
versions:
  backend:
    title: Backend Engineer
  data:
    title: Data Engineer
    sidebar: [Skills]
```

`versions` is optional. If you use it, list every version there, so that a misspelled tag is
reported instead of quietly hiding content.

## Styling

`resume.css` beside the Markdown file is picked up automatically and loads after the theme,
so your rules win. Most changes need one variable:

```css
:root { --accent: #8a2846; --font-size: 10.5pt; }
@page { size: letter; }
```

Variables: `--font-body`, `--font-heading`, `--font-size`, `--line-height`, `--text`,
`--muted`, `--accent`, `--rule`, `--section-gap`, `--entry-gap`, `--item-gap`, `--letter-gap`. The `swiss`
theme also has `--indent`, the width of its left margin column. With a sidebar, use
`--sidebar-width` and `--sidebar-gap`.

Classes: `.name`, `.title`, `.contacts`, `.contact-email`, `.intro`, `.section`,
`.section-title`, `.entry`, `.entry-title`, `.entry-org`, `.entry-location`, `.entry-date`,
`.entry-body`, `.columns`, `.main-column`, `.sidebar`, and in a cover letter `.letter`,
`.letter-to`, `.letter-date`, `.letter-subject`, `.letter-body`. Each section also gets a class from its heading: `## Skills` becomes
`.section-skills`.

Image and font paths, including those in the CSS, are relative to the Markdown file. If you
write the HTML to another folder, copy those files along with it.

## Develop

```bash
uv run pytest
```

The web app in `web/` runs this same package in the browser with
[Pyodide](https://pyodide.org). To try it locally, build it, then open <http://localhost:8000>:

```bash
python3 web/build.py && python3 -m http.server -d _site
```

Every push to `main` publishes it to GitHub Pages. This needs **Settings > Pages > Source** set
to **GitHub Actions** once.

To release, change the version in `src/mdresume/__init__.py`, push it, then publish a GitHub
release with the matching tag, such as `v0.1.0`. The package is published to PyPI as
`mdresume-cli`.

## License

MIT
