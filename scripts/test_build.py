#!/usr/bin/env python3
"""The renderers, end to end, from a small fixture: no network, no clock."""

from __future__ import annotations

import copy
import csv
import io
import json
import re
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import api  # noqa: E402
import build  # noqa: E402
import model  # noqa: E402
import sync  # noqa: E402

TODAY = date(2026, 10, 11)


def q(slug, companies, *, seniority=(), roles=("Software",), titles=("Software Engineer",), rounds=("oa",),
      reported=None, last=None, tier="insider", type_="algorithm", difficulty="medium", **extra):
    row = {
        "slug": slug,
        "number": 1,
        "title": slug.replace("-", " ").title(),
        "type": type_,
        "typeLabel": type_,
        "difficulty": difficulty,
        "company": companies[0] if companies else None,
        "companies": list(companies),
        "topics": [],
        "tags": [],
        "rounds": list(rounds),
        "roundsSource": "reported",
        "roles": list(roles),
        "roleTitles": list(titles),
        "seniority": list(seniority),
        "reported": reported,
        "lastReported": last,
        "hasSolution": True,
        "accessTier": tier,
        "url": f"https://trueinterview.io/questions/{slug}",
        "addedAt": "2026-07-01T00:00:00+00:00",
    }
    row.update(extra)
    newest = last if last and last > (reported or "")[:7] else reported
    row.setdefault("companyReports", [report(company, round_, newest) for company in companies for round_ in rounds])
    return row


def report(company, round_, last):
    return {"company": company, "round": round_, "lastReported": last}


def without_reports(snap):
    """The same catalog as the API served it before it had ``companyReports``."""
    for row in snap["questions"]:
        row.pop("companyReports", None)
    return snap


def snapshot():
    return {
        "questions": [
            # OA rows.
            q("order-book", ["citadel"], seniority=["senior"], roles=["Quantitative Finance"], titles=[], reported="2026-10-01", difficulty="hard",
              oaPlatform="HackerRank"),
            q("dice-game", ["citadel"], seniority=["junior"], roles=["Quantitative Finance"], titles=[], reported="2026-07-02"),
            q("lru-cache", ["amazon", "microsoft"], seniority=["new-grad", "junior"], reported="2026-05-05", last="2026-09"),
            q("sql-funnel", ["amazon"], seniority=["senior"], roles=["Data & AI"], titles=["Data Scientist"], type_="sql", last="2026-08"),
            q("tell-me-why", ["amazon"], type_="blog", typeLabel="Behavioral Stories", difficulty=None, reported="2026-06-10"),
            q("rate-limiter", ["stripe"], seniority=["senior"], reported="2126-02-23"),  # a typo upstream
            q("undated", ["stripe"], seniority=["senior"]),
            q("pipe|title [x]", ["acme-widgets"], reported="2026-09-01", contentMd="SECRET STATEMENT", solution="SECRET SOLUTION"),
            q("mixed-rounds", ["openai"], rounds=["oa", "onsite"], reported="2026-10-05"),
            q("no-company", [], reported="2026-04-01"),
            # Not OA: belongs to the sibling repository.
            q("news-feed", ["meta"], seniority=["senior"], rounds=["onsite"], type_="system-design", reported="2026-09-30"),
            q("kv-cache", ["openai"], seniority=["senior"], rounds=["phone-screen"], reported="2026-10-06"),
            q("take-home", ["netflix"], rounds=["take-home"], reported="2026-10-02"),
            q("no-round", ["google"], rounds=[], reported="2026-10-03"),
        ],
        "companies": [{"name": "OpenAI", "slug": "openai", "questionCount": 2, "url": "https://trueinterview.io/problems/company/openai"}],
    }


def render(snap=None, today=TODAY):
    return build.build(model.load(snap or snapshot()), today)


def table(text):
    """The rows of a page's table, header first, as lists of cells."""
    return [[cell.strip() for cell in line.strip("|").split(" | ")] for line in text.splitlines() if line.startswith("| ") and ":--" not in line]


def many(n, **kwargs):
    """A catalog with ``n`` OA questions, for the pages that need several."""
    snap = snapshot()
    snap["questions"] = [q(f"question-{i:05d}", ["amazon"], reported=f"2026-{1 + i % 9:02d}-{1 + i % 28:02d}", **kwargs) for i in range(n)]
    return snap


def rows_of(text):
    return list(csv.reader(io.StringIO(text)))


class OnlyOA(unittest.TestCase):
    def test_a_company_with_no_oa_question_gets_no_folder(self):
        files = render()
        folders = {path.split("/")[1] for path in files if path.startswith("companies/")}
        self.assertEqual(folders, {"acme-widgets", "amazon", "citadel", "microsoft", "openai", "stripe"})

    def test_other_rounds_reach_no_file(self):
        for path, text in render().items():
            for title in ("News Feed", "Kv Cache", "Take Home", "No Round"):
                self.assertNotIn(title, text, path)

    def test_a_question_with_oa_among_its_rounds_is_listed(self):
        self.assertIn("Mixed Rounds", render()["companies/openai/README.md"])

    def test_a_question_at_two_companies_is_listed_under_each(self):
        files = render()
        self.assertIn("Lru Cache", files["companies/amazon/README.md"])
        self.assertIn("Lru Cache", files["companies/microsoft/oa.csv"])

    def test_every_folder_has_exactly_the_two_files(self):
        names = sorted(path.split("/", 2)[2] for path in render() if path.startswith("companies/amazon/"))
        self.assertEqual(names, ["README.md", "oa.csv"])

    def test_company_folders_keep_their_address(self):
        # Search engines send readers to these pages: the path must not move.
        for path in render():
            if path.startswith("companies/"):
                self.assertRegex(path, r"^companies/[a-z0-9-]+/(README\.md|oa\.csv)$")

    def test_a_folder_that_moved_leaves_a_page_that_says_where(self):
        snap = snapshot()
        snap["questions"] = [q("shared", ["jumptrading"], reported="2026-10-01")]
        files = render(snap)
        self.assertEqual({path for path in files if path.startswith("companies/")},
                         {"companies/jump-trading/README.md", "companies/jump-trading/oa.csv", "companies/jumptrading/README.md"})
        self.assertIn("[companies/jump-trading](../jump-trading/README.md)", files["companies/jumptrading/README.md"])
        self.assertIn("from 1 companies", files["README.md"])
        self.assertEqual(sync.broken_links(files), [])


class CompanyFiles(unittest.TestCase):
    def test_csv_columns(self):
        rows = rows_of(render()["companies/citadel/oa.csv"])
        self.assertEqual(rows[0], ["Title", "Format", "Platform", "Difficulty", "Level", "Role", "Last Reported", "Link"])
        self.assertEqual(rows[1], ["Order Book", "Coding", "HackerRank", "Hard", "Senior", "Quantitative Finance", "2026-10-01", "https://trueinterview.io/questions/order-book"])

    def test_a_cell_that_starts_like_a_formula_is_text(self):
        self.assertEqual(rows_of(build.to_csv(("Title",), [['=HYPERLINK("https://example.com")'], ["+1"], ["Two Sum"], [""]])),
                         [["Title"], ['\'=HYPERLINK("https://example.com")'], ["'+1"], ["Two Sum"], [""]])

    def test_newest_first_in_table_and_csv(self):
        files = render()
        titles = [row[0] for row in rows_of(files["companies/amazon/oa.csv"])[1:]]
        self.assertEqual(titles, ["Lru Cache", "Sql Funnel", "Tell Me Why"])
        page = files["companies/amazon/README.md"]
        self.assertLess(page.index("Lru Cache"), page.index("Sql Funnel"))
        self.assertLess(page.index("Sql Funnel"), page.index("Tell Me Why"))

    def test_a_later_report_month_wins_over_the_first_report(self):
        rows = rows_of(render()["companies/amazon/oa.csv"])
        self.assertEqual(rows[1][6], "2026-09")

    def test_levels_render_in_ladder_order(self):
        rows = rows_of(render()["companies/amazon/oa.csv"])
        self.assertEqual(rows[1][4], "New grad; Mid")

    def test_role_is_the_title_or_else_the_group_never_invented(self):
        files = render()
        self.assertEqual(rows_of(files["companies/amazon/oa.csv"])[2][5], "Data Scientist")
        self.assertEqual(rows_of(files["companies/citadel/oa.csv"])[1][5], "Quantitative Finance")
        snap = snapshot()
        snap["questions"] = [q("bare", ["acme"], roles=[], titles=[])]
        self.assertEqual(rows_of(render(snap)["companies/acme/oa.csv"])[1][4:7], ["", "", ""])

    def test_missing_values_stay_empty(self):
        row = next(r for r in rows_of(render()["companies/amazon/oa.csv"]) if r[0] == "Tell Me Why")
        self.assertEqual(row[1:5], ["Behavioral", "", "", ""])
        self.assertIn("| Jun 10, 2026 | Behavioral | - | - |", render()["companies/amazon/README.md"])

    def test_columns_nobody_fills_are_left_out(self):
        head = table(render()["companies/amazon/README.md"])[0]
        self.assertEqual(head, ["OA question", "Last reported", "Format", "Difficulty", "Level", "Role", "Also reported at"])
        head = table(render()["companies/citadel/README.md"])[0]
        self.assertEqual(head, ["OA question", "Last reported", "Format", "Difficulty", "Level", "Role", "Platform"])

    def test_the_other_companies_are_named_and_linked(self):
        self.assertIn("| [Microsoft](../microsoft/README.md) |", render()["companies/amazon/README.md"])
        self.assertIn("| [Amazon](../amazon/README.md) |", render()["companies/microsoft/README.md"])

    def test_the_title_carries_the_year_of_a_recent_report_only(self):
        self.assertIn("# Citadel OA Questions (2026)\n", render()["companies/citadel/README.md"])
        self.assertIn("# Stripe OA Questions\n", render()["companies/stripe/README.md"])
        self.assertIn("# Citadel OA Questions\n", render(today=date(2029, 1, 1))["companies/citadel/README.md"])

    def test_future_and_undated_rows_sort_last_and_carry_no_date(self):
        rows = rows_of(render()["companies/stripe/oa.csv"])[1:]
        self.assertEqual([r[0] for r in rows], ["Rate Limiter", "Undated"])
        self.assertEqual([r[6] for r in rows], ["", ""])

    def test_table_cells_are_escaped(self):
        page = render()["companies/acme-widgets/README.md"]
        self.assertIn("[Pipe\\|Title \\[X\\]](https://trueinterview.io/questions/pipe|title [x]?utm_source=github&utm_medium=repo&utm_campaign=tech-oa-questions)", page)

    def test_page_names_the_company_and_the_count(self):
        page = render()["companies/citadel/README.md"]
        self.assertIn("2 online assessment questions reported at Citadel", page)
        self.assertIn("1 online assessment question reported at OpenAI", render()["companies/openai/README.md"])


class Readme(unittest.TestCase):
    def test_snapshot_line_is_dated_and_counts_oa_only(self):
        self.assertIn("**10 OA questions from 6 companies. Updated Oct 11, 2026.**", render()["README.md"])

    def test_one_row_per_question_newest_first(self):
        rows = table(render()["README.md"])
        self.assertEqual(rows[0], ["Company", "OA question", "Last reported", "Format", "Level"])
        self.assertEqual(len(rows) - 1, 10)
        self.assertEqual([row[2] for row in rows[1:]],
                         ["🔥 Oct 5, 2026", "🔥 Oct 1, 2026", "🆕 Sep 1, 2026", "🆕 Sep 2026", "Aug 2026", "Jul 2, 2026", "Jun 10, 2026", "Apr 2026", "-", "-"])

    def test_a_question_at_several_companies_is_one_row_naming_them_all(self):
        rows = [row for row in table(render()["README.md"]) if "Lru Cache" in row[1]]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "[Amazon](companies/amazon/README.md), [Microsoft](companies/microsoft/README.md)")

    def test_a_long_company_list_is_folded_not_cut(self):
        names = [f"maker-{n:02d}" for n in range(build.COMPANIES_SHOWN + 4)]
        snap = snapshot()
        snap["questions"] = [q("classic", names), q("edge", names[: build.COMPANIES_SHOWN + 1])]
        rows = {row[1].split("]")[0]: row[0] for row in table(render(snap)["README.md"])[1:]}
        self.assertIn("<details><summary>+4 more</summary>", rows["[Classic"])
        self.assertEqual(rows["[Classic"].count("companies/maker-"), len(names))
        self.assertNotIn("<details>", rows["[Edge"])   # folding a single name saves nothing

    def test_a_question_with_no_company_keeps_its_row(self):
        self.assertEqual(next(row[0] for row in table(render()["README.md"]) if "No Company" in row[1]), "-")

    def test_every_company_is_linked_with_its_count_from_a_to_z(self):
        readme = render()["README.md"]
        listed = readme[readme.index("<details>") : readme.index("</details>")]
        self.assertIn("All 6 companies, A to Z", listed)
        self.assertEqual(re.findall(r"\[([^\]]+)\]\(companies/[a-z0-9-]+/README\.md\) (\d+)", listed),
                         [("Acme Widgets", "1"), ("Amazon", "3"), ("Citadel", "2"), ("Microsoft", "1"), ("OpenAI", "1"), ("Stripe", "2")])

    def test_navigation_counts_match_the_pages_they_open(self):
        files = render()
        nav = [line for line in files["README.md"].splitlines() if line.startswith(("**Company:**", "**Format:**", "**Level:**"))]
        self.assertEqual(len(nav), 3)
        for path, count in re.findall(r"\]\(([^)]+)\) (\d+)", " ".join(nav)):
            self.assertEqual(len(table(files[path])) - 1, int(count), path)

    def test_plain(self):
        readme = render()["README.md"]
        for banned in ("hourly", "every hour", "![", ".svg"):
            self.assertNotIn(banned, readme)
        self.assertTrue(all(ord(ch) < 0x2000 or ch in "–→←🔥🆕" for ch in readme), "no emoji but the two marks")

    def test_sibling_is_linked_once_and_the_site_only_from_questions(self):
        readme = render()["README.md"]
        self.assertEqual(readme.count(build.SISTER), 1)
        self.assertEqual(set(re.findall(r"trueinterview\.io/([a-z]+)/", readme)), {"questions"})

    def test_the_season_rolls_over_in_july(self):
        self.assertEqual(build.season(date(2026, 12, 22)), "2026–2027")
        self.assertEqual(build.season(date(2027, 6, 30)), "2026–2027")
        self.assertEqual(build.season(date(2027, 7, 1)), "2027–2028")


class Dates(unittest.TestCase):
    """The day when the day is known, the month when only the month is, else nothing."""

    def shown(self, last):
        snap = snapshot()
        snap["questions"] = [q("subject", ["acme"], companyReports=[report("acme", "oa", last)])]
        return rows_of(render(snap)["companies/acme/oa.csv"])[1][6]

    def test_a_day_stays_a_day_and_a_month_a_month(self):
        self.assertEqual(self.shown("2026-10-01"), "2026-10-01")
        self.assertEqual(self.shown("2026-10"), "2026-10")
        for unknown in (None, "", "2026", "soon", "2026-13", "2126-02-23"):
            self.assertEqual(self.shown(unknown), "", unknown)

    def test_the_readable_form(self):
        self.assertEqual(model.readable_date("2026-10-01"), "Oct 1, 2026")
        self.assertEqual(model.readable_date("2026-10"), "Oct 2026")
        self.assertEqual(model.readable_date(""), "")


class FreshMarks(unittest.TestCase):
    """🔥 for the last 14 days, 🆕 for the last 45, on every page and in no data file."""

    def render(self, *dates):
        snap = snapshot()
        snap["questions"] = [q(f"asked-{i}", ["acme"], companyReports=[report("acme", "oa", last)]) for i, last in enumerate(dates)]
        return render(snap)

    def test_the_edges_of_both_windows(self):
        files = self.render("2026-10-11", "2026-09-27", "2026-09-26", "2026-08-27", "2026-08-26", None)
        marks = ["".join(re.findall("🔥|🆕", row[2])) for row in table(files["README.md"])[1:]]
        self.assertEqual(marks, ["🔥", "🔥", "🆕", "🆕", "", ""])
        for page in ("README.md", "companies/acme/README.md", "formats/coding.md"):
            self.assertIn("\n🔥 last 14 days: 2 · 🆕 last 45 days: 4\n", files[page])
        self.assertNotRegex(files["companies/acme/oa.csv"] + files["data/questions.csv"] + files["data/questions.jsonl"], "🔥|🆕")

    def test_a_month_counts_from_its_first_day(self):
        # October 11: all of October is inside 14 days and all of September inside 45, August is not.
        rows = table(self.render("2026-10", "2026-09", "2026-08")["README.md"])[1:]
        self.assertEqual([row[2] for row in rows], ["🔥 Oct 2026", "🆕 Sep 2026", "Aug 2026"])

    def test_companies_with_a_fresh_report_are_named_busiest_first(self):
        snap = snapshot()
        snap["questions"] = [q(f"n-{i}", [c], companyReports=[report(c, "oa", last)]) for i, (c, last) in enumerate(
            [("acme", "2026-10-09"), ("stripe", "2026-10-08"), ("stripe", "2026-10-01"), ("citadel", "2026-08-01")])]
        text = render(snap)["README.md"]
        self.assertIn("**🔥 Last 14 days:** [Stripe](companies/stripe/README.md) 2 · [Acme](companies/acme/README.md) 1\n", text)

    def test_every_page_with_a_mark_explains_it(self):
        files = self.render(*["2026-10-01"] * 3000, *["2026-01-05"] * 3000)
        for first, rest in (("README.md", "questions/page-"), ("formats/coding.md", "formats/coding-"), ("companies/acme/README.md", "companies/acme/page-")):
            pages = [first, *sorted(p for p in files if p.startswith(rest))]
            marked = ["🔥" in "\n".join(line for line in files[p].split("\n") if line.startswith("| ")) for p in pages]
            self.assertGreater(marked.count(True), 1, first)
            self.assertIn(False, marked, first)
            self.assertEqual([files[p].count("\n🔥 last 14 days: 3,000\n") for p in pages], [int(m) for m in marked], first)

    def test_nothing_recent_means_no_legend_and_no_line(self):
        self.assertNotRegex(self.render("2026-01-05")["README.md"], "🔥|🆕|ast 14 days")


class Reports(unittest.TestCase):
    """Who asked it in which round, and when, stay together."""

    def render(self, *questions):
        snap = snapshot()
        snap["questions"] = list(questions)
        return render(snap)

    def test_a_company_counts_only_for_its_own_assessment(self):
        files = self.render(q("shared", ["bloomberg", "amazon", "meta"], companyReports=[
            report("bloomberg", "onsite", "2026-10-05"), report("amazon", "oa", "2026-10-01"), report("bloomberg", "phone-screen", "2026-09"),
            report("meta", None, None)]))
        self.assertEqual(table(files["README.md"])[1][0::2], ["[Amazon](companies/amazon/README.md)", "🔥 Oct 1, 2026", "-"])
        self.assertIn("**1 OA questions from 1 companies.", files["README.md"])
        self.assertNotIn("Bloomberg", files["README.md"] + files["data/questions.csv"])

        page = files["companies/bloomberg/README.md"]
        self.assertIn("No question has been reported from the Bloomberg online assessment yet.", page)
        self.assertIn("## Also asked at Bloomberg", page)
        self.assertEqual(table(page)[0], ["Question", "Last reported", "Round", "Format", "OA reported at"])
        self.assertEqual(table(page)[1][1:], ["Oct 5, 2026", "Phone screen, Onsite", "Coding", "[Amazon](../amazon/README.md)"])
        self.assertNotIn("companies/bloomberg/oa.csv", files)
        self.assertEqual(table(files["companies/meta/README.md"])[1][1:3], ["-", "-"])
        self.assertNotIn("Also asked", files["companies/amazon/README.md"])

    def test_each_company_keeps_its_own_date(self):
        files = self.render(q("shared", ["microsoft", "amazon"], companyReports=[
            report("microsoft", "oa", "2026-08"), report("amazon", "oa", "2026-10-01"), report("microsoft", "onsite", "2026-10-09")]))
        row = table(files["README.md"])[1]
        self.assertEqual(row[0], "[Amazon](companies/amazon/README.md), [Microsoft](companies/microsoft/README.md)")   # most recent first
        self.assertEqual(row[2], "🔥 Oct 1, 2026")
        self.assertEqual(rows_of(files["companies/microsoft/oa.csv"])[1][6], "2026-08")

    def test_the_newest_report_wins_and_a_day_beats_its_bare_month(self):
        for dates, want in ((("2026-09-05", "2026-10"), "🔥 Oct 2026"), (("2026-09", "2026-09-05"), "🆕 Sep 5, 2026"), ((None, "2026-09"), "🆕 Sep 2026")):
            files = self.render(q("shared", ["a", "b"], companyReports=[report(c, "oa", d) for c, d in zip("ab", dates)]))
            self.assertEqual(table(files["README.md"])[1][2], want)

    def test_two_spellings_of_a_company_are_one(self):
        files = self.render(q("shared", ["purestorage"], companyReports=[report("purestorage", "oa", "2026-08"), report("pure-storage", "oa", "2026-09-02")]))
        self.assertEqual(table(files["README.md"])[1][0], "[Pure Storage](companies/pure-storage/README.md)")
        self.assertEqual(rows_of(files["companies/pure-storage/oa.csv"])[1][6], "2026-09-02")

    def test_a_round_the_catalog_inferred_is_not_a_report(self):
        files = self.render(q("known", ["acme"]), q("inferred", ["acme"], roundsSource="derived", companyReports=[]))
        self.assertNotIn("Inferred", "".join(files.values()))

    def test_a_reported_round_with_no_company_on_record_keeps_its_row(self):
        files = self.render(*[q(f"known-{i}", ["other"]) for i in range(9)], q("older", ["acme"], reported="2026-06-03", companyReports=[]))
        self.assertEqual([r[6] for r in rows_of(files["companies/acme/oa.csv"])[1:]], ["2026-06"])

    def test_without_reports_of_its_own_a_question_counts_for_all_its_companies(self):
        # Known to be asked in an assessment and by both: better than no row.
        files = self.render(*[q(f"known-{i}", ["other"]) for i in range(9)], q("older", ["acme", "globex"], reported="2026-06-03", companyReports=[]))
        self.assertEqual([r[0] for key in ("acme", "globex") for r in rows_of(files[f"companies/{key}/oa.csv"])[1:]], ["Older", "Older"])

    def test_a_field_still_being_filled_in_is_not_used_yet(self):
        rows = [q("filled", ["acme"], reported="2026-10-01"), q("waiting", ["acme"], companyReports=[]),
                q("inferred", ["acme"], roundsSource="derived", companyReports=[])]
        self.assertEqual(self.render(*rows), render(without_reports({**snapshot(), "questions": copy.deepcopy(rows)})))


class WithoutReports(unittest.TestCase):
    """A catalog that does not say who asked it in which round: the question's
    own rounds, companies and month stand in, and the pages say so."""

    def shown(self, reported, last=None, extra=()):
        snap = snapshot()
        snap["questions"] = [q("subject", ["acme"], reported=reported, last=last), *extra]
        return next(r[6] for r in rows_of(render(without_reports(snap))["companies/acme/oa.csv"])[1:] if r[0] == "Subject")

    def test_a_day_is_never_claimed(self):
        self.assertEqual(self.shown("2026-10-01"), "2026-10")
        self.assertEqual(self.shown("2026-10"), "2026-10")
        self.assertEqual(self.shown("2026-05-05", "2026-09"), "2026-09")
        self.assertEqual(self.shown(None), "")

    def test_a_day_the_whole_catalog_shares_is_not_a_report(self):
        batch = [q(f"batch-{i}", ["other"], rounds=["onsite"], reported="2026-08-19") for i in range(model.BATCH_DAY_MIN)]
        self.assertEqual(self.shown("2026-08-19", "2026-08", batch), "")
        self.assertEqual(self.shown("2026-08-19", "2026-09", batch), "2026-09")   # a later report still counts
        self.assertEqual(self.shown("2026-08-19", "2026-08", batch[2:]), "2026-08")
        self.assertEqual(self.shown("2026-08-20", "2026-08", batch), "2026-08")

    def test_the_same_rows_are_listed_and_the_wording_claims_less(self):
        files, full = render(without_reports(snapshot())), render()
        self.assertEqual(set(files), set(full))
        self.assertEqual({row[1] for row in table(files["README.md"])}, {row[1] for row in table(full["README.md"])})
        self.assertIn("in its online assessment or in a later round", files["README.md"])
        self.assertIn("the month of its most recent report", files["README.md"])
        self.assertIn("2 questions reported at Citadel that are asked in online assessments", files["companies/citadel/README.md"])
        self.assertIn("1 question reported at OpenAI that is asked in online assessments", files["companies/openai/README.md"])


class Formats(unittest.TestCase):
    def test_every_kind_of_item_is_named(self):
        for type_, label, want in (
            ("algorithm", "Algorithm", "Coding"),
            ("object-oriented-programming", "Object-Oriented Programming", "OOD / LLD"),
            ("ai-coding", "AI Coding", "AI coding"),
            ("blog", "Probability & Brainteasers", "Probability"),
            ("blog", "ML & AI Fundamentals", "Machine learning"),
            ("blog", "CS Fundamentals", "CS fundamentals"),
            ("blog", "Behavioral Stories", "Behavioral"),
            ("blog", "A Label Added Next Year", "Concept"),
            ("a-type-added-next-year", None, "Concept"),
        ):
            snap = snapshot()
            snap["questions"] = [q("subject", ["acme"], type_=type_, typeLabel=label)]
            self.assertEqual(rows_of(render(snap)["companies/acme/oa.csv"])[1][1], want)

    def test_each_format_has_a_page_with_only_its_rows(self):
        files = render()
        self.assertEqual(sorted(p for p in files if p.startswith("formats/")), ["formats/behavioral.md", "formats/coding.md", "formats/sql.md"])
        self.assertEqual([row[1].split("]")[0] for row in table(files["formats/sql.md"])[1:]], ["[Sql Funnel"])

    def test_a_format_without_difficulty_drops_the_column(self):
        self.assertEqual(table(render()["formats/behavioral.md"])[0], ["Company", "OA question", "Last reported", "Level"])

    def test_level_pages_hold_every_question_of_the_level(self):
        files = render()
        self.assertEqual(sorted(p for p in files if p.startswith("levels/")), ["levels/mid.md", "levels/new-grad.md", "levels/senior.md"])
        self.assertEqual(len(table(files["levels/senior.md"])) - 1, 4)

    def test_a_platform_gets_a_page_once_enough_reports_name_it(self):
        self.assertFalse(any(p.startswith("platforms/") for p in render()))
        files = render(many(build.PLATFORM_PAGE_MIN, oaPlatform="Code Signal"))
        self.assertIn("platforms/code-signal.md", files)
        self.assertIn(f"**Platform:** [Code Signal](platforms/code-signal.md) {build.PLATFORM_PAGE_MIN}", files["README.md"])


class LongLists(unittest.TestCase):
    """A list too long for one page continues on the next, losing and repeating nothing."""

    @classmethod
    def setUpClass(cls):
        cls.files = render(many(3000))

    def test_every_page_is_within_budget_and_every_link_resolves(self):
        self.assertEqual(build.over_budget(self.files), [])
        self.assertEqual(sync.broken_links(self.files), [])

    def test_no_row_is_lost_or_repeated(self):
        for first, rest in (("README.md", "questions/page-"), ("formats/coding.md", "formats/coding-"), ("companies/amazon/README.md", "companies/amazon/page-")):
            pages = [first, *sorted(p for p in self.files if p.startswith(rest))]
            self.assertGreater(len(pages), 1, first)
            titles = [row[-4] if first.startswith("companies") else row[1] for p in pages for row in table(self.files[p])[1:]]
            self.assertEqual(len(titles), 3000, first)
            links = [url for p in pages for url in re.findall(r"/questions/(question-\d+)", self.files[p])]
            self.assertEqual(len(set(links)), 3000, first)

    def test_pages_link_each_other(self):
        self.assertIn("[Older →](questions/page-2.md)", self.files["README.md"])
        self.assertIn("[← Newer](../README.md)", self.files["questions/page-2.md"])
        self.assertIn("(../companies/amazon/README.md)", self.files["questions/page-2.md"])


class SiteLinks(unittest.TestCase):
    TAG = "utm_source=github&utm_medium=repo&utm_campaign=tech-oa-questions"

    def test_site_link_keeps_query_and_fragment(self):
        self.assertEqual(build.site_link("https://trueinterview.io/a"), f"https://trueinterview.io/a?{self.TAG}")
        self.assertEqual(build.site_link("https://x.io/a?b=1#c"), f"https://x.io/a?b=1&{self.TAG}#c")

    def test_every_site_link_in_every_page_is_tagged(self):
        for path, text in render().items():
            if not path.endswith(".md"):
                continue
            for url in re.findall(r"\]\((https://trueinterview\.io[^)]*)\)", text):
                self.assertIn(self.TAG, url, path)

    def test_company_page_opens_with_one_practice_line(self):
        lines = render()["companies/citadel/README.md"].splitlines()
        i = lines.index("# Citadel OA Questions (2026)")
        # Two Citadel questions in the fixture: below the site's hub gate, whose
        # company page is a 404, so the line links the catalog instead.
        self.assertEqual(lines[i + 2], f"[Practice OA questions on TrueInterview →](https://trueinterview.io/problems?{self.TAG})")

    def test_practice_line_links_the_company_page_only_when_it_exists(self):
        snap = snapshot()
        snap["questions"] += [q(f"citadel-extra-{n}", ["citadel"], rounds=["onsite"]) for n in range(3)]
        files = build.build(model.load(snap), TODAY)
        lines = files["companies/citadel/README.md"].splitlines()
        i = lines.index("# Citadel OA Questions (2026)")
        self.assertEqual(lines[i + 2], f"[Practice Citadel OA questions on TrueInterview →](https://trueinterview.io/problems/company/citadel?{self.TAG})")
        for path, text in files.items():
            if path.endswith(".md") and path != "companies/citadel/README.md":
                self.assertNotIn("/problems/company/", text, path)

    def test_exports_keep_the_bare_url(self):
        files = render()
        for path in ("data/questions.csv", "data/questions.jsonl", "companies/citadel/oa.csv"):
            self.assertNotIn("utm_", files[path], path)


class Data(unittest.TestCase):
    def test_csv_is_the_company_columns_plus_company(self):
        rows = rows_of(render()["data/questions.csv"])
        self.assertEqual(rows[0], ["Company", *build.COLUMNS])
        self.assertEqual(len(rows) - 1, 10)
        self.assertIn(["Amazon; Microsoft", "Lru Cache", "Coding", "", "Medium", "New grad; Mid", "Software Engineer", "2026-09",
                       "https://trueinterview.io/questions/lru-cache"], rows)

    def test_a_question_with_no_company_is_in_the_data_and_in_no_folder(self):
        files = render()
        self.assertIn("No Company", files["data/questions.csv"])
        self.assertEqual([p for p in files if p.startswith("companies/") and "No Company" in files[p]], [])

    def test_jsonl_carries_the_same_fields(self):
        lines = render()["data/questions.jsonl"].splitlines()
        self.assertEqual(len(lines), 10)
        for line in lines:
            self.assertEqual(sorted(json.loads(line)), sorted(("company", *build.FIELDS)))


class Platform(unittest.TestCase):
    def test_platform_renders_in_table_csv_and_jsonl(self):
        files = render()
        self.assertEqual(table(files["companies/citadel/README.md"])[1][-1], "HackerRank")
        row = next(r for r in rows_of(files["data/questions.csv"]) if r[1] == "Order Book")
        self.assertEqual(row[3], "HackerRank")
        line = next(json.loads(x) for x in files["data/questions.jsonl"].splitlines() if "Order Book" in x)
        self.assertEqual(line["platform"], "HackerRank")

    def test_a_catalog_without_the_field_still_renders_with_the_column_empty(self):
        # The API ships `oaPlatform` after this repository learns to read it: the
        # hourly sync must keep working on a catalog that has no such key at all.
        snap = snapshot()
        for row in snap["questions"]:
            row.pop("oaPlatform", None)
        api.check_questions(snap["questions"])
        rows = rows_of(render(snap)["companies/citadel/oa.csv"])
        self.assertEqual(rows[0][2], "Platform")
        self.assertEqual({r[2] for r in rows[1:]}, {""})

    def test_null_and_junk_values_read_as_unknown(self):
        for value in (None, "", "   ", 7, ["HackerRank"], "x" * 41):
            self.assertIsNone(model.parse_platform(value), value)
        self.assertEqual(model.parse_platform("  Code  Signal "), "Code Signal")

    def test_platform_is_escaped_in_the_table(self):
        snap = snapshot()
        snap["questions"] = [q("weird", ["acme"], oaPlatform="Hacker|Rank")]
        self.assertIn("Hacker\\|Rank", render(snap)["companies/acme/README.md"])


class Safety(unittest.TestCase):
    def test_no_body_reaches_any_file(self):
        for path, text in render().items():
            self.assertNotIn("SECRET", text, path)

    def test_refuses_a_catalog_without_a_field_the_pages_need(self):
        for field in ("rounds", "seniority", "roles"):
            snap = snapshot()
            for row in snap["questions"]:
                row.pop(field)
            with self.assertRaises(api.CatalogError):
                api.check_questions(snap["questions"])

    def test_refuses_reports_the_api_could_not_read(self):
        rows = snapshot()["questions"]
        rows[0]["companyReports"] = None
        with self.assertRaises(api.CatalogError):
            api.check_questions(rows)
        api.check_questions(without_reports(snapshot())["questions"])   # a catalog older than the field

    def test_refuses_an_empty_catalog(self):
        with self.assertRaises(api.CatalogError):
            api.check_questions([])

    def test_the_sync_reads_only_the_public_metadata_endpoints(self):
        seen = []

        def fake_get(base_url, path):
            seen.append(path.split("?")[0])
            if "questions" in path:
                return {"questions": snapshot()["questions"], "page": {"hasMore": False, "total": 14, "totalExact": True}}
            return {"companies": []}

        with mock.patch.object(api, "_get", fake_get):
            api.fetch_snapshot("https://example.invalid")
        self.assertEqual(seen, ["/api/v1/questions", "/api/v1/companies"])


class Sync(unittest.TestCase):
    """sync.main against a temporary tree: what it writes, prunes and refuses."""

    def run_sync(self, root: Path, snap, *args):
        source = root / "snapshot.json"
        source.write_text(json.dumps(snap), encoding="utf-8")
        with mock.patch.object(sync, "ROOT", root):
            return sync.main(["--catalog-file", str(source), "--today", TODAY.isoformat(), "--quiet", *args])

    def test_second_run_changes_nothing_and_orphans_are_pruned_in_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "CONTRIBUTING.md").write_text("hand-written", encoding="utf-8")
            (root / "scripts").mkdir()
            (root / "scripts" / "keep.py").write_text("x", encoding="utf-8")
            (root / "companies").mkdir()
            (root / "companies" / "old-flat-page.md").write_text("stale", encoding="utf-8")
            self.assertEqual(self.run_sync(root, snapshot()), 0)
            self.assertFalse((root / "companies" / "old-flat-page.md").exists())
            self.assertTrue((root / "companies" / "citadel" / "oa.csv").exists())
            self.assertEqual((root / "CONTRIBUTING.md").read_text(encoding="utf-8"), "hand-written")
            self.assertTrue((root / "scripts" / "keep.py").exists())
            self.assertEqual(self.run_sync(root, snapshot(), "--check"), 0)
            self.assertNotIn(b"\r\n", (root / "companies" / "citadel" / "oa.csv").read_bytes())

            # Citadel loses its OA questions: its folder goes, nothing else does.
            snap = snapshot()
            snap["questions"] = [row for row in snap["questions"] if row["companies"] != ["citadel"]]
            self.assertEqual(self.run_sync(root, snap, "--check"), 1)
            self.assertEqual(self.run_sync(root, snap), 0)
            self.assertFalse((root / "companies" / "citadel").exists())
            self.assertTrue((root / "companies" / "amazon" / "README.md").exists())

    def test_a_catalog_with_no_oa_row_writes_and_prunes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(self.run_sync(root, snapshot()), 0)
            snap = snapshot()
            snap["questions"] = [row for row in snap["questions"] if "oa" not in row["rounds"]]
            self.assertEqual(self.run_sync(root, snap), 3)
            self.assertTrue((root / "companies" / "citadel" / "oa.csv").exists())

    def test_an_unreadable_catalog_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(self.run_sync(root, {"questions": []}), 2)
            self.assertFalse((root / "README.md").exists())


class Structure(unittest.TestCase):
    def test_every_relative_link_resolves(self):
        self.assertEqual(sync.broken_links(render()), [])

    def test_a_broken_link_is_reported(self):
        files = render()
        files["README.md"] += "[x](companies/nowhere/README.md)\n"
        self.assertEqual(sync.broken_links(files), ["README.md → companies/nowhere/README.md"])

    def test_static_files_exist(self):
        for path in sync.STATIC_FILES:
            self.assertTrue((sync.ROOT / path).exists(), path)

    def test_deterministic_and_order_independent(self):
        snap = snapshot()
        shuffled = copy.deepcopy(snap)
        shuffled["questions"].reverse()
        self.assertEqual(render(snap), render(shuffled))

    def test_within_budget(self):
        self.assertEqual(build.over_budget(render()), [])

    def test_budget_is_enforced(self):
        self.assertTrue(build.over_budget({"README.md": "x" * (build.PAGE_MAX_BYTES + 1)}))
        self.assertTrue(build.over_budget({"companies/a/README.md": "x" * (build.PAGE_MAX_BYTES + 1)}))

    def test_generated_scope_covers_every_rendered_file(self):
        for path in render(many(3000)):
            self.assertIn(path if "/" not in path else path.split("/")[0], (*sync.GENERATED_FILES, *sync.GENERATED_DIRS), path)
        self.assertEqual(set(sync.GENERATED_DIRS) & {"scripts", "assets", ".github"}, set())


if __name__ == "__main__":
    unittest.main()
