# Stuck candidate report · UI spec (Sage + forest workspace)

Design reference for restyling `stuck-report.html`. Pair this with `stuck-report-ui-reference.html`, which has the finished markup, CSS tokens and every screen state. Use the switcher in its bottom-right corner to preview them.

## Prompt for Claude Code

> Restyle `stuck-report.html` to match `stuck-report-ui-reference.html` and this spec. Keep every piece of existing logic: Pyodide loading, CSV parsing, the stuck rules and their localStorage persistence, and the Excel/zip generation. Replace only the markup and CSS, and wire the existing events to the UI states listed under "States". Copy the CSS variables and component classes from the reference file as-is. Delete the dev state switcher. Where the reference shows sample data, render real values from the pipeline (see "Data the UI needs"). If something the UI needs isn't computed yet (per-manager reason counts, progress steps), add it to the pipeline without changing how the results themselves are calculated.

## Layout

A two-pane workspace.

- **Sidebar** (left, 320–360px, white, right border): the app name, then three numbered setup steps (1 Export, 2 Count waiting days up to, 3 Stuck after (days)), then the Run button, then a "How this works" link. The day limits are always visible; that is the core idea of this layout.
- **Main** (fills the rest, page background `--page`): changes with the state. It shows the empty explainer, progress, the error, or the results.
- **≤760px:** the panes stack. In the results state the whole setup collapses into a one-line summary card with an **Edit** button that expands it. The manager table switches to cards (`.mgr-table` is hidden, `.mgr-cards` shown). The two download buttons sit side by side at half width each.

## Tokens

| Token | Value | Use |
|---|---|---|
| `--page` | `#F3F2EC` | App background |
| `--surface` | `#FFFFFF` | Sidebar, cards, tables, inputs |
| `--file-bg` | `#FAFBF7` | Drop zone, chosen-file card |
| `--tint` | `#EEF3EC` | Loading banner, "Found" badge, icon tiles |
| `--ink` | `#1E2A1E` | Primary text, dark button, active tab underline |
| `--ink-2` | `#3B463A` | Body text in tables and paragraphs |
| `--ink-3` | `#545E52` | Inactive tabs, legend |
| `--muted` | `#61695F` | Captions, hints, table headers |
| `--border` | `#E3E5DD` | Card and pane borders |
| `--line` | `#ECEEE6` | Table row dividers |
| `--input-border` | `#D6D9CF` | Inputs, secondary buttons, chips |
| `--dashed` | `#C9CDC0` | Drop zone and file card dashed border |
| `--track` | `#EEF0E8` | Bar track, disabled button |
| `--accent` | `#3F6B3A` | Primary button, links, reason bar segment 1 |
| `--accent-hover` | `#2C4C29` | Hover and pressed state |
| `--accent-2` | `#86A57F` | Reason bar segment 2 |
| `--accent-3` | `#C5D6BF` | Reason bar segment 3 |
| `--warn-*` | bg `#FFFBEB`, border `#FDE68A`, chip `#FEF3C7`, text `#78350F`, icon `#B45309`, number `#92400E` | Held-back rows, oldest-wait highlight |
| `--err-*` | bg `#FEF2F2`, border `#FECACA`, text `#7F1D1D`, icon `#B91C1C` | Rejected file |

Radii: 6 (number inputs, badges), 8 (buttons, inputs), 10 (file card, callouts), 12 (tables, cards), 14 (progress card), 999 (chips).

## Type

- **Inter** for the UI. **IBM Plex Mono** for every number (counts, days, dates, row numbers) so the columns line up.
- Page title 22/700 (empty state hero 26/700). Section captions 11/600, uppercase, 0.06em letter spacing, `--muted`. Body 13–14. Table headers 11/600, uppercase.
- Body text never goes below 12px. Every text/background pair meets 4.5:1.

## States

Set one state on `<body data-state="…">`. Elements carry `data-show="state1 state2"`, and `setState(s)` in the reference toggles them.

| State | When | Sidebar | Main |
|---|---|---|---|
| `empty` | Page load; also after Replace | Loading banner while Pyodide loads (hide it once ready); drop zone; Run disabled | Hero "See who is stuck, and why" plus three cards describing the output files |
| `running` | Run clicked | Chosen-file card; Run shows "Working…" with a spinner, disabled | Progress card: a bar plus 4 steps (Read N rows → Checked dates and statuses → Sorting candidates by manager → Building the Excel files) |
| `error` | The file can't be used (missing required columns, not a CSV, empty) | Red file card, "Can't use this file · Choose another"; Run disabled | `role="alert"` box: the headline names the problem, then a table of required columns marked Found or Missing, then "Choose another file" |
| `results` | The run finished | Chosen-file card; Run enabled so they can re-run after changing the date or rules | Header plus downloads, 3 tabs (below) |

The "How this works" side sheet opens over any state (scrim plus a 440px right panel). It closes on ✕, on a scrim click and on Esc, and returns focus to the link that opened it.

The Run button should become enabled as soon as Pyodide is ready **and** a file is chosen. Choosing a file does not run the report on its own.

## Results screen

**Header:** "{stuck} candidates are stuck", with a subline of "Across {managers} hiring managers · {unassigned} unassigned · {heldBack} rows held back · counted to {date}". Actions on the right: **Full tracker .xlsx** (secondary) and **All manager files .zip** (dark).

**Tabs** (`role="tablist"`, arrow keys move between tabs):

1. **By manager {n}:** a table with Manager, Stuck by reason (a stacked bar), Total, Oldest, and a Download link. Sort by Total, descending. The bar's three segments are: Assessment done, no call / Interview never booked / everything else. The legend sits under the table. Below it goes the amber callout "{heldBack} rows were held back… Open Data review", which switches to tab 3. Hide the callout when heldBack is 0.
2. **Unassigned {n}:** an intro line, then a table with Candidate, Job, Status, Why stuck, Waiting.
3. **Data review {n}** (the number is amber): an intro line, filter chips by problem type ("All", then one chip per problem type that occurs, with its count), then a table with Row, Candidate, Problem (amber badge), How to fix. Put "Copy this list" at the bottom (it copies the rows as plain text to the clipboard).

Empty tabs: show a single line, for example "No unassigned candidates." Keep the tab visible with a count of 0.

## Data the UI needs from the pipeline

- File name and row count.
- Totals: stuck, number of managers, unassigned, held back.
- For each manager: name, stuck count, oldest wait in days, counts by reason (at least no-call, not-booked and other), and a blob URL for their file.
- Unassigned rows: candidate, job, status, reason, days waiting.
- Held-back rows: source row number, candidate, problem type, fix text.
- Required columns found or missing (for the error state).
- Progress callbacks for the 4 steps (or at least start, end and error).

## Copy

Keep the existing wording where it exists. New strings:

- Sidebar subline: "Local only · your file never leaves this computer"
- Loading: "Getting ready. The first time can take up to a minute."
- Drop zone: "Drop your CSV here" / "or click to choose the export from your hiring system"
- Empty hero: "See who is stuck, and why" / "Choose your export on the left. In a few seconds you get these files, ready to send."
- Error: "This file is missing {n} columns" / "The report needs these columns to work. Export again from your hiring system with them turned on, then choose the new file."
- Unassigned intro: "Stuck candidates with no hiring manager on file. These are for you to route. They are also on the Unassigned sheet of the full tracker."
- Data review intro: "These rows were left out because the page won't guess. Fix each one in your hiring system, then run the next export."

## Accessibility

- Every input has a `<label>`. The file input stays a real `<input type="file">` inside the drop zone label, so keyboard users and screen readers can reach it.
- Use real `<button>` and `<a download>` elements, never clickable divs. Icon-only buttons get an `aria-label`.
- The progress card is `role="status" aria-live="polite"`, the error box is `role="alert"`, and the sheet is `role="dialog" aria-modal="true"`.
- Each reason bar has an `aria-label` that reads out its split.
- A visible focus ring: `2px solid var(--accent)`, offset 2px.
- Spinners stop under `prefers-reduced-motion`.
- Touch targets are at least 44px tall.

## Notes and assumptions

- All names and numbers in the mocks are sample data.
- The column names on the error screen are examples. Use the parser's real required columns.
- The reason bar and its legend assume three groups. If you'd rather show all six reasons, extend the palette in the same green ramp and keep the legend in sync.
- Design canvas with every state, clickable: https://claude.ai/artifact/XU6fSSUSubLjb7hRx72JKw (open the "Final · Sage + forest" page and press Play).
