"""python -m stuck_report export.csv"""
import argparse
import shutil
import sys
from datetime import date, datetime
from pathlib import Path

from .config import ConfigError, load_config
from .drafts import write_drafts
from .parser import InputError, parse_file
from .rules import BUCKETS, evaluate
from .workbook import write_tracker

ROOT = Path(__file__).resolve().parent.parent


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # names the console can't show must not stop the run
    args = _arguments(argv)
    try:
        config = load_config(args.config)
        report = evaluate(parse_file(args.csv, config.aliases), config.limits, config.closed, args.as_of)
        run_dir = _new_folder(args.out)
        try:
            write_tracker(report, config, Path(args.csv).name, run_dir / "tracker.xlsx")
            drafts = write_drafts(report, config, ROOT / "templates", run_dir)
        except BaseException:
            shutil.rmtree(run_dir, ignore_errors=True)  # never leave a half-finished report behind
            raise
    except (InputError, ConfigError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 2
    _print_summary(report, drafts, run_dir)
    return 0


def _arguments(argv):
    def day(text):
        try:
            return datetime.strptime(text, "%Y-%m-%d").date()
        except ValueError:
            raise argparse.ArgumentTypeError(f"'{text}' is not a date like 2026-11-30") from None

    parser = argparse.ArgumentParser(
        prog="python -m stuck_report", description="Find stuck candidates and draft an email to each hiring manager.")
    parser.add_argument("csv", help="the candidate export")
    parser.add_argument("--as-of", type=day, default=date.today(), metavar="YYYY-MM-DD",
                        help="count waiting days up to this date (default: today)")
    parser.add_argument("--config", default=ROOT / "config.ini", help="settings file (default: config.ini)")
    parser.add_argument("--out", help="folder to create for the results (default: output/<date and time>)")
    return parser.parse_args(argv)


def _new_folder(requested) -> Path:
    if requested:
        path = Path(requested)
        if path.exists():
            raise InputError(f"The folder {path} already exists. Choose a new one.")
    else:
        base = ROOT / "output" / f"{datetime.now():%Y-%m-%d_%H%M%S}"
        path, number = base, 2
        while path.exists():
            path, number = base.with_name(f"{base.name}_{number}"), number + 1
    try:
        path.mkdir(parents=True)
    except OSError as error:
        raise InputError(f"Can't create the folder {path}: {error.strerror}") from None
    return path


def _print_summary(report, drafts, run_dir) -> None:
    counts = ", ".join(f"{report.count(bucket)} {bucket.lower()}" for bucket in BUCKETS)
    print(f"{report.rows_read} rows as of {report.as_of:%d %b %Y}: {counts}, {report.merged} merged")
    for manager in [*report.managers(), ""]:
        print(f"  {manager or 'Unassigned'}: {len(report.stuck_for(manager))} stuck")
    if report.issues:
        print(f"  {len({i.row for i in report.issues})} rows to check on the Data Review sheet")
    for draft in drafts:
        if draft["needs_recipient"]:
            print(f"  No email address for: {draft['for']}. Add it to config.ini to save this draft to Gmail.")
    print(f"Tracker: {run_dir / 'tracker.xlsx'}")
    print(f"Drafts:  {run_dir / 'drafts'} ({len(drafts)}, not sent)")


if __name__ == "__main__":
    sys.exit(main())
