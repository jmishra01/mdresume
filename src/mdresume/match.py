"""Compare a job posting with a resume. It only looks at words, and nothing leaves this computer."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from html import unescape

from .parser import Resume

# Skills to notice even in lower case or at the start of a sentence, where names cannot be told
# from ordinary words. Other names are found by their capital letters.
_KNOWN = """
agile, airflow, ansible, angular, apache spark, autocad, aws, azure, bash, bigquery, bookkeeping,
budgeting, business analysis, change management, ci/cd, cloudformation, computer vision, copywriting,
crm, css, customer service, cybersecurity, data analysis, data engineering, data science,
data visualization, databricks, deep learning, django, docker, elasticsearch, email marketing, excel,
fastapi, figma, financial modelling, financial modeling, flask, forecasting, gcp, git, github actions, golang,
google analytics, google cloud, grafana, graphql, hadoop, html, hubspot, illustrator, indesign, java,
javascript, jenkins, jira, kafka, kanban, kotlin, kubernetes, laravel, linux, looker, machine learning,
matlab, microservices, mongodb, mysql, natural language processing, negotiation, next.js, node.js, numpy,
pandas, payroll, photoshop, php, postgres, postgresql, power bi, powerpoint, procurement, product management,
project management, prometheus, public speaking, python, pytorch, quickbooks, rabbitmq, react, redis,
rest api, risk management, ruby on rails, salesforce, sap, scala, scikit-learn, scrum, seo, sketch, snowflake,
spring boot, sql, stakeholder management, supply chain, swift, tableau, technical writing, tensorflow,
terraform, test automation, typescript, user research, vue, wireframing, wordpress
"""
# Different ways to write one thing, as words after `_words`.
_SAME = {
    "k8s": "kubernetes", "js": "javascript", "ts": "typescript", "postgres": "postgresql",
    "nodejs": "node.js", "node": "node.js", "reactjs": "react", "react.js": "react", "vuejs": "vue", "vue.js": "vue",
    "nextjs": "next.js", "sklearn": "scikit-learn", "powerbi": "power bi", "ml": "machine learning",
    "nlp": "natural language processing", "modelling": "modeling", "apis": "api", "rails": "ruby on rails",
}
_COMMON = set("""
a about above across after all also always am an and any anyone are around as at be because been before being below best
better between both but by can come could day days do does doing done down each either etc even every everyone first for
from full get give go going good great had has have having he help helping her here high him his how i if in include
included includes including into is it its itself join just keep know large least less like ll look looking love lot
made make making many may me might more most much must my need needed needs new next no non not now of off offer on
once one only open or other our out over own part per please plus re real right s see several she should since small so
some someone something such sure t take than that the their them then there these they thing things this those through
time to today together too two three up us use used using ve very via want was way ways we well were what when where
whether which while who why will with within without work worked working works would year years you your yourself
ability able apply applicant applicants application background benefit benefits bonus bring build building business
candidate candidates career client clients colleagues come company competitive contribute create culture customer
customers daily deliver desirable develop developing development drive employee employees employer employment ensure
environment equal equivalent essential excellent experience experienced expect expected fast flexible following focus
friendly fulltime grow growing growth hands-on holiday home hybrid ideal ideally impact improve industry insurance
interview job key knowledge lead leading learn learning level life location looking maintain manage member members
minimum mission month months nice office opportunities opportunity office organisation organization package paid
passion passionate pay people person position preferred product products professional proven provide qualification
qualifications quality range related relevant remote report required requirement requirements responsibilities
responsibility responsible role roles run running salary senior junior service services similar skill skills solid
solution solutions strong success successful support supporting system systems take team teams tools understand
understanding value values week weeks welcome world
""".split())
_NOT_SKILLS = set("""
monday tuesday wednesday thursday friday saturday sunday january february march april june july august september
october november december eu uk us usa usd eur gbp inr chf cad aud pto hr ceo cto cfo vp gmbh inc ltd llc ag plc
english i.e e.g ok faq id am pm covid-19 401k
""".split())
_WORD = re.compile(r"[^\W_](?:[\w+#]|[.&'’/-](?=\w))*", re.U)


@dataclass
class Match:
    """Terms of a job posting, in the order they matter: names and skills, then repeated words."""

    found: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    repeated: list[tuple[str, int]] = field(default_factory=list)  # also missing


class _Terms:
    """The words of a text, reduced so that small differences in writing do not matter."""

    def __init__(self, text: str):
        self.text = f" {' '.join(_words(text))} "

    def __contains__(self, term: str) -> bool:
        words = _words(term)
        return bool(words) and f" {' '.join(words)} " in self.text


def _words(text: str) -> list[str]:
    words = []
    for word in _WORD.findall(text):
        # "Python/Django" is two words, but "CI/CD" is one.
        parts = [word] if word.lower() == "ci/cd" else word.split("/")
        for part in parts:
            if part == "Go":  # the language, not the word
                part = "golang"
            for piece in re.split(r"[\s-]+", _SAME.get(part.lower(), part.lower())):
                words.append(_stem(piece))
    return words


def _stem(word: str) -> str:
    """Join forms such as "manage", "managed" and "managing". It need not be a real word."""
    word = re.sub(r"['’]s$", "", word)
    if len(word) < 5 or not word.isalpha():
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    for ending in ("ing", "ed", "es", "s", "e"):
        if word.endswith(ending) and not word.endswith("ss") and len(word) - len(ending) >= 3:
            word = word[: -len(ending)]
            break
    return word[:-1] if len(word) > 4 and word[-1] == word[-2] and word[-1] not in "ls" else word


def resume_text(resume: Resume) -> str:
    parts = [resume.title, resume.intro]
    for section in [*resume.sections, *resume.sidebar]:
        parts += [section.title, section.body]
        for entry in section.entries:
            parts += [entry.title, entry.org, entry.location, entry.body]
    return unescape(re.sub(r"<[^>]*>", " ", " \n ".join(parts)))


def match(posting: str, resume: str) -> Match:
    """Compare the text of a job posting with the text of a resume."""
    posting = re.sub(r"\S+@\S+|\b(?:https?://|www\.)\S+", " ", posting)
    result = Match()
    have = _Terms(resume)
    names = _names(posting)
    for name in names:
        (result.found if name in have else result.missing).append(name)
    named = _Terms(" | ".join(names))
    result.repeated = [(word, count) for word, count in _repeated(posting) if word not in have and word not in named]
    return result


def _names(posting: str) -> list[str]:
    """Return the skills, tools and other names in a posting, in order, each once."""
    found: dict[str, tuple[int, str]] = {}

    def add(position: int, name: str) -> None:
        key = " ".join(_words(name))
        if key and (key not in found or position < found[key][0]):
            found[key] = (position, name)

    known = [term.strip() for term in _KNOWN.replace("\n", " ").split(",")]
    for term in known:
        pattern = r"[\s-]+".join(re.escape(word) for word in term.split())
        if hit := re.search(rf"(?<![\w.+#-]){pattern}(?![\w+#])", posting, re.I):
            add(hit.start(), hit[0])
    covered = {word for term in found for word in term.split()}

    lower = {word for word in _WORD.findall(posting) if word.isalpha() and word.islower()}
    for line in re.finditer(r"[^\n]+", posting):
        # Capital letters say nothing in a heading such as "WHAT WE OFFER" or "Your Profile:".
        text = line[0].strip()
        if "," not in text and "/" not in text and (text.endswith(":") or (text.isupper() and len(text) > 5)):
            continue
        for run in _capital_runs(line[0]):
            name = " ".join(word for _, word in run)
            words = [word.lower() for _, word in run]
            if name not in ("Go", "R") and all(w in _COMMON or w in _NOT_SKILLS or w in lower for w in words):
                continue
            if all(w in covered for w in _words(name)):
                continue
            add(line.start() + run[0][0], name)
    return [name for _, name in sorted(found.values())]


def _capital_runs(line: str) -> list[list[tuple[int, str]]]:
    """Return groups of neighbouring words that look like names, such as "Google Cloud"."""
    runs: list[list[tuple[int, str]]] = []
    end = None
    starts_sentence = True
    for hit in _WORD.finditer(line):
        between = line[end or 0 : hit.start()]
        if end is None or re.search(r"[.!?:;•*–—]\s|[.!?:]$|\s-\s", between):
            starts_sentence = True
        position = hit.start()
        for word in hit[0].split("/") if hit[0].lower() != "ci/cd" else [hit[0]]:
            special = len(word) > 1 and (
                any(c.isupper() for c in word[1:]) or (word[0].isalpha() and re.search(r"[\d+#]", word))
            )
            capital = word[0].isupper() and (len(word) > 1 or word in "CR") and not starts_sentence
            plain = word.lower()
            ordinary = {plain, plain.removesuffix("s"), re.split("['’]", plain)[0]} & (_COMMON | _NOT_SKILLS)
            if (special or capital) and (not ordinary or word in ("Go", "R")):
                if runs and capital and between == " " and runs[-1][-1][0] + len(runs[-1][-1][1]) == end == position - 1:
                    runs[-1].append((position, word))
                else:
                    runs.append([(position, word)])
            position += len(word) + 1
            starts_sentence = False
        end = hit.end()
    return runs


def _repeated(posting: str) -> list[tuple[str, int]]:
    """Return ordinary words used more than once, most frequent first."""
    counts: Counter[str] = Counter()
    shown: dict[str, str] = {}
    common = {_stem(word) for word in _COMMON} | _COMMON
    for word in _WORD.findall(posting):
        plain = word.lower()
        stem = _stem(plain)
        if len(plain) < 4 or not plain.isalpha() or plain in common or stem in common or plain in _NOT_SKILLS:
            continue
        counts[stem] += 1
        shown.setdefault(stem, plain)
    return [(shown[stem], count) for stem, count in counts.most_common() if count > 1]
