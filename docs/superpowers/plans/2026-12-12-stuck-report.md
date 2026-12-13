# Stuck-candidate report Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn a candidate CSV into a tracking workbook and one draft email per hiring manager.

**Architecture:** A pipeline of plain modules: `parser` (CSV to applications) → `rules` (bucket, reason, review notes) → `workbook` and `drafts` (files). `__main__` wires them. An assistant copies `outbox.json` into Gmail.

**Tech Stack:** Python 3.10+, openpyxl, pytest. Standard library for everything else.

**Spec:** `docs/superpowers/specs/2026-12-12-stuck-report-design.md`

## Global Constraints

- No LLM or network calls in Python.
- Stuck means strictly more than the limit; limit `0` means at once, with or without a date.
- Each application matches exactly one rule. Raising one rule's limit must not let the general rule catch it.
- Merged + held back + closed + stuck + on track = rows read, or the run fails.
- Test-first for `parser.py` and `rules.py` only. No tests for formatting or email wording.
- 20,000 rows in under 30 seconds.

## Review Focus

1. A stray quote mark swallows the rows after it → stop and name the line. (Task 1)
2. A score of `0` is a real score, not a blank. (Task 2)
3. An extra column whose name is also an alias ("Role" next to "Job Title") → the exact name wins. (Task 1)
4. A cell starting with `=` must land in Excel as text, not a formula. (Task 5)
5. Names outside the Windows console's character set must not crash the run. (Task 5)

---

### Task 1: Parser (test-first)

**Files:** Create `stuck_report/__init__.py`, `stuck_report/parser.py`, `requirements.txt`; Test `tests/test_parser.py`

**Produces:**

```python
class InputError(Exception)                      # message is shown to the user as is
def key(text: str) -> str                        # casefold; runs of space, "-" and "_" become one space

@dataclass
class Application:
    row: int                                     # row number as seen in Excel, header = 1
    name: str; email: str; job: str; manager: str; status: str
    raw_date: str
    status_date: date | None
    date_problem: str                            # "" | "No status date" | "Unreadable date" | "Day and month order unclear"
    alt_date: date | None                        # the other reading of a day/month-ambiguous date
    raw_score: str; score: float | None
    person: str                                  # identity key
    held: bool = False                           # row itself can't be trusted

@dataclass
class Issue:
    row: int; name: str; job: str; manager: str
    problem: str; value: str; fix: str; held: bool

@dataclass
class ParseResult:
    rows_read: int; applications: list[Application]; issues: list[Issue]
    merged: int; ignored_columns: list[str]; notes: list[str]

def parse_file(path, aliases: dict[str, list[str]] | None = None) -> ParseResult
```

Field names used as alias keys: `name, email, job, manager, status, date, score`.

- [ ] Write failing tests: shuffled and extra columns; alias used; exact name beats alias; duplicate column is an `InputError`; missing required column is named; zero-byte and header-only files; blank lines skipped but row numbers kept; semicolons; Windows-1252; stray quote; wrong cell count held; every date format; order learned per separator; no evidence and mixed evidence unclear; `11-11-2026` always clear; impossible date; identical rows merged; disagreeing rows all held; two jobs kept; blank email matched by name; manager spelling unified; `0` score; unreadable score; placeholder values such as `N/A` are blank.
- [ ] Run `python -m pytest tests/test_parser.py -q`; expect import failure.
- [ ] Implement. Use `csv.reader(strict=True)`. Dates take two passes: collect evidence per separator, then resolve.
- [ ] Run again; expect all passing. Commit.

### Task 2: Stuck rules (test-first)

**Files:** Create `stuck_report/rules.py`, `stuck_report/config.py`, `config.ini`; Test `tests/test_rules.py`

**Consumes:** everything Task 1 produces.

**Produces:**

```python
# config.py
class ConfigError(Exception)
@dataclass(frozen=True)
class Config:
    limits: dict[str, int]        # new_candidate_with_score, send_assessment_with_score, assessment_completed,
                                  # interview_requested, offer_sent, any_other_status
    closed: frozenset[str]        # key()-normalised
    managers: dict[str, str]      # key(name) -> email
    office_name: str; office_email: str
    aliases: dict[str, list[str]]
DEFAULT_LIMITS: dict[str, int]; DEFAULT_CLOSED: frozenset[str]
def load_config(path) -> Config

# rules.py
STUCK, ON_TRACK, CLOSED, HELD = "Stuck", "On track", "Closed", "Held back"
@dataclass
class Result:
    app: Application; bucket: str; reason: str; next_step: str; days: int | None; also_applied: str
@dataclass
class Report:
    as_of: date; rows_read: int; merged: int; results: list[Result]; issues: list[Issue]
    ignored_columns: list[str]; notes: list[str]
    def stuck_for(self, manager: str) -> list[Result]    # "" = no manager; longest wait first
    def managers(self) -> list[str]                      # sorted, blanks left out
    def count(self, bucket: str) -> int
def evaluate(parsed: ParseResult, limits, closed, as_of: date) -> Report
```

- [ ] Write failing tests: each rule not stuck at 7 days and stuck at 8; score + New candidate stuck on day 0 and with no date; `0` score counts; changed limit respected and not overridden by the general rule; closed never stuck; unknown status uses the general rule and is noted; missing, unclear and future dates held; no manager still stuck and noted; completed with no score noted; alternative date reading noted only when it changes the result; "Also applied" for open, closed and conflicting applications; sort order; row totals.
- [ ] Run; expect failure. Implement. Run; expect passing. Commit.

### Task 3: Workbook, drafts and command

**Files:** Create `stuck_report/workbook.py`, `stuck_report/drafts.py`, `stuck_report/__main__.py`, `templates/hiring_manager.txt`, `templates/unassigned.txt`

**Produces:**

```python
def write_tracker(report, config, path) -> None
def write_people(report, manager: str, path) -> None      # manager "" = Unassigned + Data Review
def write_drafts(report, config, templates_dir, run_dir) -> list[dict]   # also writes outbox.json
def main(argv: list[str] | None = None) -> int            # 0 ok, 2 bad input or settings
```

`outbox.json`: `{"as_of", "drafts": [{"id", "to": [], "needs_recipient", "subject", "body", "attachments": [{"filename", "path", "sha256"}], "eml"}]}`, with paths relative to the file.

- [ ] Implement. Sheets: Summary, one per manager, Unassigned, All Candidates, Data Review. `--as-of`, `--config`, `--out`. Never overwrite a folder; remove a half-written one on failure.
- [ ] Run on the sample with `--as-of 2026-12-12`; expect 32 stuck (16, 7, 9), 9 held, 4 closed, 1 on track, 1 merged. Commit.

### Task 4: Assistant instructions and README

**Files:** Create `docs/SAVE_DRAFTS.md`, `.claude/commands/stuck-report.md`, `README.md`

- [ ] Write them as the spec describes. Commit.

### Task 5: End-to-end tests, last

**Files:** Create `tests/test_end_to_end.py`, `tests/fixtures/*.csv`

- [ ] Through `main()`: sample on both dates with exact counts and row numbers; shuffled columns give the same answers; missing column, empty and header-only exit 2 and write nothing; messy dates; duplicates and two jobs; 20,000 rows under 30 seconds with totals matching; attachments hold only that manager's people; checksums match; two runs agree; `=` cell is text; non-Latin names work.
- [ ] Run `python -m pytest -q`; expect all passing. Commit the sample run to `output/sample/`.
