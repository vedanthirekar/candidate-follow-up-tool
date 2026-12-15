"""Run the real command on real files and read the results back. Wording and formatting aren't checked."""
import csv
import email
import email.policy
import hashlib
import io
import json
import random
import time
import zipfile
from collections import Counter
from pathlib import Path

import pytest
from openpyxl import load_workbook

from stuck_report.__main__ import main

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE = next((ROOT / "data").glob("*.csv"))
SETTINGS = FIXTURES / "config.ini"  # the shipped defaults, so a local config.ini with real addresses changes nothing


class Run:
    def __init__(self, folder):
        self.folder = folder
        self.book = load_workbook(folder / "tracker.xlsx")
        self.drafts = {d["id"]: d for d in json.loads((folder / "outbox.json").read_text(encoding="utf-8"))["drafts"]}
        self.everyone = table(self.book["All Candidates"])
        self.review = table(self.book["Data Review"])

    def rows(self, result):
        return [r["Row"] for r in self.everyone if r["Result"] == result]

    def emails(self, sheet):
        return [r["Email"] for r in table(self.book[sheet])]

    def attachment(self, draft_id):
        return load_workbook(self.folder / self.drafts[draft_id]["attachments"][0]["path"])


def table(sheet):
    header, *rows = sheet.iter_rows(values_only=True)
    return [dict(zip(header, row)) for row in rows]


@pytest.fixture
def run(tmp_path):
    count = iter(range(100))

    def go(path, as_of="2026-12-12", config=None):
        folder = tmp_path / f"out{next(count)}"
        args = [str(path), "--as-of", as_of, "--out", str(folder)]
        assert main(args + ["--config", str(config or SETTINGS)]) == 0
        return Run(folder)
    return go


# --- the sample export -----------------------------------------------------

def test_sample_on_12_december(run):
    result = run(SAMPLE)
    assert Counter(r["Result"] for r in result.everyone) == {"Stuck": 32, "Held back": 9, "Closed": 4, "On track": 1}
    assert result.rows("Held back") == [3, 4, 6, 20, 24, 25, 45, 46, 48]
    assert result.rows("On track") == [9]
    assert 47 not in [r["Row"] for r in result.everyone]
    assert {s: len(result.emails(s)) for s in ("Dana Wu", "Mike Torres", "Unassigned")} == {
        "Dana Wu": 16, "Mike Torres": 7, "Unassigned": 9}
    assert len({r["Row"] for r in result.review}) == 21


def test_sample_on_30_november(run):
    result = run(SAMPLE, "2026-11-30")
    assert {s: len(result.emails(s)) for s in ("Dana Wu", "Mike Torres", "Unassigned")} == {
        "Dana Wu": 10, "Mike Torres": 4, "Unassigned": 5}


def test_each_draft_carries_only_that_managers_people(run):
    result = run(SAMPLE)
    assert list(result.drafts) == ["dana-wu", "mike-torres", "unassigned"]
    for draft_id, manager, sheets in [("dana-wu", "Dana Wu", ["Dana Wu"]), ("mike-torres", "Mike Torres", ["Mike Torres"]),
                                      ("unassigned", None, ["Unassigned", "Data Review"])]:
        book = result.attachment(draft_id)
        assert book.sheetnames == sheets
        expected = {r["Email"] for r in result.everyone if r["Result"] == "Stuck" and r["Hiring manager"] == manager}
        assert {r["Email"] for r in table(book[sheets[0]])} == expected


def test_draft_files_match_the_outbox(run):
    result = run(SAMPLE)
    for draft in result.drafts.values():
        message = email.message_from_bytes((result.folder / draft["eml"]).read_bytes(), policy=email.policy.default)
        attached, = message.iter_attachments()
        listed, = draft["attachments"]
        assert message["Subject"] == draft["subject"]
        assert message.get_body().get_content().split() == draft["body"].split()
        assert attached.get_filename() == listed["filename"]
        assert hashlib.sha256(attached.get_content()).hexdigest() == listed["sha256"]
        assert message["To"] is None and draft["needs_recipient"]


def test_settings_change_limits_and_addresses(run, tmp_path):
    config = tmp_path / "my.ini"
    config.write_text("[limits]\nany_other_status = 365\n[managers]\nDana Wu = dana@example.com\n", encoding="utf-8")
    result = run(SAMPLE, config=config)
    assert result.drafts["dana-wu"]["to"] == ["dana@example.com"]
    assert result.drafts["mike-torres"]["to"] == []
    assert len(result.emails("Dana Wu")) == 10


def test_same_file_gives_the_same_answer(run):
    first, second = run(SAMPLE), run(SAMPLE)
    assert first.everyone == second.everyone and first.review == second.review
    assert [(d["subject"], d["body"]) for d in first.drafts.values()] == [
        (d["subject"], d["body"]) for d in second.drafts.values()]


# --- awkward files ---------------------------------------------------------

def test_shuffled_and_extra_columns_change_nothing(run):
    assert run(FIXTURES / "shuffled_columns.csv").everyone == run(SAMPLE).everyone


def test_messy_file(run):
    result = run(FIXTURES / "messy.csv")
    assert result.rows("Closed") == [2]
    assert result.rows("Stuck") == [3, 4, 5, 10, 15, 16]
    assert result.rows("Held back") == [6, 7, 8, 9, 11, 12, 13]
    # A clear dash date shows 10-11-2026 is day-first. Nothing shows how to read 10/11/2026, so it's held back.
    assert {r["Row"]: r["Status date"] for r in result.everyone if r["Row"] in (5, 6)} == {5: "2026-11-10", 6: "10/11/2026"}
    assert "nomanager@example.com" in result.emails("Unassigned")
    assert len(result.emails("Mike Torres")) == 4


def test_formula_lands_as_text_and_any_script_works(run):
    result = run(FIXTURES / "messy.csv")
    cells = {c.value: c.data_type for c in result.book["Mike Torres"]["A"]}
    assert cells["=1+1"] == "s"
    assert result.emails("王経理") == ["li@example.com"]


def test_repeated_people(run):
    result = run(FIXTURES / "repeats.csv")
    assert result.rows("Stuck") == [2, 4, 5]
    assert result.rows("Held back") == [6, 7]
    also = {r["Row"]: r["Also applied"] for r in result.everyone}
    assert "Office Assistant" in also[4] and "Plumber" in also[5]


@pytest.mark.parametrize("name, message", [
    ("empty", "empty"), ("header_only", "no candidates"), ("missing_column", "Hiring Manager")])
def test_unusable_files_stop_clearly_and_write_nothing(tmp_path, capsys, name, message):
    folder = tmp_path / "out"
    assert main([str(FIXTURES / f"{name}.csv"), "--out", str(folder)]) == 2
    assert message in capsys.readouterr().err
    assert not folder.exists()


def test_an_existing_folder_is_never_overwritten(tmp_path):
    (tmp_path / "keep.txt").write_text("mine")
    assert main([str(SAMPLE), "--out", str(tmp_path)]) == 2
    assert (tmp_path / "keep.txt").read_text() == "mine"


def test_twenty_thousand_rows(run, tmp_path):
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
    assert time.perf_counter() - start < 60  # includes reading the results back; the target for the run is 30
    assert len(result.everyone) == 20_000
    stuck = sum(len(result.emails(s)) for s in result.book.sheetnames if s.startswith("Manager") or s == "Unassigned")
    assert stuck == len(result.rows("Stuck"))


# --- the web page's entry point ---------------------------------------------

def page(path, as_of="2026-12-12", **settings):
    from datetime import date
    from stuck_report.web import build_outputs
    settings.setdefault("settings", SETTINGS.read_text(encoding="utf-8"))
    return build_outputs(Path(path).read_bytes(), Path(path).name, date.fromisoformat(as_of), **settings)


def stuck_emails(result, manager):
    return {r["Email"] for r in table(load_workbook(io.BytesIO(result.files["tracker.xlsx"]))["All Candidates"])
            if r["Result"] == "Stuck" and r["Hiring manager"] == manager}


def test_page_sample():
    result = page(SAMPLE)
    summary = result.summary
    assert (summary["rows_read"], summary["merged"], summary["review_rows"], summary["as_of"]) == (47, 1, 21, "2026-12-12")
    assert summary["counts"] == {"Stuck": 32, "Held back": 9, "Closed": 4, "On track": 1}
    assert [(m["label"], m["stuck"], m["file"]) for m in summary["managers"]] == [
        ("Dana Wu", 16, "for-managers/dana-wu.xlsx"), ("Mike Torres", 7, "for-managers/mike-torres.xlsx"),
        ("Unassigned", 9, "for-managers/unassigned.xlsx")]
    assert sorted(result.files) == ["for-managers/dana-wu.xlsx", "for-managers/mike-torres.xlsx",
                                    "for-managers/unassigned.xlsx", "tracker.xlsx"]
    for name, manager in [("dana-wu", "Dana Wu"), ("mike-torres", "Mike Torres"), ("unassigned", None)]:
        book = load_workbook(io.BytesIO(result.files[f"for-managers/{name}.xlsx"]))
        assert {r["Email"] for r in table(book.worksheets[0])} == stuck_emails(result, manager)


def test_page_matches_the_command(run):
    tracker = load_workbook(io.BytesIO(page(SAMPLE).files["tracker.xlsx"]))
    assert table(tracker["All Candidates"]) == run(SAMPLE).everyone


def test_page_settings_change_limits():
    assert page(SAMPLE, limits={"any_other_status": 365}).summary["managers"][0]["stuck"] == 10


def test_page_closed_statuses_match_loosely():
    result = page(SAMPLE, closed=["rejected", " offer   SENT "])
    tracker = table(load_workbook(io.BytesIO(result.files["tracker.xlsx"]))["All Candidates"])
    offers = [r["Result"] for r in tracker if r["Stage"] == "Offer Sent"]
    assert offers and set(offers) <= {"Closed", "Held back"} and "Closed" in offers


@pytest.mark.parametrize("value", ["7.5", "-1", "", "x"])
def test_page_rejects_bad_settings(value):
    from stuck_report.config import ConfigError
    with pytest.raises(ConfigError, match="whole number"):
        page(SAMPLE, limits={"offer_sent": value})


@pytest.mark.parametrize("name, message", [
    ("empty", "empty"), ("header_only", "no candidates"), ("missing_column", "Hiring Manager")])
def test_page_unusable_files(name, message):
    from stuck_report.parser import InputError
    with pytest.raises(InputError, match=message):
        page(FIXTURES / f"{name}.csv")


def test_page_answers_in_plain_terms():
    from stuck_report.web import run_for_page
    stopped = run_for_page((FIXTURES / "empty.csv").read_bytes(), "empty.csv", "2026-12-12", {})
    assert stopped["ok"] is False and "empty" in stopped["message"]
    done = run_for_page(SAMPLE.read_bytes(), SAMPLE.name, "2026-12-12", {"limits": {}, "closed": None})
    assert done["ok"] is True and done["summary"]["counts"]["Stuck"] == 32 and done["zip_name"].endswith(".zip")


def test_page_zip_holds_the_files():
    result = page(SAMPLE)
    assert result.zip_name == "stuck-report-2026-12-12.zip"
    with zipfile.ZipFile(io.BytesIO(result.zip_bytes)) as archive:
        assert {n: archive.read(n) for n in archive.namelist()} == result.files


def test_page_messy_file():
    tracker = table(load_workbook(io.BytesIO(page(FIXTURES / "messy.csv").files["tracker.xlsx"]))["All Candidates"])
    assert [r["Row"] for r in tracker if r["Result"] == "Stuck"] == [3, 4, 5, 10, 15, 16]


def test_default_settings_follow_config_ini():
    from stuck_report.config import DEFAULT_LIMITS
    from stuck_report.web import default_settings
    defaults = default_settings(SETTINGS.read_text(encoding="utf-8"))
    assert defaults["limits"] == DEFAULT_LIMITS
    assert defaults["closed"] == ["Rejected", "Hired", "Withdrawn", "Offer Accepted", "Offer Declined"]


# --- the built page ---------------------------------------------------------

def build_page(root):
    import importlib.util
    spec = importlib.util.spec_from_file_location("page_build", ROOT / "web" / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build(root)


def test_built_page_has_every_module():
    built = build_page(ROOT)
    for module in (ROOT / "stuck_report").glob("*.py"):
        if module.name != "__main__.py":
            assert f'"{module.name}"' in built


def test_built_page_leaves_out_addresses(tmp_path):
    import shutil
    for folder in ("stuck_report", "web"):
        shutil.copytree(ROOT / folder, tmp_path / folder, ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / "config.ini").write_text(
        SETTINGS.read_text(encoding="utf-8").replace("[managers]", "[managers]\nDana Wu = dana@example.com")
        .replace("email =\n", "email = me@example.com\n"), encoding="utf-8")
    built = build_page(tmp_path)
    for text in ("dana@example.com", "me@example.com", "[managers]", "[office_manager]"):
        assert text not in built
    assert "any_other_status" in built


def test_shipped_page_is_up_to_date():
    # The client runs dist/stuck-report.html, so it must be built from the code these tests check.
    # If this fails, run: python web/build.py
    assert build_page(ROOT) == (ROOT / "dist" / "stuck-report.html").read_text(encoding="utf-8")


def test_page_messages_never_send_the_client_to_config_ini():
    from stuck_report.web import run_for_page
    stopped = run_for_page((FIXTURES / "missing_column.csv").read_bytes(), "missing.csv", "2026-12-12", {})
    assert "Hiring Manager" in stopped["message"] and "config.ini" not in stopped["message"]


@pytest.mark.parametrize("closed", [[], ["", "  "]])
def test_page_refuses_an_empty_list_of_finished_statuses(closed):
    # An emptied box would put every rejected candidate in the managers' files.
    from stuck_report.config import ConfigError
    with pytest.raises(ConfigError, match="Rejected"):
        page(SAMPLE, closed=closed)
