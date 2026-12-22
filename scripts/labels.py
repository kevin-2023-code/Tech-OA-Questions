#!/usr/bin/env python3
"""Display names and URL slugs for companies, formats and difficulties.

The company half is a transcription of the site's own ``formatCompany`` /
``companySlug`` (``web/lib/labels.ts`` in the app repository), and it is a
transcription rather than an import because this repository has no TypeScript
toolchain and must be able to render offline from a fixture.

A transcription drifts, so it is a FALLBACK and not the source: ``company_label``
prefers the name the API itself returned for a slug (see
``catalog.fetch_company_labels``) and only reaches the rules below for a company
the API's single, capped page did not cover. The rules exist so the long tail
reads as "Capital One" rather than "Capitalone", not so this file can be the
authority on what a company is called.

``company_key`` is deliberately the same derivation the site uses for
``/problems/company/<slug>``, which means the file this repository generates for
a company and the page it links to are addressed by the same string. Two
spellings of one employer collapse onto one page here exactly as they do there.
"""

from __future__ import annotations

import re

# Tokens that stay uppercase when title-casing a slug we have no label for.
# Kept equal to the `ACRONYMS` set in the job lists' `lib/companies.mjs`: the
# two tables only agree about an employer's name while they agree about this.
# Casing never moves a slug, so an entry here is safe in a way a word break is
# not — see the note on COMPANY_LABELS below.
ACRONYMS = frozenset(
    {
        "ai", "ml", "ui", "ux", "ios", "qa", "sre", "api", "sde", "swe",
        "llm", "nlp", "hr", "it", "pm", "tpm", "em", "hp", "ibm", "kla",
        "amd", "nxp", "gm", "ge", "bmw", "sap", "usa", "uk",
    }
)

# Slugs whose real casing or word breaks title-casing cannot recover.
COMPANY_LABELS: dict[str, str] = {
    # Casing-only corrections this repository carries ahead of the sister
    # repositories: none of them moves a company's slug.
    "imc": "IMC",
    "drw": "DRW",
    "sig": "SIG",
    "cvs-health": "CVS Health",
    "stubhub": "StubHub",
    "ziphq": "ZipHQ",
    "openai": "OpenAI",
    "xai": "xAI",
    "x-ai": "xAI",
    "deepmind": "DeepMind",
    "ibm": "IBM",
    "aws": "AWS",
    "sap": "SAP",
    "nvidia": "NVIDIA",
    "tiktok": "TikTok",
    "bytedance": "ByteDance",
    "linkedin": "LinkedIn",
    "github": "GitHub",
    "gitlab": "GitLab",
    "paypal": "PayPal",
    "youtube": "YouTube",
    "doordash": "DoorDash",
    "capitalone": "Capital One",
    "goldmansachs": "Goldman Sachs",
    "jpmorgan": "JPMorgan",
    "twosigma": "Two Sigma",
    "akunacapital": "Akuna Capital",
    "walmartlabs": "Walmart Labs",
    "sofi": "SoFi",
    "scale.ai": "Scale AI",
    "scaleai": "Scale AI",
    # Casing only, below this line. An entry that inserts a SPACE changes the
    # slug (`capitalone` → `Capital One` → `capital-one`), and the slug is the
    # address of the company's page on the site — so a word break invented here
    # rather than transcribed from the site publishes a link to a page that does
    # not exist. Casing cannot do that: the slug lowercases either way. The
    # sibling job lists carry the same entries in `lib/companies.mjs`; an
    # employer that reads "Mongodb" on one list and "MongoDB" on the other is
    # the drift this closes.
    "mongodb": "MongoDB",
    "ebay": "eBay",
    "hubspot": "HubSpot",
    "geico": "GEICO",
    "okx": "OKX",
    "weride": "WeRide",
    "stackadapt": "StackAdapt",
    "crowdstrike": "CrowdStrike",
    "servicenow": "ServiceNow",
    "hashicorp": "HashiCorp",
    "digitalocean": "DigitalOcean",
    "coreweave": "CoreWeave",
    "pagerduty": "PagerDuty",
    "applovin": "AppLovin",
    "circleci": "CircleCI",
    "clickup": "ClickUp",
    "sonarsource": "SonarSource",
    "squarespace": "Squarespace",
    "elevenlabs": "ElevenLabs",
    "spacex": "SpaceX",
    "abbvie": "AbbVie",
    "epam": "EPAM",
    "pwc": "PwC",
    "kpmg": "KPMG",
    "wsp": "WSP",
    "hpe": "HPE",
    "kla": "KLA",
    "amd": "AMD",
    # Not casing: the sibling lists derive `field-ai` for this one, and a
    # registry entry is only ever found under one key.
    "fieldai": "Field AI",
    "chicagotrading": "Chicago Trading",

    # Transcribed from the site's web/lib/labels.ts (2026-11-26): the API names
    # only its 50 busiest companies, so every other employer is labelled here.
    "c3.ai": "C3 AI",
    "c3-ai": "C3 AI",
    "onemain-financial": "OneMain Financial",
    "u-s-bank": "U.S. Bank",
    "t-mobile": "T-Mobile",
    "monday-com": "monday.com",
    "booking-com": "Booking.com",
    "housing-com": "Housing.com",
    "adp": "ADP",
    "aqr": "AQR",
    "bnsf": "BNSF",
    "cibc": "CIBC",
    "wex": "WEX",
    "buildops": "BuildOps",
    "cargurus": "CarGurus",
    "datologyai": "DatologyAI",
    "docusign": "DocuSign",
    "doubleverify": "DoubleVerify",
    "eliseai": "EliseAI",
    "falconx": "FalconX",
    "floqast": "FloQast",
    "furtherai": "FurtherAI",
    "gofundme": "GoFundMe",
    "hellofresh": "HelloFresh",
    "indmoney": "INDmoney",
    "mathworks": "MathWorks",
    "pharmeasy": "PharmEasy",
    "phonepe": "PhonePe",
    "playstation": "PlayStation",
    "plusai": "PlusAI",
    "uipath": "UiPath",
    "vmware": "VMware",
    "wisdomai": "WisdomAI",
    "ziprecruiter": "ZipRecruiter",
    "otter-ai": "Otter.ai",
    "axq-capital": "AXQ Capital",
    "pdt-partners": "PDT Partners",
    "stanley-black-and-decker": "Stanley Black & Decker",
    "x-twitter": "X (Twitter)",
    "aiprise": "AiPrise",
    "cred": "CRED",
    "inpost": "InPost",
    "iqm": "IQM",
    "ninjatrader": "NinjaTrader",
    "onepay": "OnePay",
    "rapidsos": "RapidSOS",
    "socialpilot": "SocialPilot",
    "taskrabbit": "TaskRabbit",
    # 2026-11-26: these five move the company folder too (atandt -> at-and-t ...),
    # matching the site, whose old company URLs redirect to the new slug.
    "atandt": "AT&T",
    "deshaw": "D. E. Shaw",
    "generalmotors": "General Motors",
    "sigmacomputing": "Sigma Computing",
    "tradedesk": "The Trade Desk",
    # Two spellings of one employer, filed under the one its page uses.
    "at-t": "AT&T",
    "purestorage": "Pure Storage",
}

#: Names for the pages only, by folder name. Unlike COMPANY_LABELS these never
#: take part in :func:`company_key`, so an entry may add a space or an ampersand
#: without moving a company's folder or its page on the site.
DISPLAY_NAMES: dict[str, str] = {
    "alarm-com": "Alarm.com",
    "auxoai": "AuxoAI",
    "bamtech-media": "BAMTECH Media",
    "bank-of-america": "Bank of America",
    "bitgo": "BitGo",
    "blackrock": "BlackRock",
    "bnp-paribas": "BNP Paribas",
    "bny-mellon": "BNY Mellon",
    "dtcc": "DTCC",
    "evenup": "EvenUp",
    "factset": "FactSet",
    "fleetworks": "FleetWorks",
    "flextrade": "FlexTrade",
    "getmyparking": "GetMyParking",
    "godaddy": "GoDaddy",
    "goodscore": "GoodScore",
    "goto": "GoTo",
    "greyorange": "GreyOrange",
    "hackerearth": "HackerEarth",
    "hackerrank": "HackerRank",
    "honda-r-d": "Honda R&D",
    "hsbc": "HSBC",
    "hyperverge": "HyperVerge",
    "idfc-first-bank": "IDFC First Bank",
    "inmobi": "InMobi",
    "ixl-learning": "IXL Learning",
    "jumptrading": "Jump Trading",
    "lseg": "LSEG",
    "mckinsey": "McKinsey",
    "mckinsey-company": "McKinsey",
    "multicoreware": "MulticoreWare",
    "mygate": "MyGate",
    "natwest": "NatWest",
    "paypay": "PayPay",
    "peoplestrong": "PeopleStrong",
    "qrt": "QRT",
    "ro-co": "Ro",
    "squadstack-ai": "SquadStack.ai",
    "tabapay": "TabaPay",
    "tcs": "TCS",
    "ukg": "UKG",
    "wework": "WeWork",
    "zomato-eternal": "Zomato (Eternal)",
    "zopsmart": "ZopSmart",
}

# Practice formats, in the order every navigation block prints them. The order is
# the catalog's own shelf order rather than a count ranking, so the nav does not
# reshuffle itself between syncs as counts move past each other.
FORMAT_ORDER: tuple[str, ...] = ("algorithm", "sql", "system-design", "low-level-design", "ai-coding")

FORMAT_LABELS: dict[str, str] = {
    "algorithm": "Algorithm",
    "sql": "SQL",
    "system-design": "System Design",
    "low-level-design": "Low-Level Design",
    "ai-coding": "AI Coding",
}

#: The formats a submission is JUDGED on, as opposed to opened in. Algorithm and
#: low-level design run on the external judge and SQL on an in-process Postgres;
#: system design opens a whiteboard and AI coding opens a sandbox where a run's
#: exit code is a diagnostic, never a verdict. The distinction is the site's own
#: and is the reason no page here may promise "a server-judged verdict" over a
#: bank in which 377 of 2,315 questions have no verdict to give.
JUDGED_FORMATS: frozenset[str] = frozenset({"algorithm", "low-level-design", "sql"})

DIFFICULTY_ORDER: tuple[str, ...] = ("easy", "medium", "hard")
DIFFICULTY_LABELS: dict[str, str] = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}


def slugify(label: str) -> str:
    slug = label.lower().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", "-", slug).strip("-")


def titleize(value: str) -> str:
    parts = [part for part in re.split(r"[-_\s]+", value) if part]
    return " ".join(part.upper() if part in ACRONYMS else part[:1].upper() + part[1:] for part in parts)


def company_label(company: str, api_labels: dict[str, str] | None = None) -> str:
    """The display name for a stored company value.

    Free text the catalog stores as authored (anything with a space or a capital)
    is left exactly as written — the same rule the site applies, and the reason
    "Susquehanna International Group" does not come back mangled.
    """
    raw = company.strip()
    if not raw:
        return ""
    if api_labels:
        exact = api_labels.get(raw) or api_labels.get(raw.lower())
        if exact:
            return exact
    key = raw.lower()
    if key in COMPANY_LABELS:
        return COMPANY_LABELS[key]
    if any(character.isupper() for character in raw) or " " in raw:
        return raw
    return titleize(key)


def company_key(company: str, api_labels: dict[str, str] | None = None) -> str:
    """The slug a company's page is filed under — the site's own derivation."""
    return slugify(company_label(company, api_labels))


def display_name(key: str, label: str) -> str:
    """What the pages call the company filed under ``key``."""
    return DISPLAY_NAMES.get(key, label)


def format_label(question_type: str) -> str:
    return FORMAT_LABELS.get(question_type, titleize(question_type))


def difficulty_label(difficulty: str | None) -> str | None:
    if not difficulty:
        return None
    return DIFFICULTY_LABELS.get(difficulty, titleize(difficulty))
