# Stuck-candidate report

Turns a candidate CSV export into a tracking workbook for the office manager and one Excel file per hiring
manager, listing the candidates who are stuck and why.

**The client uses `dist/stuck-report.html`**: one file they double-click. It runs this Python package in the
browser with Pyodide, so nothing is installed or uploaded, and it must take a first-time user under 10 minutes,
setup included. The command line, with its email drafts, is an optional add-on.

**Done means** the office manager no longer spends hours sorting candidates, working out stages and
writing to hiring managers ([data/DONE.md](data/DONE.md)). Judge every change against that.

Full design: [rules and outputs](docs/superpowers/specs/2026-12-12-stuck-report-design.md),
[the web page](docs/superpowers/specs/2026-12-15-web-page-design.md)

## Commands

```
pip install -r requirements.txt
python -m stuck_report "path/to/export.csv"                      # counts days from today
python -m stuck_report "path/to/export.csv" --as-of 2026-11-30   # for an older export
python -m pytest -q
python web/build.py    # rebuild dist/stuck-report.html after any change to stuck_report/, web/ or config.ini
```

## The web page

- JavaScript in `web/page.html` decides nothing about candidates. It passes the file, date and settings to
  `stuck_report.web.run_for_page` and shows what comes back.
- The page's only network access is Pyodide from jsDelivr (pinned in `web/page.html`, enforced by its
  Content-Security-Policy). openpyxl isn't built into Pyodide, so its wheels are in `web/vendor/`, pinned by
  sha256 in `web/build.py`.
- The build copies only `[limits]`, `[statuses]` and `[columns]` from `config.ini`. Never put names or addresses in
  the page.
- `dist/stuck-report.html` is committed because it's what the client gets. A test fails if it's out of date.
- New features (Gmail, an LLM-written covering email) attach after `build_outputs` and never touch the rules.

## The line between code and AI (email add-on)

| Python, same result every run | AI assistant (Claude, ChatGPT, any other) |
|---|---|
| Parsing, stuck rules, reasons, recipients, email text from fixed templates | Runs the command, copies finished drafts into Gmail as written, reports what happened |

- The assistant must never classify a candidate, change or summarise a draft, fill in an address, or send.
- The Python code must never call an LLM or the network.
- Claude's Gmail connector refuses a draft that has an attachment but no recipient, so saving to Gmail needs
  addresses in `config.ini`. Without them, the `.eml` files are the result.
- Instructions for saving drafts live only in [docs/SAVE_DRAFTS.md](docs/SAVE_DRAFTS.md), written for any
  assistant. `.claude/commands/` and `AGENTS.md` just point there.

## Three promises

1. **Never guess.** Unclear data goes to the Data Review sheet for the office manager to decide.
2. **Never lose a row.** Stuck + on track + closed + held back + merged = rows read, or the run fails.
3. **Never send.** The tool only makes drafts.

## What counts as stuck

Each application matches exactly one rule, the first that fits. Limits are in `config.ini`: stuck means
*more than* that many days, and `0` means at once, even with no date.

| Situation | Default limit |
|---|---|
| New candidate, but has a score | 0 |
| Send Assessment, but has a score | 7 |
| Assessment Completed (nobody called) | 7 |
| Interview Requested (never booked) | 7 |
| Offer Sent (unanswered) | 7 |
| Any other open status, including unknown ones | 7 |

Closed statuses (Rejected, Hired, and so on, listed in `config.ini`) are never stuck.

## Data problems

- **Held back from emails:** no date, unreadable, unclear or future date; missing status, job or identity;
  wrong number of cells; two rows for the same person and job that disagree (hold back all of them).
- **No hiring manager:** rules still apply; stuck ones go to the Unassigned sheet and the office manager's draft.
- **Identical duplicates** are merged. **Two different jobs** stay separate, with an "Also applied" note.
- **Dates like 11-12-2026:** day or month first is learned from the clear dates in the same file, separately
  for `-`, `/` and `.`. No evidence, or mixed evidence, means held back.
- Columns are found by name, never by position. Extra columns are ignored and listed on the Summary sheet.

## Code map

| File | Job |
|---|---|
| `stuck_report/parser.py` | CSV to clean applications; no opinion on who is stuck |
| `stuck_report/rules.py` | Stuck or not, why, next step, review notes |
| `stuck_report/workbook.py` | Excel files: the tracker and one file per manager |
| `stuck_report/drafts.py` | Templates to `.eml` files and `outbox.json` |
| `stuck_report/config.py` | Reads `config.ini` |
| `stuck_report/web.py` | What the page calls: bytes in, Excel files, zip and summary out |
| `web/page.html`, `web/build.py` | The page, and the build that makes `dist/stuck-report.html` |

## Testing

- Test first for `parser.py` and `rules.py` only.
- Everything else is covered by `tests/test_end_to_end.py`, run on `tests/fixtures/` with
  `tests/fixtures/config.ini` (so a local `config.ini` with real addresses changes nothing).
- The page in a real browser isn't covered by pytest: after changing `web/page.html`, open the built file from disk
  in Chrome or Edge and run the sample (as of 2026-12-12: 32 stuck; Dana Wu 16, Mike Torres 7, Unassigned 9).
- Don't write tests for formatting or email wording.

## Personal data

Real runs contain names, emails and scores. `output/` is ignored by git apart from `output/sample/`, which is
made from the fictional sample export. Never commit a real export or a real run.
