# Tutorial: build your resume with mdresume

In this tutorial you write a resume in Markdown, turn it into a PDF, change how it looks, and
build a tailored version for one kind of job. For a short reference to every option, see the
[README](README.md).

## 1. Install

You need [uv](https://docs.astral.sh/uv/) and, for PDF output, Chrome, Edge, Chromium or (on
macOS) Brave.

```bash
uv tool install mdresume-cli
```

Check that it works:

```bash
mdresume --version
```

## 2. Create and build the sample

Create a folder for your resume and go into it:

```bash
mdresume init my-resume
```

```bash
cd my-resume
```

You now have two files to edit:

- `resume.md` holds the content.
- `resume.css` holds your own styles. Everything in it is commented out for now.

If the folder is not already in a git project, `init` also starts one with a first commit. Add
`--no-git` if you do not want that.

Build the resume:

```bash
mdresume
```

```text
Created resume.html
Created resume.pdf (1 page)
```

Open `resume.pdf` to see the result.

## 3. Turn on the live preview

```bash
mdresume --watch
```

A preview opens in your browser and reloads each time you save `resume.md` or `resume.css`.
It shows the pages as separate sheets of paper, so you can see what falls on each one.
Mistakes show at the bottom of the page. Leave it running while you follow the next steps, and
press Ctrl+C when you want to stop.

## 4. Write your content

Replace everything in `resume.md` with this:

```markdown
---
name: Sam Rivera
title: Software Engineer
email: sam@example.com
phone: +1 555 010 0142
location: Lisbon, Portugal
links:
  - GitHub: https://github.com/example
---

Software engineer with six years of experience in web services and data systems.

## Experience

### Senior Engineer | Acme Corp | Lisbon | 2022 – Present

- Cut API latency by 40% by adding a cache
- Built a pipeline that processes 2 million events a day
- Mentored three engineers

### Engineer | Example Labs | Porto | 2019 – 2022

- Moved the billing system to a new database with no downtime

## Skills

- **Languages:** Python, Go, SQL
- **Tools:** PostgreSQL, Kafka, Docker

## Education

### BSc Computer Science | Example University | 2015 – 2019
```

The file has three parts:

1. **Details**, between the two `---` lines. They become the header. All of them are optional.
2. **Introduction**, the text before the first `##`.
3. **Sections**, each starting with `##`. Use any names, in any order.

Inside a section, `###` starts an entry, with its parts separated by `|`:

```text
### Title | Organisation | Location | Dates
```

Only the title is required. The last part is treated as the date if it contains a year or a
word like "Present". That is why the Education entry works without a location.

Now replace the sample details with your own, or keep them until you finish the tutorial.

## 5. Choose a theme

There are four themes:

| Theme | Look |
|---|---|
| `classic` | Serif text with a centred header. This is the default |
| `modern` | Sans-serif text with a bold name and an accent colour |
| `compact` | Small text and tight spacing, to fit more on a page |
| `swiss` | Section rules across the page, with the text indented from the left |

Stop the preview with Ctrl+C, then try one:

```bash
mdresume --theme modern
```

To keep a theme, add it to the details at the top of `resume.md`:

```yaml
theme: modern
```

`--theme` on the command line wins over the one in the file.

## 6. Adjust the style

Your `resume.css` loads after the theme, so your rules win. Add this at the end of the file to
change the accent colour and text size, and to print on US Letter paper instead of A4:

```css
:root {
  --accent: #8a2846;
  --font-size: 10.5pt;
}

@page { size: letter; }
```

You can also style a single section. Its class comes from its heading, so `## Skills` becomes
`.section-skills`:

```css
.section-skills { font-size: 0.95em; }
```

The [README](README.md#styling) lists all the variables and classes.

## 7. Try two columns

To move sections into a narrow side column, list them in the details at the top:

```yaml
sidebar: [Skills, Education]
sidebar-position: left
```

Leave out `sidebar-position` to put the column on the right.

Some resume scanners handle columns badly. For online applications, one column is the safer
choice, so remove these two lines before you build a resume for one.

## 8. Tailor it to a job

You can keep everything in one file and build versions that show only what suits a job. Put a
`{for: ...}` tag at the end of a bullet, paragraph or heading. Change the first entry to:

```markdown
### Senior Engineer | Acme Corp | Lisbon | 2022 – Present

- Cut API latency by 40% by adding a cache {for: backend}
- Built a pipeline that processes 2 million events a day {for: data}
- Mentored three engineers
```

Then list the versions in the details at the top. Each one can replace any other detail, such
as the title:

```yaml
versions:
  backend:
    title: Backend Engineer
  data:
    title: Data Engineer
```

Build the backend version:

```bash
mdresume --for backend
```

```text
Created resume-backend.html
Created resume-backend.pdf (1 page)
```

The title is now "Backend Engineer", and the pipeline bullet is gone. The bullet without a tag
is in every version.

Some things to know:

- Use commas for more than one version: `{for: backend, data}`.
- A tag on a `##` or `###` heading covers everything under it.
- Plain `mdresume` still builds the full resume. The tags never show in the result.
- `versions` is optional, but listing every version there means a misspelled tag is reported.

To see which version suits a job, save the posting as `job.txt` and compare them:

```bash
mdresume match job.txt
```

It lists the skills your resume has and lacks, and how many each version covers.

## 9. Check the length and send it

Get a warning if the PDF is longer than one page:

```bash
mdresume --for backend --max-pages 1
```

If it is slightly too long, let mdresume tighten the spacing and text to fit:

```bash
mdresume --for backend --fit 1
```

If it still does not fit, cut some content or try `--theme compact`.

Then look for problems, such as leftover example details or text that a resume scanner would miss:

```bash
mdresume check --for backend
```

To write only the PDF, into a separate folder:

```bash
mdresume --for backend --format pdf --output-dir out
```

This creates `out/resume-backend.pdf`, ready to send.

To add a cover letter with the same header and style, create a sample, edit it, and build it:

```bash
mdresume letter --new
mdresume letter
```

## 10. Save your progress

If `init` started a git project, commit whenever you reach a version worth keeping:

```bash
git commit -am "Add backend and data versions"
```

The PDF and HTML files are left out, because you can always build them again.

## 11. Edit and publish on GitHub

`init` also added a workflow that lets GitHub build your resume. Create an empty project on GitHub,
push yours to it, and from then on you can edit `resume.md` on the GitHub website. Each commit
rebuilds the PDF and HTML. See [Edit on GitHub](README.md#edit-on-github) for where to find them,
how to turn them into a website, and how to attach the PDF to a release.

To post your resume somewhere else, leave out your email and phone number:

```bash
mdresume --public
```

This creates `resume-public.pdf` and `resume-public.html`.

## If something goes wrong

| Message or problem | What to do |
|---|---|
| `resume.md was not found` | Go to the folder with your resume, or give the path: `mdresume path/to/file.md` |
| `PDF output needs Chrome, Edge or Chromium` | Install one, or set `MDRESUME_BROWSER` to the path of your browser. The HTML is still created |
| `The details at the top of the file are not valid` | Check the line it names. Put quotes around values that contain `: ` |
| `'sidebar' lists '...', but there is no such section` | Make the name in `sidebar` match a `##` heading |
| `There is no version '...'` | Check the name after `--for` against your tags and `versions` |
| GitHub refuses a push that has a workflow file | Your access token needs the `workflow` permission. With the GitHub CLI, run `gh auth refresh -s workflow` |
| A date shows up as a location or organisation | Include a four-digit year, or a word like "Present" |
