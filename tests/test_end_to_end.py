"""Run the real command on real files and read the results back. Wording and formatting aren't checked."""
import csv
import email
import email.policy
import hashlib
import json
import random
import time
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
