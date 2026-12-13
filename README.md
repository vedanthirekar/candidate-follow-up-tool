# Stuck-candidate report

Give it your candidate export. It finds everyone who is stuck, says why, and prepares an email to each hiring
manager with their own list attached. It never sends anything.

## Set up once

1. Install [Python](https://www.python.org/downloads/) 3.10 or newer.
2. In this folder, run `pip install -r requirements.txt`.
3. Open `config.ini` and add your name and email, and each hiring manager's email address. The export doesn't
   include addresses, and Claude can only save a draft to Gmail if it has one.

## Run it

```
python -m stuck_report "path/to/export.csv"
```

Waiting days are counted up to today. For an older export, add the date it was made: `--as-of 2026-11-30`.

**With Claude Code**, type `/stuck-report path/to/export.csv`. If Gmail is connected, the drafts are saved there too.
**With another assistant**, ask it to follow `docs/SAVE_DRAFTS.md`.

The assistant only copies finished drafts across. The rules and the wording are fixed, so the same file always gives
the same result.

## What you get

A new folder in `output/` each time:

| File | Use |
|---|---|
| `tracker.xlsx` | Your overview: a summary, a sheet per manager, Unassigned, all candidates, and Data Review |
| `drafts/` | One email per manager, opens in a mail app |
| `attachments/` | The sheet attached to each email |
| `outbox.json` | The same drafts, for an assistant to copy into Gmail |

See `output/sample/` for an example made from the sample export.

**Start with the Data Review sheet.** It lists rows the tool wouldn't guess about, such as a missing date or two
rows that disagree. Rows marked "Yes" under "Left out of emails" aren't in any manager's email until you correct
the export and run it again.

## Who counts as stuck

| Situation | Stuck after |
|---|---|
| Still "New candidate" but already has a score | at once |
| Still "Send Assessment" but already has a score | more than 7 days |
| Finished the assessment, nobody has called | more than 7 days |
| Invited to interview, never booked | more than 7 days |
| Offer unanswered | more than 7 days |
| Any other open status that hasn't moved | more than 7 days |

Change any of these in `config.ini`. The email wording is in `templates/`.

## Good to know

- "Status Date" is read as the day the status last changed.
- Misspelled manager names count as different people. Check the manager list on the Summary sheet.
- Real results contain personal data. Git ignores everything in `output/` except the sample.

Tests: `python -m pytest -q`. Design and rules for developers: [CLAUDE.md](CLAUDE.md).
