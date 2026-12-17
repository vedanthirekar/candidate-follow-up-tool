# Stuck-candidate report as a single web page: design

Status: approved 2026-12-15. Builds on [the stuck-report design](2026-12-12-stuck-report-design.md), whose rules are unchanged.
**Update 2026-12-16:** the command line and its email add-on were removed. The page is the whole product, and the
"CLI keeps making email drafts" call below no longer applies.
**Update 2026-12-16, later:** Gmail drafts and an LLM-written covering email were cancelled. "Room for later" and
"Adding features later" below are kept only as a record. The page file is now `dist/follow-up-report-tool.html`, and the
page and files say "needs follow-up" and "overdue" instead of "stuck".

## Context

The client is an office manager with no technical background. We are going with option A: a page where they
pick their exported CSV and get back one Excel file per hiring manager, plus the full tracker. The whole thing,
setup included, must take a first-time user **under 10 minutes**. There is no AI anywhere, and no email drafting
on the page. The design must still leave room for Gmail or an LLM to be added later.

**Your two options, checked:** you described both correctly.
- **Local website** (clone the repo, create an environment, start the app): the work happens on their own
  computer, but they need Python, a terminal, and to start a server before every use. For a non-technical user
  that misses the 10-minute rule on day one and is fragile after that. Not chosen.
- **One HTML file** (chosen): they double-click it and it opens in their browser. All processing happens in the
  browser. There is no hosting, no install and no server, and the CSV never leaves their computer.
  - One catch: the page loads Pyodide, a Python engine for the browser (about 10 MB, from a public CDN), when it
    opens. So it needs an internet connection, but their file is never uploaded.
  - The same file could later go on a link (GitHub Pages) with no changes.

**Why this is mostly packaging:** the tested Python (parser, rules, settings, Excel) runs unchanged inside the
browser through Pyodide, with openpyxl as one of its built-in packages. Every function takes file paths, and
Pyodide gives the page an in-memory file system. Nothing gets rewritten in JavaScript, and the 135 existing tests
keep guarding the same code the client runs.

## What stays, what changes

| Stays as it is | Changes |
|---|---|
| `parser.py`, `rules.py`, `config.py`, the three promises, all stuck and review rules | The per-manager Excel files move from `drafts.py` into `workbook.py`, so the page can make them without emails |
| `write_tracker` and the sheet layout | New `stuck_report/web.py`: the one function the page calls |
| CLI, with its `.eml` drafts and `outbox.json` | New `web/page.html` (the page) and `web/build.py` (puts everything into one file) |
| All 135 tests and `output/sample/` | New `dist/stuck-report.html`: the file the client gets |
| `docs/SAVE_DRAFTS.md`, the Claude command, templates | These become the optional **email add-on** (used by the CLI only); the README and CLAUDE.md say so |

## What the client does (target: under 2 minutes on first use)

1. Double-click `stuck-report.html`. It opens in Chrome or Edge (the tested browsers; Firefox and Safari are untested) and shows "Getting ready…"
   for about 10–20 seconds the first time.
2. Drag the CSV onto the page, or click **Choose file**. The "Count days up to" date defaults to today.
3. Click **Find stuck candidates**.
4. Read the summary and download what's needed.

```
 Stuck candidate report                              Count days up to [2026-12-15]
 ┌───────────────────────────────────────────────┐
 │  Drop your exported CSV here, or Choose file  │   ▸ Settings (days before "stuck")
 └───────────────────────────────────────────────┘
 [ Find stuck candidates ]

 47 rows read, as of 15 Dec 2026: 32 stuck · 9 held back · 4 closed · 1 on track · 1 merged
   Dana Wu        16 stuck    [Download dana-wu.xlsx]
   Mike Torres     7 stuck    [Download mike-torres.xlsx]
   Unassigned      9 stuck    [Download unassigned.xlsx]   (includes the 21 rows to check)
 [Download tracker.xlsx]   [Download everything (.zip)]
 ▸ How this works · Your file stays on this computer
```

- **Settings panel** (collapsed): the six day limits and the closed statuses, which replace editing
  `config.ini`. Values are kept in the browser for next time and can be reset to the defaults.
- **Errors:** the existing plain messages (empty file, missing column, stray quote, bad setting) appear in a red
  box with nothing to download. Any unexpected error says "Something went wrong" and shows the details to pass
  on.
- **Zip:** `stuck-report-2026-12-15.zip` contains `tracker.xlsx` and `for-managers/<name>.xlsx`.

## Design

**`stuck_report/workbook.py`**
- Add `write_manager_files(report, folder) -> list[ManagerFile]`.
  - `ManagerFile` is a frozen dataclass: `manager: str` ("" for Unassigned), `label: str`, `slug: str`,
    `path: Path`, `stuck: int`.
  - It writes one file per manager with anyone stuck.
  - It writes `unassigned.xlsx` if anyone with no manager is stuck, or if there is anything to review.
- `_slug` moves here from `drafts.py`.
- These are the same rules `write_drafts` uses today, so `drafts.py` now calls this function instead of
  `write_people` and the output layout doesn't change.

**`stuck_report/web.py`**
- Pure Python with no browser imports, so CPython tests can run it.

```python
@dataclass(frozen=True)
class PageResult:
    summary: dict            # rows_read, as_of, counts per bucket, merged, review_rows,
                             # managers: [{label, slug, stuck}]
    files: dict[str, bytes]  # "tracker.xlsx", "for-managers/<slug>.xlsx"
    zip_name: str
    zip_bytes: bytes

def build_outputs(csv_bytes: bytes, filename: str, as_of: date,
                  limits: dict[str, int] | None = None, closed: list[str] | None = None) -> PageResult
```

- How it works:
  - Write the bytes to a temporary folder.
  - Build a `config.ini` from the default settings plus the page's settings, then call `load_config`. The page
    gets the same validation and messages as the CLI.
  - Call `parse_file`, then `evaluate`, `write_tracker` and `write_manager_files`.
  - Read the files back and zip them with `zipfile`.
- `InputError` and `ConfigError` are raised with their messages unchanged.

**`web/page.html` and `web/build.py`**
- `python web/build.py` writes `dist/stuck-report.html`. It inlines:
  - every `stuck_report/*.py` (all modules, found by listing the folder),
  - the `[limits]`, `[statuses]` and `[columns]` sections of `config.ini`.
- It **never** copies `[managers]` or `[office_manager]`. Your local `config.ini` currently has a personal
  address there, and the HTML is meant to be shared.
- The page:
  - Loads one pinned Pyodide version from jsDelivr (314.0.8, the current release on 2026-12-15).
  - openpyxl is **not** one of Pyodide's built-in packages (checked in its package list), so its wheel and
    et_xmlfile's are kept in `web/vendor/` and written into the page. This pins their versions and means the page
    needs nothing from PyPI.
  - Writes the modules into Pyodide's in-memory file system and calls `build_outputs`.
  - Offers downloads as Blob links. JavaScript only handles the page and passes data back and forth; it makes no
    decisions.
- **Large files:** Python runs in a Web Worker started from a Blob, so the page stays responsive. If the browser
  refuses a worker for a double-clicked file, it falls back to running on the page with a "this can take a
  minute" note.
- No analytics, no other network calls, and no form posts.

**Built file is committed:** `dist/stuck-report.html` holds no personal data and is the thing we hand over. A
test fails if it is out of date with the code.

**Room for later:** `build_outputs` returns the report data, so add-ons attach after it without touching the
rules:
- Gmail drafts through Google sign-in on the page.
- An LLM writing the covering email.
- The existing `.eml` add-on.

None are built now.

## Adding features later

| Feature | Where it attaches | What it would need |
|---|---|---|
| Gmail drafts | After `build_outputs`, in the page | Google sign-in in the page and a Google Cloud project; `gmail.compose` is a restricted scope, so an app outside one organisation needs Google's verification |
| Covering email written by an LLM | After `build_outputs` | An API key or the client's own assistant; it may only word the email, never decide who is stuck |
| `.eml` drafts on the page | `drafts.write_drafts` already exists | Running it in `build_outputs` and adding the files to the zip |

## Build steps (branch `web-page`, cut from `stuck-report`)

Before code: save this as `docs/superpowers/specs/2026-12-15-web-page-design.md`, then write the task plan with
superpowers:writing-plans as `docs/superpowers/plans/2026-12-15-web-page.md`, and run it inline
(superpowers:executing-plans). Your uncommitted change to `config.ini` is left alone and never committed.

1. **Move per-manager files into `workbook.py`.** This is a refactor with no test-first, per the testing policy.
   The whole existing suite must stay at 135 passing with the same attachment checksums in the CLI tests.
2. **`stuck_report/web.py`**, covered by new end-to-end tests in `tests/test_end_to_end.py` on the existing
   fixtures:
   - **Sample, as of 2026-12-12:** the summary shows 32 stuck (Dana 16, Mike 7, Unassigned 9) and 21 review
     rows. The files are `tracker.xlsx` plus 3 manager files. Each manager file holds only their own people.
   - **Settings:** `limits={"any_other_status": 30, ...}` changes the counts the same way the config test does.
     A negative or non-numeric limit raises `ConfigError`.
   - **Bad input:** empty, header-only and missing-column files raise `InputError` with the CLI's messages and
     produce no files.
   - **Messy file:** the same stuck and held rows as the CLI test.
   - **Zip:** it opens, and its contents equal `files`.
3. **`web/page.html` and `web/build.py`**, built into `dist/stuck-report.html`. Tests:
   - The built page contains every module in `stuck_report/`.
   - It contains no `[managers]` or `[office_manager]` text.
   - The committed `dist` file equals a fresh build.
4. **Docs:**
   - README: a new top section "For the office manager" with 4 steps. Developer steps move below it.
   - CLAUDE.md: the page as the main way to use the tool, the code map, and "the page has no AI; email is an
     add-on".
   - The spec.
   - A "How this works" panel on the page itself, so nothing else needs sending to the client.
5. **Final review**, then report rulings and minors, per executing-plans.

## Verification

- `python -m pytest -q`: all old tests plus the new ones pass.
- **In Chrome with the Claude in Chrome extension, opening `dist/stuck-report.html` as a local file:**
  - Load the sample CSV with the date set to 2026-12-12. Expect 32 / 16 / 7 / 9.
  - Download the zip and open `dana-wu.xlsx`: it should show only Dana's 16 people.
  - Time from opening the file to the downloads being ready. **Target: under 2 minutes.**
  - Change a limit in Settings and check that the counts change and stay changed after a reload.
  - Drop `empty.csv` and `missing_column.csv` and check the error messages show.
  - Drop a generated 20,000-row file and note the time. Target: under 2 minutes, with the page staying
    responsive.
  - Check the network panel: no request carries the CSV, only Pyodide's own files.
- Repeat the sample check in Edge, the client's likely default browser on Windows.

## My calls to check

- The **CLI keeps making email drafts**, so the email work isn't thrown away. It is the add-on, and the page
  ignores it.
- **The page needs the internet** to load the Python engine. A fully offline version would mean shipping a folder
  of about 15 MB instead of one file. I'd add that only if the client asks.
- **Settings live in the browser.** If the client switches computers or clears their browser data, the limits go
  back to 7 days.
- Pyodide is pinned to one version and loaded from jsDelivr. A future CDN outage would stop the page from
  loading, and hosting our own copy is the fix if that ever matters.
