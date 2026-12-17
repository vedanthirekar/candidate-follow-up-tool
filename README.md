# Candidate follow-up report

Shows which candidates need follow-up and why, and makes a file for each hiring manager.

## What you need

- The file **`follow-up-report-tool.html`**. There are two ways to get it:
  1. Open [`dist/follow-up-report-tool.html`](dist/follow-up-report-tool.html) in this repo and click the
     **Download raw file** button (top right of the file).
  2. Right-click
     [this link](https://github.com/vedanthirekar/candidate-follow-up-tool/raw/main/dist/follow-up-report-tool.html)
     and choose **Save link as**.

  Save it somewhere easy to find, such as your desktop.
- **Chrome or Edge**, and an internet connection.
- Your candidate export, saved as a **CSV** file.

Nothing to install. Your file stays on your computer and is never uploaded.

## How to use it

1. Double-click **`follow-up-report-tool.html`**. It opens in your browser.
2. Drop your CSV file onto the page, or click to choose it.
3. Click **Run report**.
4. Download the files:
   - **One file per hiring manager.** Attach each one to your email to that manager.
   - **Full tracker**: your own overview of every candidate.
   - **All manager files (.zip)**: every file at once.

## Good to know

- **Check the Data Review sheet first** (it's in the full tracker). It lists rows the report wasn't sure about,
  such as a missing date, and how to fix each one in your hiring system.
- **If a status isn't recognised**, add it under **Finished statuses** or **Other open statuses** in step 3 on the
  page, then run the report again.
- **To change how many days count as overdue**, use step 3 on the page. Your changes are remembered.
- **If you edit and save the CSV**, choose it again before clicking **Run report**.

## The rest of this repo

You only need `dist/follow-up-report-tool.html`. Everything else is for developers: the code that does the work,
its tests, a fictional sample export and the design notes. [CLAUDE.md](CLAUDE.md) explains how it fits together.

- [DONE.md](DONE.md) has the definition of done and of a stuck candidate, plus the two main questions I would ask
  the client so the product fits them better.
- [TESTING.md](TESTING.md) shows how the tool was checked against normal and messy files.
- [next-steps.md](next-steps.md) covers what to build next, and how much of this can be reused for other
  customers.
- [raw-agent-session-log.jsonl](raw-agent-session-log.jsonl) is the raw, unedited Claude Code session log from the
  build.
