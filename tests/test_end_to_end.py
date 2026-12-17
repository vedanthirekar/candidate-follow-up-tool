"""Run what the page runs, on real files, and read the Excel files back. Wording and formatting aren't checked."""
import csv
import importlib.util
import io
import random
import shutil
import time
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path

import pytest
from openpyxl import load_workbook

from stuck_report.config import DEFAULT_LIMITS, ConfigError
from stuck_report.parser import InputError
from stuck_report.web import build_outputs, default_settings, run_for_page

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE = next((ROOT / "data").glob("*.csv"))
SETTINGS = FIXTURES / "config.ini"  # the shipped defaults, so local edits to config.ini change nothing here


def page(path, as_of="2026-12-12", **choices):
    choices.setdefault("settings", SETTINGS.read_text(encoding="utf-8"))
    return build_outputs(Path(path).read_bytes(), Path(path).name, date.fromisoformat(as_of), **choices)


class Run:
    def __init__(self, result):
        self.result = result
        self.book = load_workbook(io.BytesIO(result.files[result.summary["tracker"]]))
        self.everyone = table(self.book["All Candidates"])
        self.review = table(self.book["Data Review"])

    def rows(self, result):
        return [r["Row"] for r in self.everyone if r["Result"] == result]

    def emails(self, sheet):
        return [r["Email"] for r in table(self.book[sheet])]

    def manager_file(self, name):
        as_of = self.result.summary["as_of"]
        return load_workbook(io.BytesIO(self.result.files[f"for-managers/{name}_candidates_{as_of}.xlsx"]))


def run(path, as_of="2026-12-12", **choices):
    return Run(page(path, as_of, **choices))


def table(sheet):
    header, *rows = sheet.iter_rows(values_only=True)
    return [dict(zip(header, row)) for row in rows]


# --- the sample export -----------------------------------------------------

def test_sample_on_12_december():
    result = run(SAMPLE)
    assert Counter(r["Result"] for r in result.everyone) == {"Overdue": 32, "Held back": 9, "Closed": 4, "On track": 1}
    assert result.rows("Held back") == [3, 4, 6, 20, 24, 25, 45, 46, 48]
    assert result.rows("On track") == [9]
    assert 47 not in [r["Row"] for r in result.everyone]
    assert {s: len(result.emails(s)) for s in ("Dana Wu", "Mike Torres", "Unassigned")} == {
        "Dana Wu": 16, "Mike Torres": 7, "Unassigned": 9}
    assert len({r["Row"] for r in result.review}) == 21


def test_summary_for_the_page():
    result = run(SAMPLE)
    summary = result.result.summary
    assert (summary["rows_read"], summary["merged"], summary["as_of"], summary["file"]) == (47, 1, "2026-12-12", SAMPLE.name)
    assert summary["counts"] == {"Overdue": 32, "Held back": 9, "Closed": 4, "On track": 1}
    assert summary["held_back"] == 9
    # Named managers only, most overdue first. Unassigned has its own entry.
    assert [(m["label"], m["stuck"], m["file"]) for m in summary["managers"]] == [
        ("Dana Wu", 16, "for-managers/Dana-Wu_candidates_2026-12-12.xlsx"),
        ("Mike Torres", 7, "for-managers/Mike-Torres_candidates_2026-12-12.xlsx")]
    for manager in summary["managers"]:
        mine = [r for r in result.everyone if r["Result"] == "Overdue" and r["Hiring manager"] == manager["label"]]
        assert manager["oldest"] == max(r["Days waiting"] for r in mine if r["Days waiting"] is not None)
        assert manager["reasons"] == {
            "no_call": sum(r["Stage"] == "Assessment Completed" for r in mine),
            "not_booked": sum(r["Stage"] == "Interview Requested" for r in mine),
            "other": sum(r["Stage"] not in ("Assessment Completed", "Interview Requested") for r in mine)}


def test_unassigned_and_review_lists_for_the_page():
    result = run(SAMPLE)
    unassigned = result.result.summary["unassigned"]
    assert (unassigned["stuck"], unassigned["file"]) == (9, "for-managers/Unassigned_candidates_2026-12-12.xlsx")
    sheet = table(result.book["Unassigned"])
    assert [(u["name"], u["job"], u["days"]) for u in unassigned["rows"]] == [
        (r["Name"] or r["Email"], r["Job"], None if r["Days waiting"] == "Unknown" else r["Days waiting"]) for r in sheet]
    assert all(u["status"] and u["reason"] for u in unassigned["rows"])
    review = result.result.summary["review"]
    assert [(r["row"], r["problem"], r["fix"]) for r in review] == [
        (r["Row"], r["Problem"], r["How to fix"]) for r in result.review]
    assert len({r["row"] for r in review if r["held"]}) == 9


def test_progress_comes_in_four_steps():
    steps = []
    page(SAMPLE, progress=lambda step, detail: steps.append((step, detail)))
    assert [step for step, _ in steps] == [1, 2, 3, 4]
    assert steps[0][1] == {"rows": 47}


def test_problems_say_whether_the_file_or_a_setting_is_wrong():
    missing = run_for_page((FIXTURES / "missing_column.csv").read_bytes(), "m.csv", "2026-12-12", {})
    assert missing["kind"] == "file"
    assert ["Hiring Manager", False] in missing["columns"] and ["Status", True] in missing["columns"]
    empty = run_for_page((FIXTURES / "empty.csv").read_bytes(), "e.csv", "2026-12-12", {})
    assert (empty["kind"], empty["columns"]) == ("file", None)
    setting = run_for_page(SAMPLE.read_bytes(), SAMPLE.name, "2026-12-12", {"limits": {"offer_sent": "x"}})
    assert setting["ok"] is False and setting["kind"] == "settings"


def test_sample_on_30_november():
    result = run(SAMPLE, "2026-11-30")
    assert {s: len(result.emails(s)) for s in ("Dana Wu", "Mike Torres", "Unassigned")} == {
        "Dana Wu": 10, "Mike Torres": 4, "Unassigned": 5}


def test_each_manager_file_carries_only_their_people():
    result = run(SAMPLE)
    assert sorted(result.result.files) == ["Full-tracker_2026-12-12.xlsx",
                                           "for-managers/Dana-Wu_candidates_2026-12-12.xlsx",
                                           "for-managers/Mike-Torres_candidates_2026-12-12.xlsx",
                                           "for-managers/Unassigned_candidates_2026-12-12.xlsx"]
    assert result.result.summary["tracker"] == "Full-tracker_2026-12-12.xlsx"
    for name, manager, sheets in [("Dana-Wu", "Dana Wu", ["Dana Wu"]), ("Mike-Torres", "Mike Torres", ["Mike Torres"]),
                                  ("Unassigned", None, ["Unassigned", "Data Review"])]:
        book = result.manager_file(name)
        assert book.sheetnames == sheets
        expected = {r["Email"] for r in result.everyone if r["Result"] == "Overdue" and r["Hiring manager"] == manager}
        assert {r["Email"] for r in table(book[sheets[0]])} == expected


def test_file_names_carry_the_counted_to_date():
    result = page(SAMPLE, "2026-11-30")
    assert result.summary["tracker"] == "Full-tracker_2026-11-30.xlsx" in result.files
    assert result.zip_name == "Follow-up_2026-11-30.zip"
    assert all(name.endswith("_2026-11-30.xlsx") for name in result.files)


def test_manager_file_names_never_clash(tmp_path):
    # All three become Dana-Wu in a file name; each manager still needs a file of their own.
    path = tmp_path / "clash.csv"
    path.write_text("Candidate Name,Email,Job Title,Hiring Manager,Status,Status Date,Assessment Score\n"
                    + "".join(f"P{n},p{n}@example.com,Plumber,{m},Offer Sent,01-11-2026,\n"
                              for n, m in enumerate(["Dana Wu", "Dána Wu", "Dana.Wu"])),
                    encoding="utf-8")
    names = [m["file"] for m in page(path).summary["managers"]]
    assert len(names) == 3 and len({n.casefold() for n in names}) == 3


def test_zip_holds_the_files():
    result = page(SAMPLE)
    assert result.zip_name == "Follow-up_2026-12-12.zip"
    with zipfile.ZipFile(io.BytesIO(result.zip_bytes)) as archive:
        assert {n: archive.read(n) for n in archive.namelist()} == result.files


def test_same_file_gives_the_same_answer():
    first, second = run(SAMPLE), run(SAMPLE)
    assert first.everyone == second.everyone and first.review == second.review


# --- settings ----------------------------------------------------------------

def test_settings_change_limits():
    assert len(run(SAMPLE, limits={"any_other_status": 365}).emails("Dana Wu")) == 10


def test_closed_statuses_match_loosely():
    result = run(SAMPLE, closed=["rejected", " offer   SENT "])
    offers = [r["Result"] for r in result.everyone if r["Stage"] == "Offer Sent"]
    assert offers and set(offers) <= {"Closed", "Held back"} and "Closed" in offers


@pytest.mark.parametrize("value", ["7.5", "-1", "", "x"])
def test_bad_limits_stop(value):
    with pytest.raises(ConfigError, match="whole number"):
        page(SAMPLE, limits={"offer_sent": value})


@pytest.mark.parametrize("closed", [[], ["", "  "]])
def test_an_empty_list_of_finished_statuses_stops(closed):
    # An emptied box would put every rejected candidate in the managers' files.
    with pytest.raises(ConfigError, match="Rejected"):
        page(SAMPLE, closed=closed)


def test_default_settings_follow_config_ini():
    defaults = default_settings(SETTINGS.read_text(encoding="utf-8"))
    assert defaults["limits"] == DEFAULT_LIMITS
    assert defaults["closed"] == ["Rejected", "Hired", "Withdrawn", "Offer Accepted", "Offer Declined"]
    assert defaults["open"] == []


def test_other_open_statuses_from_the_page(tmp_path):
    path = tmp_path / "in.csv"
    path.write_text("Candidate Name,Email,Job Title,Hiring Manager,Status,Status Date\n"
                    "Ann Bee,ann@example.com,Plumber,Dana Wu,Background Check,2026-11-01\n", encoding="utf-8")
    assert run(path).rows("Held back") == [2]
    assert run(path, open_statuses=["Background Check"]).rows("Overdue") == [2]
    done = run_for_page(path.read_bytes(), "in.csv", "2026-12-12", {"open": ["background check"]})
    assert done["summary"]["counts"]["Overdue"] == 1


@pytest.mark.parametrize("line", ["dash = sideways", "comma = day"])
def test_bad_day_month_order_stops(line):
    settings = SETTINGS.read_text(encoding="utf-8").replace("dash = day", line)
    with pytest.raises(ConfigError, match="dates"):
        page(SAMPLE, settings=settings)


# --- awkward files ---------------------------------------------------------

def test_shuffled_and_extra_columns_change_nothing():
    assert run(FIXTURES / "shuffled_columns.csv").everyone == run(SAMPLE).everyone


def test_messy_file():
    result = run(FIXTURES / "messy.csv")
    assert result.rows("Closed") == [2]
    assert result.rows("Overdue") == [3, 4, 5, 6, 10, 15, 16]
    assert result.rows("Held back") == [7, 8, 9, 11, 12, 13]
    # A clear dash date shows 10-11-2026 is day-first. Nothing in the file shows how to read 10/11/2026,
    # so the settings' [dates] order (slash = month) is used.
    assert {r["Row"]: r["Status date"] for r in result.everyone if r["Row"] in (5, 6)} == {5: "2026-11-10", 6: "2026-10-11"}
    assert "nomanager@example.com" in result.emails("Unassigned")
    assert len(result.emails("Mike Torres")) == 5


def test_formula_lands_as_text_and_any_script_works():
    result = run(FIXTURES / "messy.csv")
    cells = {c.value: c.data_type for c in result.book["Mike Torres"]["A"]}
    assert cells["=1+1"] == "s"
    assert result.emails("王経理") == ["li@example.com"]


def test_repeated_people():
    result = run(FIXTURES / "repeats.csv")
    assert result.rows("Overdue") == [2, 4, 5]
    assert result.rows("Held back") == [6, 7]
    also = {r["Row"]: r["Also applied"] for r in result.everyone}
    assert "Office Assistant" in also[4] and "Plumber" in also[5]


@pytest.mark.parametrize("name, message", [
    ("empty", "empty"), ("header_only", "no candidates"), ("missing_column", "Hiring Manager")])
def test_unusable_files_stop_clearly(name, message):
    with pytest.raises(InputError, match=message):
        page(FIXTURES / f"{name}.csv")
    stopped = run_for_page((FIXTURES / f"{name}.csv").read_bytes(), f"{name}.csv", "2026-12-12", {})
    assert stopped["ok"] is False and message in stopped["message"] and "config.ini" not in stopped["message"]


def test_the_page_gets_files_and_a_summary():
    done = run_for_page(SAMPLE.read_bytes(), SAMPLE.name, "2026-12-12", {"limits": {}, "closed": None})
    assert done["ok"] is True and done["summary"]["counts"]["Overdue"] == 32 and done["zip_name"].endswith(".zip")


def test_twenty_thousand_rows(tmp_path):
    pick = random.Random(1).choice
    path = tmp_path / "large.csv"
    with path.open("w", newline="", encoding="utf-8") as file:
        out = csv.writer(file)
        out.writerow(["Candidate Name", "Email", "Job Title", "Hiring Manager", "Status", "Status Date", "Assessment Score"])
        for n in range(20_000):
            out.writerow([f"Person {n}", f"p{n}@example.com", "Plumber", pick(["", *(f"Manager {m}" for m in range(40))]),
                          pick(["New candidate", "Send Assessment", "Assessment Completed", "Interview Requested",
                                "Interview Scheduled", "Offer Sent", "Rejected"]),
                          pick(["17-11-2026", "12-Nov-26", "11/30/2026", "10-12-2026", ""]), pick(["", 0, 64, 91])])
    start = time.perf_counter()
    result = run(path)
    assert time.perf_counter() - start < 600  # 10 minutes: only catches a run that hangs; includes reading back
    assert len(result.everyone) == 20_000
    stuck = sum(len(result.emails(s)) for s in result.book.sheetnames if s.startswith("Manager") or s == "Unassigned")
    assert stuck == len(result.rows("Overdue"))


# --- the built page ---------------------------------------------------------

def build_page(root):
    spec = importlib.util.spec_from_file_location("page_build", ROOT / "web" / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build(root)


def test_built_page_has_every_module():
    built = build_page(ROOT)
    for module in (ROOT / "stuck_report").glob("*.py"):
        assert f'"{module.name}"' in built


def test_built_page_takes_only_the_settings_sections(tmp_path):
    for folder in ("stuck_report", "web"):
        shutil.copytree(ROOT / folder, tmp_path / folder, ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / "config.ini").write_text(
        SETTINGS.read_text(encoding="utf-8") + "\n[managers]\nDana Wu = dana@example.com\n", encoding="utf-8")
    built = build_page(tmp_path)
    assert "dana@example.com" not in built and "[managers]" not in built
    assert "any_other_status" in built


def test_shipped_page_is_up_to_date():
    # The client runs dist/follow-up-report-tool.html, so it must be built from the code these tests check.
    # If this fails, run: python web/build.py
    assert build_page(ROOT) == (ROOT / "dist" / "follow-up-report-tool.html").read_text(encoding="utf-8")
