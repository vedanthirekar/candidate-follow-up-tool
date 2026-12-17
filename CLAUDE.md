# Candidate follow-up report

One HTML file, `dist/follow-up-report-tool.html`, that the office manager double-clicks. They drop in their candidate CSV
export and get a tracking workbook for themselves plus one Excel file per hiring manager, listing who needs follow-up
and why. It runs the Python package in `stuck_report/` inside the browser with Pyodide, so nothing is installed,
uploaded or emailed. A first-time user must be done in under 10 minutes, setup included.

**Done means** the office manager no longer spends hours sorting candidates, working out stages and
writing to hiring managers ([DONE.md](DONE.md)). Judge every change against that.

Full design: [the web page](docs/superpowers/specs/2026-12-15-web-page-design.md), and
[the rules and workbook](docs/superpowers/specs/2026-12-12-stuck-report-design.md) (its command-line and email
parts were removed).

## Commands

```
pip install -r requirements.txt
python -m pytest -q
python web/build.py    # rebuild dist/follow-up-report-tool.html after any change to stuck_report/, web/ or config.ini
```

## How the page works

- JavaScript in `web/page.html` decides nothing about candidates. It passes the file, date and settings to
  `stuck_report.web.run_for_page` and shows what comes back. No AI is used anywhere.
- The page's only network access is Pyodide from jsDelivr (pinned in `web/page.html`, enforced by its
  Content-Security-Policy). openpyxl isn't built into Pyodide, so its wheels are in `web/vendor/`, pinned by
  sha256 in `web/build.py`.
- `config.ini` holds the defaults the page starts with. The build copies only `[limits]`, `[statuses]`,
  `[dates]` and `[columns]`. The office manager can change limits, finished statuses and other open statuses in
  step 3 of the page; that stays in their browser.
- `web/page.html` is a template and can't run on its own. `dist/follow-up-report-tool.html` is committed because it's what
  the client gets, and a test fails if it's out of date.
- The page must never sit on "Getting ready…" silently: every startup failure shows a message.
- Gmail drafts and an LLM-written covering email were cancelled on 2026-12-16; the page is the whole product.
  Anything added later attaches after `build_outputs` and never touches the rules. Calling an outside service
  would need the page hosted at a web address and promise 3 rethought.

## Three promises

1. **Never guess.** Unclear data goes to the Data Review sheet for the office manager to decide.
2. **Never lose a row.** Overdue + on track + closed + held back + merged = rows read, or the run fails.
3. **Nothing leaves the computer.** The page uploads and emails nothing; the office manager sends the files.

## Who needs follow-up

The page and the files say "needs follow-up" and "overdue", never "stuck". The code still calls it
`STUCK` and `stuck_report`; nobody sees those.

Each application matches exactly one rule, the first that fits. Limits are in `config.ini` and the page's
Settings: overdue means *more than* that many days, and `0` means at once, even with no date.

| Situation | Default limit |
|---|---|
| New candidate, but has a score | 0 |
| Send Assessment, but has a score | 7 |
| Assessment Completed (nobody called) | 7 |
| Interview Requested (never booked) | 7 |
| Offer Sent (unanswered) | 7 |
| Any other open status: New candidate, Send Assessment, Interview Scheduled, plus Other open statuses in Settings | 7 |

Closed statuses (Rejected, Hired, and so on) are never overdue. The list can't be empty. Any other status is unknown
and held back.

## Data problems

- **Held back from manager files:** no date, unreadable, unclear or future date; a wait of more than 365 days;
  missing or unknown status, missing job or identity; wrong number of cells; two rows for the same person and job
  that disagree (hold back all of them).
- **No hiring manager:** rules still apply; overdue ones go to the Unassigned sheet and the Unassigned file, which is
  for the office manager.
- **Identical duplicates** are merged. **Two different jobs** stay separate, with an "Also applied" note.
- **Dates like 11-12-2026:** day or month first is learned from the clear dates in the same file, separately
  for `-`, `/` and `.`. With no evidence, the `[dates]` order in `config.ini` is used (from the sample: `-` and
  `.` day first, `/` month first). Mixed evidence means held back.
- Columns are found by name, never by position. Extra columns are ignored and listed on the Summary sheet.

## Code map

| File | Job |
|---|---|
| `stuck_report/parser.py` | CSV to clean applications; no opinion on who is stuck |
| `stuck_report/rules.py` | Stuck or not, why, next step, review notes |
| `stuck_report/workbook.py` | Excel files: the tracker and one file per manager |
| `stuck_report/config.py` | Reads the settings |
| `stuck_report/web.py` | What the page calls: bytes in, Excel files, zip and summary out |
| `web/page.html`, `web/build.py` | The page template, and the build that makes `dist/follow-up-report-tool.html` |

## Testing

- Test first for `parser.py` and `rules.py` only.
- Everything else is covered by `tests/test_end_to_end.py`, run on `tests/fixtures/` with
  `tests/fixtures/config.ini`, through the same entry point the page uses.
- The page in a real browser isn't covered by pytest: after changing `web/page.html`, open the built file from disk
  in Chrome or Edge and run the sample (as of 2026-12-12: 32 overdue; Dana Wu 16, Mike Torres 7, Unassigned 9).
- Don't write tests for formatting or wording.

## Personal data

Real exports and the files made from them contain names, emails and scores. Only the fictional sample in `data/`
belongs in the repo. Never commit a real export or its results.
