# Stuck-candidate report: design

Status: approved 2026-12-12. **Partly superseded 2026-12-16:** the stuck rules, data problems and workbook below
still hold, but the command line, the email drafts, `outbox.json`, the Gmail instructions and the email templates were
removed. The tool is now only the web page in [2026-12-15-web-page-design.md](2026-12-15-web-page-design.md).

## Context

An office manager exports candidates to CSV, then spends hours working out who is stuck, at what stage, and which hiring manager to chase. [DONE.md](../../../data/DONE.md) defines success as removing that manual sorting and thinking.

The tool turns one CSV into:
1. A tracking workbook for the office manager.
2. One ready-to-send draft per hiring manager, with only their own sheet attached.
3. The same drafts saved to Gmail when an assistant with a Gmail connector is available.

It would be a failure if it guessed at bad data, dropped a row silently, gave two different answers for the same file, or sent an email by itself.


## Approach

| Option | Trade-off | |
|---|---|---|
| Python script + thin assistant command | Same result every run; works with any assistant, or none | **Chosen** |
| Script with its own Gmail login | Needs a Google Cloud project, stored credentials and sign-in | Not chosen |
| Local web page | Friendliest, most to build, still needs Gmail login | Not chosen |

**Hard line between code and LLM**

| Python (deterministic) | Assistant (Claude, ChatGPT, other) |
|---|---|
| Parsing, dates, duplicates, stuck rules, reasons, workbook, recipients, subject and body from a fixed template | Runs the script, copies finished drafts into Gmail exactly as written, reports the result |

The assistant never classifies, edits, summarises or sends. Python makes no LLM or network calls.

## Stuck rules

"Over 7 days" means strictly more than 7. Every limit is set separately in `config.ini`. Each candidate matches exactly one rule, the first that fits, so raising one rule's limit is never undone by the general rule. A limit of 0 means at once, even with no date.

| # | Situation | Default | Reason shown |
|---|---|---|---|
| 1 | New candidate, but has a score | at once | Already has a score, still marked New candidate |
| 2 | Send Assessment, but has a score | over 7 days | Has a score, still marked Send Assessment |
| 3 | Assessment Completed | over 7 days | Finished assessment, nobody has called |
| 4 | Interview Requested | over 7 days | Invited to interview, never booked |
| 5 | Offer Sent | over 7 days | Offer unanswered |
| 6 | Any other open status, including ones never seen before | over 7 days | No movement in "<status>" |

Closed statuses are never stuck: Rejected, plus Hired, Withdrawn, Offer Accepted and Offer Declined (editable list).
Days are counted from today, or from `--as-of YYYY-MM-DD`. The date used is shown in every output.

## Data problems: "Data Review" sheet

Each line shows the original row number, the problem, the original value, what to fix, and whether the row was held back from emails.

| Problem | Handling |
|---|---|
| No date, unreadable date, future date | Held back. Waiting time is never invented. (Rule 1 needs no date, so it still applies.) |
| Same person and job, rows disagree | **All** those rows held back; none is trusted |
| Same person and job, rows identical | Merged into one, noted |
| No hiring manager | Rules still apply. Stuck ones go to "Unassigned" and a draft to the office manager |
| Missing status or job, or no name and no email | Held back |
| Completed with no score, unreadable score, unknown status | Noted only |

**Same person, two jobs:** kept as separate applications. Each shows "Also applied: Electrician, Offer Sent" (open applications only; "status unclear" if its rows contradict each other or can't be read). People are matched on email, or on name if email is blank.

**Dates:** accepts `17-11-2026`, `12-Nov-26`, `11/18/2026`, ISO and written months. For number-only dates, the order is learned per separator from the clear values in the file: in the sample, dashes are day-first and slashes month-first. If the file gives no evidence or conflicting evidence, the date is held back. If the order is known but the other reading would change the stuck result, the row is also noted for review.

**File handling**
- Columns matched by name (ignoring case, spaces and order), with other accepted names in `config.ini`. Extra columns are ignored and listed on the Summary sheet.
- Required: Job Title, Hiring Manager, Status, Status Date, and Name or Email. If one is missing, stop and name it.
- Empty or header-only file: clear message, non-zero exit, no output.
- Handles comma, semicolon or tab; UTF-8 or Windows encoding; blank lines; rows with the wrong number of cells (held back).
- 10,000+ rows: tested at 20,000, target under 30 seconds.
- **Nothing lost:** merged + held back + closed + stuck + on track must equal the rows read, or the run fails.

## Outputs

Each run gets a new folder, so nothing is overwritten.

```
output/2026-12-12_1430/
  tracker.xlsx        Summary | Dana Wu | Mike Torres | Unassigned | All Candidates | Data Review
  attachments/        dana-wu.xlsx, mike-torres.xlsx, unassigned.xlsx
  drafts/             dana-wu.eml, mike-torres.eml, unassigned.eml  (open in any mail app)
  outbox.json         recipient, subject, body, attachment path and checksum per draft
```

- **Manager sheets:** stuck only, longest wait first: Name, Email, Job, Stage, Days waiting, Why stuck, Next step, Score, Also applied.
- **All Candidates:** every application with its stage and result, so the office manager can still see people who aren't stuck.
- The `unassigned` attachment also includes Data Review. Managers with nobody stuck get no draft.

**Email template** (`templates/hiring_manager.txt`, plain text, editable; a second one covers Unassigned):

```
Subject: $count candidates waiting on you (as of $as_of)

Hi $first_name,

$count of your candidates have stalled as of $as_of:

$reason_counts

Waiting longest:
$top_candidates          <- up to 10: name, job, stage, days, next step

The full list is attached. Please reply with any updates.

$office_manager_name
```

**Manager email addresses aren't in the CSV.** They go under `[managers]` in `config.ini`. If one is missing, the draft is still made with a blank "To" and a clear warning. An address is never guessed. Found while testing: Claude's Gmail connector refuses a draft with an attachment and no recipient, so those stay as `.eml` files until the address is added.

## Saving to Gmail, with any assistant

- `docs/SAVE_DRAFTS.md` is the one set of instructions: read `outbox.json`; skip a draft whose recipient and subject already exist in Gmail; create each draft exactly as written with its attachment; never send; report what was saved or failed.
- `.claude/commands/stuck-report.md` (Claude) and `AGENTS.md` (Codex and others) only point to it.
- ChatGPT on the web can't see local files, so the user uploads `outbox.json` and the attachments. I found no official confirmation that its Gmail connector can attach files to drafts. If it can't, the instructions say to use the `.eml` files rather than save a draft without its sheet.

## Files

```
CLAUDE.md  AGENTS.md  README.md  config.ini  requirements.txt (openpyxl, pytest)
stuck_report/   __main__.py  config.py  parser.py  rules.py  workbook.py  drafts.py
templates/      hiring_manager.txt  unassigned.txt
tests/          test_parser.py  test_rules.py  test_end_to_end.py  fixtures/
docs/           SAVE_DRAFTS.md  superpowers/specs/2026-12-12-stuck-report-design.md
```

**CLAUDE.md will hold:** purpose and link to DONE.md; run and test commands; the code/LLM line above; the stuck rules and review rules in brief, with `config.ini` as the source for limits; "never guess, never drop a row, never send"; the testing policy; a link to the full spec.

## Build order

Work from `d:\Ved\discovered_assessment` (Python 3.10 and openpyxl are already installed).

1. `git init`; save this design as the spec; write CLAUDE.md and AGENTS.md; commit.
2. Write the task plan with superpowers:writing-plans, then build in this session with superpowers:executing-plans, committing per step.
3. **Test-first:** `parser.py` (columns, dates, duplicates, conflicts, blanks, empty file).
4. **Test-first:** `rules.py` (each rule at 7 and 8 days, changed limits, closed and unknown statuses, rule order).
5. `config.py`, `workbook.py`, `drafts.py`, `__main__.py`, templates. No unit tests.
6. Assistant instructions and README.
7. End-to-end tests on fixtures, last. No tests for formatting or email wording.

## Verification

**Sample file, worked out separately from the tool's code:**

| As of | Stuck | Dana Wu | Mike Torres | Unassigned |
|---|---|---|---|---|
| 2026-12-12 | 32 | 16 | 7 | 9 |
| 2026-11-30 | 19 | 10 | 4 | 5 |

For 12 Dec, the 47 rows must split into 32 stuck + 9 held back + 4 closed + 1 on track + 1 merged.
- Held back: rows 6 and 48 (Rosa Lopez, Plumber), 24 and 25 (Tara Reyes, HVAC), and 3, 4, 20, 45, 46 (no date).
- Merged: row 47 (Hana Lee). On track: row 9 (Nia Brown), noted because `11-12-2026` could also mean 12 Nov.

**End-to-end fixtures:** sample; shuffled columns plus an unknown one; missing required column; empty; header-only; messy dates; duplicates and two jobs; 20,000 generated rows. Checks: row totals, who is on which sheet, each attachment contains only that manager's people, same input gives the same results.

**By hand:** open the workbook and an `.eml`, run `/stuck-report` on the sample, and save the drafts to your Gmail with blank recipients (sample managers have no addresses). Nothing is sent.

## Decisions made by the builder

- **Git and personal data:** drafts are saved in the repo folder, but git ignores `output/` apart from one committed sample run, because real runs contain names, emails and scores.
- **Status Date** is read as the day the status last changed, not the interview date.
- **Two jobs:** a manager isn't told about the person's rejected or closed applications elsewhere.
- **Spelling:** "dana wu" and "Dana Wu " are treated as one manager; misspelled names are not corrected.
