# Stuck-candidate report

Give it your candidate export. It finds everyone who is stuck and says why. You get a tracker for yourself and one
Excel file for each hiring manager to send them. Nothing is uploaded or emailed.

## For the office manager

You need only one file, `stuck-report.html` (it's in the `dist` folder here). Save it somewhere easy to find, such
as your desktop.

1. Double-click `stuck-report.html`. It opens in your web browser (Chrome, Edge, Firefox or Safari) and gets ready
   in a few seconds. You need to be online.
2. Drop your exported CSV file onto the page, or click to choose it.
3. Click **Find stuck candidates**.
4. Download each manager's file and attach it to your email to them. **Download tracker.xlsx** is your own
   overview, and **Download everything** gets all the files at once.

Your file never leaves your computer: the page does all its work inside your browser. The same file and date
always give the same answer, and no AI is used.

**Start with the Data Review sheet** in `tracker.xlsx` (it's also in `unassigned.xlsx`). It lists rows the tool
wouldn't guess about, such as a missing date or two rows that disagree. Rows marked "Yes" under "Left out of
emails" aren't in any manager's file until you correct them in your hiring system and run the next export.

### Who counts as stuck

| Situation | Stuck after |
|---|---|
| Still "New candidate" but already has a score | at once |
| Still "Send Assessment" but already has a score | more than 7 days |
| Finished the assessment, nobody has called | more than 7 days |
| Invited to interview, never booked | more than 7 days |
| Offer unanswered | more than 7 days |
| Any other open status that hasn't moved | more than 7 days |

Change these under **Settings** on the page. Your changes are kept in that browser.

### Good to know

- "Status Date" is read as the day the status last changed.
- Misspelled manager names count as different people. Check the manager list on the Summary sheet.
- Waiting days are counted up to today. For an older export, change "Count waiting days up to".

## For developers

```
pip install -r requirements.txt
python -m pytest -q
python web/build.py        # rebuild dist/stuck-report.html after any change to stuck_report/ or web/
```

The page runs the same Python package in the browser with [Pyodide](https://pyodide.org). `web/build.py` puts the
package, the pinned openpyxl wheels and the `[limits]`, `[statuses]` and `[columns]` sections of `config.ini` into
one HTML file. Names and addresses in `config.ini` never go into it. A test fails if `dist/` is out of date.
`web/page.html` is only the template and won't run if opened; always open or hand over `dist/stuck-report.html`.

### Command line, with email drafts (optional add-on)

```
python -m stuck_report "path/to/export.csv"                      # counts days from today
python -m stuck_report "path/to/export.csv" --as-of 2026-11-30   # for an older export
```

Each run makes a new folder in `output/` with `tracker.xlsx`, `attachments/` (the per-manager files), `drafts/`
(one `.eml` email per manager, filled from `templates/`) and `outbox.json`. Add the manager addresses to
`config.ini` first. With Claude Code, `/stuck-report path/to/export.csv` also saves the drafts to Gmail; with
another assistant, ask it to follow `docs/SAVE_DRAFTS.md`. See `output/sample/` for an example.

Real results contain personal data. Git ignores everything in `output/` except the sample.

Design and rules: [CLAUDE.md](CLAUDE.md).
