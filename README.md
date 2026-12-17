# Candidate follow-up report

Give it your candidate export. It finds every candidate who needs follow-up and says why. You get a tracker for yourself and one
Excel file for each hiring manager to send them. Nothing is uploaded or emailed.

## For the office manager

You need only one file, `follow-up-report.html` (it's in the `dist` folder here). Save it somewhere easy to find, such
as your desktop.

1. Double-click `follow-up-report.html`. It opens in your web browser and gets ready in a few seconds. Use Chrome or
   Edge, which are the browsers it has been tested in. You need to be online.
2. Drop your exported CSV file onto the page, or click to choose it.
3. Click **Run report**.
4. Download each manager's file and attach it to your email to them. **Full tracker .xlsx** is your own
   overview, and **All manager files .zip** gets all the files at once.

Your file never leaves your computer: the page does all its work inside your browser. The same file and date
always give the same answer, and no AI is used.

**Start with the Data Review sheet** in `tracker.xlsx` (it's also in `unassigned.xlsx`). It lists rows the tool
wouldn't guess about, such as a missing date or two rows that disagree. Rows marked "Yes" under "Left out of
manager files" aren't in any manager's file until you correct them in your hiring system and run the next export.

### Who needs follow-up

A candidate is overdue, and goes in their manager's file, when:

| Situation | Overdue after |
|---|---|
| Still "New candidate" but already has a score | at once |
| Still "Send Assessment" but already has a score | more than 7 days |
| Finished the assessment, nobody has called | more than 7 days |
| Invited to interview, never booked | more than 7 days |
| Offer unanswered | more than 7 days |
| Any other open status that hasn't moved | more than 7 days |

Change these in step 3 on the page. Your changes are kept in that browser.

A status the page doesn't know, such as "Archived" or "On Hold", is held back and listed on the Data Review
sheet. If it means the candidate is finished, add it to **Finished statuses**. If it's an open stage, add it to
**Other open statuses**, and it follows the "any other open status" limit.

### Good to know

- "Status Date" is read as the day the status last changed. A wait of more than a year is held back, because it's
  more likely a mistyped year.
- If you save the CSV again after choosing it, choose it again before you click **Run report**.
- Misspelled manager names count as different people. Check the manager list on the Summary sheet.
- Waiting days are counted up to today. For an older export, change "Count waiting days up to".

## For developers

```
pip install -r requirements.txt
python -m pytest -q
python web/build.py        # rebuild dist/follow-up-report.html after any change to stuck_report/, web/ or config.ini
```

The page runs the Python package in `stuck_report/` in the browser with [Pyodide](https://pyodide.org). `web/build.py` puts the
package, the pinned openpyxl wheels and the `[limits]`, `[statuses]`, `[dates]` and `[columns]` sections of `config.ini` into
one HTML file. `config.ini` holds the defaults the page starts with. A test fails if `dist/` is out of date.
`web/page.html` is only the template and won't run if opened; always open or hand over `dist/follow-up-report.html`.

Never commit a real export or the files made from one: they hold candidates' names, emails and scores.

Design and rules: [CLAUDE.md](CLAUDE.md).
