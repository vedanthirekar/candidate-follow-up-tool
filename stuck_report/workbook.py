"""Write the office manager's tracker and each manager's own sheet."""
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .parser import key
from .rules import BUCKETS, HELD, STUCK

HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="1F3A5F")
STUCK_FILL = PatternFill("solid", fgColor="FCE8D5")
HELD_FILL = PatternFill("solid", fgColor="FFF6CC")
BOLD = Font(bold=True)

PEOPLE = [("Name", 22), ("Email", 30), ("Job", 22), ("Stage", 22), ("Days waiting", 13), ("Why stuck", 44),
          ("Next step", 48), ("Score", 8), ("Also applied", 68)]
EVERYONE = [("Row", 7), ("Name", 22), ("Email", 30), ("Job", 22), ("Hiring manager", 18), ("Stage", 22),
            ("Status date", 13), ("Days waiting", 13), ("Result", 12), ("Why stuck", 44), ("Next step", 48),
            ("Score", 8), ("Also applied", 68)]
REVIEW = [("Row", 7), ("Candidate", 22), ("Job", 22), ("Hiring manager", 18), ("Problem", 34), ("In the file", 40),
          ("How to fix", 62), ("Left out of emails", 18)]


def write_tracker(report, config, source: str, path) -> None:
    book = Workbook()
    _summary(book.active, report, config, source)
    taken = {"summary", "unassigned", "all candidates", "data review", "history"}
    for manager in report.managers():
        _people(book.create_sheet(_sheet_name(manager, taken)), report, manager)
    _people(book.create_sheet("Unassigned"), report, "")
    _everyone(book.create_sheet("All Candidates"), report)
    _review(book.create_sheet("Data Review"), report)
    book.save(path)


def write_people(report, manager: str, path) -> None:
    """One manager's sheet. With no manager: Unassigned, plus Data Review."""
    book = Workbook()
    sheet = book.active
    sheet.title = _sheet_name(manager, {"history"}) if manager else "Unassigned"
    _people(sheet, report, manager)
    if not manager:
        _review(book.create_sheet("Data Review"), report)
    book.save(path)


@dataclass(frozen=True)
class ManagerFile:
    manager: str  # "" for candidates with no hiring manager
    label: str
    slug: str
    path: Path
    stuck: int


def write_manager_files(report, folder) -> list[ManagerFile]:
    """One file per manager with anyone stuck, then Unassigned if anyone there is stuck or anything needs review."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    files, taken = [], {"unassigned"}
    for manager in report.managers():
        if stuck := report.stuck_for(manager):
            files.append(_manager_file(report, folder, manager, manager, _slug(manager, taken), len(stuck)))
    unassigned = report.stuck_for("")
    if unassigned or report.issues:
        files.append(_manager_file(report, folder, "", "Unassigned", "unassigned", len(unassigned)))
    return files


def _manager_file(report, folder, manager, label, slug, stuck) -> ManagerFile:
    path = folder / f"{slug}.xlsx"
    write_people(report, manager, path)
    return ManagerFile(manager, label, slug, path, stuck)


def _slug(name: str, taken: set[str]) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:60] or "manager"
    slug, number = base, 2
    while slug in taken:
        slug, number = f"{base}-{number}", number + 1
    taken.add(slug)
    return slug


# --- sheets ----------------------------------------------------------------

def _summary(sheet, report, config, source) -> None:
    lines = [
        (["Stuck candidates"], Font(bold=True, size=14)),
        (["Counted as of", f"{report.as_of:%d %b %Y}"], None),
        (["File", source], None),
    ]

    def section(*titles):
        lines.extend([([], None), (titles, BOLD)])

    section("Rows in the file", report.rows_read)
    lines += [([bucket, report.count(bucket)], None) for bucket in BUCKETS]
    lines.append((["Duplicates merged", report.merged], None))

    section("Hiring manager", "Stuck", "Longest wait (days)", "Email address")
    for manager in [*report.managers(), ""]:
        stuck = report.stuck_for(manager)
        address = config.managers.get(key(manager), "") if manager else config.office_email
        lines.append(([manager or "Unassigned (goes to office manager)", len(stuck),
                       stuck[0].days if stuck else None, address or "Missing: add it to config.ini"], None))

    section("Why stuck", "Candidates")
    lines += [(line, None) for line in reason_counts(r for r in report.results if r.bucket == STUCK)]

    section("To review", "Rows")
    lines += [(line, None) for line in Counter(i.problem for i in report.issues).most_common()]

    if report.ignored_columns or report.notes:
        section("About the file")
        if report.ignored_columns:
            lines.append((["Columns not used", ", ".join(report.ignored_columns)], None))
        lines += [([note], None) for note in report.notes]

    sheet.title = "Summary"
    for number, (values, font) in enumerate(lines, 1):
        _put(sheet, number, values, font=font)
    for column, width in zip("ABCD", (44, 24, 20, 34)):
        sheet.column_dimensions[column].width = width


def _people(sheet, report, manager) -> None:
    rows = [[r.app.name, r.app.email, r.app.job, r.app.status, _days(r), r.reason, r.next_step,
             _score(r.app), r.also_applied] for r in report.stuck_for(manager)]
    _table(sheet, PEOPLE, rows)


def _everyone(sheet, report) -> None:
    rows, fills = [], []
    for r in report.results:
        app = r.app
        shown_date = f"{app.status_date:%Y-%m-%d}" if app.status_date else app.raw_date
        rows.append([app.row, app.name, app.email, app.job, app.manager, app.status, shown_date, r.days, r.bucket,
                     r.reason, r.next_step, _score(app), r.also_applied])
        fills.append({STUCK: STUCK_FILL, HELD: HELD_FILL}.get(r.bucket))
    _table(sheet, EVERYONE, rows, fills)


def _review(sheet, report) -> None:
    issues = sorted(report.issues, key=lambda i: (not i.held, i.row))
    rows = [[i.row, i.name, i.job, i.manager, i.problem, i.value, i.fix, "Yes" if i.held else "No"] for i in issues]
    _table(sheet, REVIEW, rows, [HELD_FILL if i.held else None for i in issues])


# --- helpers ---------------------------------------------------------------

def reason_counts(results) -> list[tuple[str, int]]:
    return Counter(r.reason for r in results).most_common()


def _days(result):
    return "Unknown" if result.days is None else result.days


def _score(app):
    return app.raw_score if app.score is None else app.score


def _table(sheet, columns, rows, fills=None) -> None:
    _put(sheet, 1, [title for title, _ in columns], HEADER_FONT, HEADER_FILL)
    for number, row in enumerate(rows):
        _put(sheet, number + 2, row, fill=fills[number] if fills else None)
    for index, (_, width) in enumerate(columns, 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{len(rows) + 1}"


def _put(sheet, row, values, font=None, fill=None) -> None:
    for column, value in enumerate(values, 1):
        cell = sheet.cell(row, column)
        if isinstance(value, str):
            cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
            cell.data_type = "s"  # text from the file must never run as a formula
        else:
            cell.value = value
        if font:
            cell.font = font
        if fill:
            cell.fill = fill


def _sheet_name(name: str, taken: set[str]) -> str:
    """A name Excel accepts: at most 31 characters, none of []:*?/\\, and unique."""
    clean = ILLEGAL_CHARACTERS_RE.sub("", "".join(" " if c in "[]:*?/\\" else c for c in name)).strip(" '") or "Manager"
    candidate, number = clean[:31], 2
    while candidate.casefold() in taken:
        suffix = f" ({number})"
        candidate, number = clean[:31 - len(suffix)] + suffix, number + 1
    taken.add(candidate.casefold())
    return candidate
