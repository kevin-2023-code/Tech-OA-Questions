#!/usr/bin/env python3
"""The catalog as records.

This repository carries one cut of the catalog: questions reported in an online
assessment (``oa``), filed by company. Everything here is a pure function
of the snapshot and of ``today``, so a test can render the whole repository from
a fixture and compare bytes.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date
from typing import Any

from labels import COMPANY_LABELS, company_key, company_label, display_name

#: The round this repository lists. Rows of the other rounds belong to the
#: sibling repository (Tech-Interview-Questions).
OA_ROUND = "oa"


def parse_sighting(value: str | None) -> tuple[date | None, bool]:
    """``YYYY-MM-DD`` or ``YYYY-MM`` into ``(date, month_only)``.

    A month-only value resolves to the FIRST of the month, so it can only ever
    under-claim recency. Anything unparseable is ``None``: an unreadable date
    is not a date.
    """
    if not value:
        return None, False
    text = value.strip()
    try:
        if len(text) >= 10 and text[4] == "-" and text[7] == "-":
            return date.fromisoformat(text[:10]), False
        if len(text) == 7 and text[4] == "-":
            return date(int(text[:4]), int(text[5:7]), 1), True
    except (ValueError, IndexError):
        pass
    return None, False


#: A day this many questions share is the day records were edited in bulk, not a
#: day candidates reported them. Counted over the whole catalog, where the
#: busiest real day stays well under it.
BATCH_DAY_MIN = 60


def batch_days(rows: list[dict[str, Any]]) -> frozenset[date]:
    """The days in ``reported`` that cannot be sightings."""
    counts: Counter[date] = Counter()
    for row in rows:
        day, month_only = parse_sighting(row.get("reported"))
        if day and not month_only:
            counts[day] += 1
    return frozenset(day for day, n in counts.items() if n >= BATCH_DAY_MIN)


def last_month(row: dict[str, Any], batch: frozenset[date]) -> date | None:
    """The month of the most recent report, from the question's own two fields.

    ``reported`` can name a day, but it may be the day a record was edited and
    nothing in the row tells the two apart, so no day is ever taken from it. A
    batch day is dropped together with the month it put into ``lastReported``.
    """
    day, month_only = parse_sighting(row.get("reported"))
    last, _ = parse_sighting(row.get("lastReported"))
    if day and not month_only and day in batch:
        if last and last <= day.replace(day=1):
            last = None
        day = None
    return max((d.replace(day=1) for d in (day, last) if d), default=None)


#: The site's seniority ladder, lowest first.
LEVELS = ("intern", "new-grad", "junior", "senior", "staff-plus", "manager")
LEVEL_SHORT = {
    "intern": "Intern",
    "new-grad": "New grad",
    # The rung of L4 / E4 / SDE II; the site labels it "Junior / Mid".
    "junior": "Mid",
    "senior": "Senior",
    "staff-plus": "Staff+",
    "manager": "Manager",
}

ROUNDS = ("oa", "phone-screen", "onsite", "take-home")
ROUND_SHORT = {"oa": "OA", "phone-screen": "Phone screen", "onsite": "Onsite", "take-home": "Take-home"}

#: Every kind of item an assessment can hold, in the order the pages list them:
#: ``key -> name``. The key is the address of the format's page.
FORMATS = {
    "coding": "Coding",
    "sql": "SQL",
    "ood-lld": "OOD / LLD",
    "ai-coding": "AI coding",
    "system-design": "System design",
    "debugging": "Debugging",
    "probability": "Probability",
    "statistics": "Statistics",
    "machine-learning": "Machine learning",
    "cs-fundamentals": "CS fundamentals",
    "product-case": "Product case",
    "behavioral": "Behavioral",
    "concept": "Concept",
}

FORMAT_BY_TYPE = {
    "algorithm": "coding",
    "sql": "sql",
    "object-oriented-programming": "ood-lld",
    "ai-coding": "ai-coding",
    "system-design": "system-design",
}

#: Questions answered in writing share one ``type``; ``typeLabel`` says what they
#: ask. A label not listed here reads as "Concept" until it is.
FORMAT_BY_LABEL = {
    "Production Troubleshooting": "debugging",
    "Probability & Brainteasers": "probability",
    "Statistics & Data Analysis": "statistics",
    "ML & AI Fundamentals": "machine-learning",
    "ML Coding": "machine-learning",
    "CS Fundamentals": "cs-fundamentals",
    "Data Structures & Algorithms": "cs-fundamentals",
    "Product & Business Case": "product-case",
    "Behavioral Stories": "behavioral",
    "Motivation & Culture Fit": "behavioral",
    "Project Deep Dive": "behavioral",
}


def parse_format(row: dict[str, Any]) -> str:
    return FORMAT_BY_TYPE.get(row.get("type") or "") or FORMAT_BY_LABEL.get(row.get("typeLabel") or "", "concept")


DIFFICULTY_SHORT = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}

#: Longest platform name kept; anything longer is not a display name.
PLATFORM_MAX = 40


def parse_platform(value: Any) -> str | None:
    """The API's ``oaPlatform``: the assessment platform a report names
    (``HackerRank``, ``CodeSignal``, ...). Tolerant on purpose: the field is
    newer than this repository, so a catalog that does not carry it yet (or
    carries ``null``, or anything that is not a short string) reads as unknown
    and the Platform column stays empty. Never guessed from the company."""
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    return text if 0 < len(text) <= PLATFORM_MAX else None


@dataclass(frozen=True)
class Report:
    """The most recent report that one company asked a question in one round."""

    key: str                          # folder name
    name: str                         # display name
    round: str | None                 # one of ROUNDS; None: the report names none
    seen: date | None
    month_only: bool


@dataclass(frozen=True)
class Question:
    slug: str
    title: str
    url: str
    format: str                       # a key of FORMATS
    difficulty: str | None
    companies: tuple[str, ...]        # display names of every company that asked it, in any round
    company_keys: tuple[str, ...]     # folder names, same order
    reports: tuple[Report, ...]       # who asked it in which round, newest first
    is_oa: bool
    levels: tuple[str, ...]
    roles: tuple[str, ...]
    role_titles: tuple[str, ...]
    platform: str | None              # the OA platform a report names, or None
    seen: date | None                 # the most recent OA report we know of
    seen_month_only: bool

    @property
    def oa(self) -> tuple[Report, ...]:
        """One report per company that asked it in an online assessment."""
        return tuple(r for r in self.reports if r.round == OA_ROUND)


@dataclass(frozen=True)
class Catalog:
    questions: tuple[Question, ...]
    labels: dict[str, str]            # company slug -> display name, from the API
    attributed: bool                  # the catalog says which company asked in which round


def recency(seen: date | None, month_only: bool) -> tuple:
    """Sorts later months higher and, within a month, a known day above none."""
    return () if seen is None else (seen.year, seen.month, not month_only, seen.day)


def parse_reports(row: dict[str, Any], labels: dict[str, str]) -> tuple[Report, ...]:
    """The API's ``companyReports``: one entry per company and round. Two
    spellings of one employer share a folder and keep the newer date."""
    found: dict[tuple[str, str | None], Report] = {}
    for entry in row.get("companyReports") or []:
        raw = entry.get("company")
        key = company_key(raw, labels) if raw else ""
        if not key:
            continue
        round_ = entry.get("round") if entry.get("round") in ROUNDS else None
        report = Report(key, display_name(key, company_label(raw, labels)), round_, *parse_sighting(entry.get("lastReported")))
        known = found.get((key, round_))
        if known is None or recency(report.seen, report.month_only) > recency(known.seen, known.month_only):
            found[key, round_] = report
    return tuple(sorted(found.values(), key=lambda r: recency(r.seen, r.month_only), reverse=True))


#: The catalog says who asked what where once this share of its reported
#: assessment questions does. Below it the field is still being filled in, or
#: half of the pages come from a cache older than it, and going by it would drop
#: rows that are there.
ATTRIBUTED_MIN = 0.9


def is_attributed(rows: list[dict[str, Any]]) -> bool:
    reported = [r for r in rows if OA_ROUND in (r.get("rounds") or []) and r.get("roundsSource") != "derived"]
    return bool(reported) and sum(bool(r.get("companyReports")) for r in reported) >= ATTRIBUTED_MIN * len(reported)


def load(snapshot: dict[str, Any]) -> Catalog:
    rows = snapshot["questions"]
    batch = batch_days(rows)
    # Newer than this repository: a catalog without the field still renders, from
    # the rounds, companies and month of the question as a whole.
    attributed = is_attributed(rows)
    labels: dict[str, str] = {}
    for row in snapshot.get("companies", []):
        slug, name = row.get("slug"), row.get("name")
        # The API's names are title-cased slugs where the site has no label
        # ("Ebay"); a casing this repository knows better wins.
        if slug and name and slug.lower() not in COMPANY_LABELS:
            labels[slug] = name

    questions = []
    for row in rows:
        # Two spellings of one employer share a folder; keep the first.
        companies: list[tuple[str, str]] = []
        for raw in row.get("companies") or []:
            if not raw:
                continue
            key = company_key(raw, labels)
            if key and key not in {k for k, _ in companies}:
                companies.append((key, display_name(key, company_label(raw, labels))))
        reports = parse_reports(row, labels) if attributed else ()
        if reports or (attributed and row.get("roundsSource") == "derived"):
            # A round the catalog inferred is not a report of an assessment.
            newest = next((r for r in reports if r.round == OA_ROUND), None)
            is_oa = newest is not None
            seen, month_only = (newest.seen, newest.month_only) if newest else (None, False)
        else:
            is_oa = OA_ROUND in (row.get("rounds") or [])
            seen = last_month(row, batch)
            month_only = seen is not None
            reports = tuple(Report(key, name, OA_ROUND, seen, month_only) for key, name in companies) if is_oa else ()
        questions.append(
            Question(
                slug=row["slug"],
                title=" ".join(str(row["title"]).split()),
                url=row["url"],
                format=parse_format(row),
                difficulty=row.get("difficulty"),
                companies=tuple(name for _, name in companies),
                company_keys=tuple(key for key, _ in companies),
                reports=reports,
                is_oa=is_oa,
                levels=tuple(level for level in LEVELS if level in (row.get("seniority") or [])),
                roles=tuple(row.get("roles") or []),
                role_titles=tuple(row.get("roleTitles") or []),
                platform=parse_platform(row.get("oaPlatform")),
                seen=seen,
                seen_month_only=month_only,
            )
        )

    return Catalog(questions=tuple(sorted(questions, key=lambda q: q.slug)), labels=labels, attributed=attributed)


def is_future(q: Question, today: date) -> bool:
    return q.seen is not None and q.seen > today


def newest_first(questions, today: date) -> list[Question]:
    """Total order: dated rows newest first, then future-dated (a typo upstream),
    then undated, so no row can swap places between two runs."""

    def key(q: Question):
        if q.seen is None:
            bucket, ordinal = 2, 0
        elif q.seen > today:
            bucket, ordinal = 1, 0
        else:
            bucket, ordinal = 0, -q.seen.toordinal()
        return (bucket, ordinal, q.seen_month_only, q.title.lower(), q.slug)

    return sorted(questions, key=key)


def last_reported(q: Question, today: date) -> str:
    """The most recent report as ``YYYY-MM-DD``, as ``YYYY-MM`` when only its
    month is known, or ``""``. A date in the future is a typo upstream and is
    shown as unknown rather than repeated."""
    if q.seen is None or q.seen > today:
        return ""
    return q.seen.isoformat()[: 7 if q.seen_month_only else 10]


#: ``(days, mark)``: how recent a report has to be for its row to carry a mark.
FRESH = ((14, "🔥"), (45, "🆕"))


def fresh_mark(q: Question, today: date) -> str:
    """The mark of a recent report, or ``""``. A month without a day counts from
    its first day, so a mark never claims more than the report says."""
    if q.seen is None or q.seen > today:
        return ""
    age = (today - q.seen).days
    return next((mark for days, mark in FRESH if age <= days), "")


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def readable_date(iso: str) -> str:
    """``2026-12-19`` as ``Dec 19, 2026``, ``2026-12`` as ``Dec 2026``."""
    if not iso:
        return ""
    year, month, *day = iso.split("-")
    return f"{MONTHS[int(month) - 1]} {f'{int(day[0])}, ' if day else ''}{year}"
