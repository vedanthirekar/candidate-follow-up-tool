"""Read a candidate export into clean applications.

This module has no opinion on who is stuck. Anything it can't read with certainty is marked,
never guessed, and every row read is either kept or counted as merged.
"""
import csv
import io
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

COLUMNS = {
    "name": "Candidate Name",
    "email": "Email",
    "job": "Job Title",
    "manager": "Hiring Manager",
    "status": "Status",
    "date": "Status Date",
    "score": "Assessment Score",
}
REQUIRED = ("job", "manager", "status", "date")
BLANKS = {"n/a", "#n/a", "none", "null", "-", "--", "?", "tbd"}

NO_DATE = "No status date"
BAD_DATE = "Unreadable date"
UNCLEAR_DATE = "Day and month order unclear"


class InputError(Exception):
    """The file can't be used. The message is shown to the user as it is.

    columns: for a missing column, each required column with whether the file has it; otherwise None.
    """

    def __init__(self, message: str, columns: list[tuple[str, bool]] | None = None):
        super().__init__(message)
        self.columns = columns


@dataclass
class Application:
    row: int
    name: str
    email: str
    job: str
    manager: str
    status: str
    raw_date: str
    status_date: date | None
    date_problem: str
    alt_date: date | None
    raw_score: str
    score: float | None
    person: str
    held: bool = False


@dataclass
class Issue:
    row: int
    name: str
    job: str
    manager: str
    problem: str
    value: str
    fix: str
    held: bool


@dataclass
class ParseResult:
    rows_read: int
    applications: list[Application]
    issues: list[Issue]
    merged: int
    ignored_columns: list[str]
    notes: list[str]


def key(text: str) -> str:
    """Comparison form: ignores case and treats spaces, hyphens and underscores alike."""
    return re.sub(r"[\s_-]+", " ", text).strip().casefold()


def issue(app: Application, problem: str, value: str, fix: str, held: bool) -> Issue:
    return Issue(app.row, app.name or app.email, app.job, app.manager, problem, value, fix, held)


def parse_file(path, aliases: dict[str, list[str]] | None = None, date_order: dict[str, str] | None = None) -> ParseResult:
    records = _records(_read_text(Path(path)))
    if not records:
        raise InputError("The file is empty.")
    (_, header), *rows = records
    columns, ignored, notes = _match_columns(header, aliases or {})
    if not rows:
        raise InputError("The file has column headings but no candidates.")

    issues: list[Issue] = []
    apps = [_application(number, cells, columns, len(header), issues) for number, cells in rows]
    _resolve_dates(apps, date_order or {})
    for field in ("manager", "job", "status"):
        _unify_spelling(apps, field)
    _identify_people(apps)
    apps, merged = _resolve_repeats(apps, issues)
    return ParseResult(len(rows), apps, issues, merged, ignored, notes)


# --- file and columns ------------------------------------------------------

def _read_text(path: Path) -> str:
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        raise InputError(f"Can't find the file: {path}") from None
    except OSError as error:
        raise InputError(f"Can't open {path}: {error.strerror}") from None
    if data.startswith((b"PK\x03\x04", b"\xd0\xcf\x11\xe0")):  # .xlsx, and the older .xls
        raise InputError("This is an Excel file. Open it and save it as CSV first.")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp1252", "latin-1"]
    for encoding in encodings:
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" not in text:  # NULs mean UTF-16 without its marker, or not text at all
            return text
        break
    raise InputError("The file's text can't be read. Save it again as CSV UTF-8.")


def _records(text: str) -> list[tuple[int, list[str]]]:
    """Non-blank rows with their row number as Excel shows it."""
    first = next((line for line in text.splitlines() if line.strip()), "")
    delimiter = max(",;\t", key=first.count)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    records, number = [], 0
    while True:
        number += 1
        try:
            cells = [cell.strip() for cell in next(reader)]
        except StopIteration:
            return records
        except csv.Error as error:
            # An unclosed quote would otherwise swallow every row after it.
            raise InputError(
                f'The file can\'t be read from row {number} on. Look for a stray " mark there. ({error})') from None
        if any(cells):
            records.append((number, cells))


def _match_columns(header, aliases):
    found = defaultdict(list)
    for index, title in enumerate(header):
        found[key(title)].append(index)

    columns, missing = {}, []
    for field, title in COLUMNS.items():
        matches = found.get(key(title)) or [i for alias in aliases.get(field, []) for i in found.get(key(alias), [])]
        matches = sorted(set(matches))
        if len(matches) > 1:
            names = ", ".join(header[i] for i in matches)
            raise InputError(f"More than one column could be {title}: {names}. Keep only one.")
        if matches:
            columns[field] = matches[0]
        elif field in REQUIRED:
            missing.append(title)
    if "name" not in columns and "email" not in columns:
        missing.append("Candidate Name or Email")
    if missing:
        required = [("Candidate Name or Email", "name" in columns or "email" in columns)]
        required += [(COLUMNS[field], field in columns) for field in REQUIRED]
        raise InputError(
            f"Missing column: {', '.join(missing)}. If it has another name in your file, rename that column "
            "heading to the name shown here, save the file as CSV, and try again.", required)

    notes = [f"The file has no {COLUMNS[f]} column." for f in COLUMNS if f not in columns]
    ignored = [title for i, title in enumerate(header) if title and i not in columns.values()]
    return columns, ignored, notes


def _application(number, cells, columns, width, issues) -> Application:
    while len(cells) > width and not cells[-1]:
        cells = cells[:-1]

    def value(field):
        index = columns.get(field)
        text = cells[index] if index is not None and index < len(cells) else ""
        if not text.isascii():  # zero-width spaces and the like would make "Dana Wu" two managers
            text = "".join(c for c in text if unicodedata.category(c) != "Cf")
        text = re.sub(r"\s+", " ", text)
        return "" if text.casefold() in BLANKS else text

    raw_score = value("score")
    app = Application(
        row=number, name=value("name"), email=value("email"), job=value("job"), manager="" if key(value("manager")) == "unassigned" else value("manager"),
        status=value("status"), raw_date=value("date"), status_date=None, date_problem="", alt_date=None,
        raw_score=raw_score, score=_score(raw_score), person="")

    def hold(problem, shown, fix):
        app.held = True
        issues.append(issue(app, problem, shown, fix, True))

    if len(cells) != width:
        hold("Wrong number of cells", f"{len(cells)} cells, expected {width}",
             "Check for a missing or extra comma in this row")
        app.person = f"row {number}"  # the values may be in the wrong columns, so match it to nobody
        return app
    if not app.name and not app.email:
        hold("No name or email", "", "Add the candidate's name or email")
        app.person = f"row {number}"
    if not app.status:
        hold("No status", "", "Add the current status")
    if not app.job:
        hold("No job title", "", "Add the job they applied for")
    if raw_score and app.score is None:
        issues.append(issue(app, "Unreadable score", raw_score, "Enter the score as a number", False))
    return app


def _score(text: str) -> float | None:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*%?", text)
    return float(match[1]) if match else None


# --- dates -----------------------------------------------------------------

_NUMERIC = re.compile(r"(\d{1,2})([-/.])(\d{1,2})\2(\d{4}|\d{2})")
_YEAR_FIRST = re.compile(r"(\d{4})([-/.])(\d{1,2})\2(\d{1,2})")
_TIME = re.compile(r"[T ]\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?\s*([AP]M|Z)?$", re.IGNORECASE)
_WRITTEN = ("%d %b %Y", "%d %b %y", "%d %B %Y", "%d %B %y", "%b %d %Y", "%b %d %y", "%B %d %Y", "%B %d %y")


def _date(year, month, day) -> date | None:
    year = int(year) + 2000 if len(str(year)) == 2 else int(year)
    try:
        return date(year, int(month), int(day)) if year >= 2000 else None
    except ValueError:
        return None


def _readings(text: str) -> tuple[str, date | None, date | None]:
    """(separator, day-first reading, month-first reading). No separator means only one reading exists."""
    text = _TIME.sub("", text.strip())
    if match := _NUMERIC.fullmatch(text):
        first, separator, second, year = match.groups()
        return separator, _date(year, second, first), _date(year, first, second)
    if match := _YEAR_FIRST.fullmatch(text):
        only = _date(match[1], match[3], match[4])
        return "", only, only
    words = re.sub(r"\bsept\b", "sep", re.sub(r"[-/.,\s]+", " ", text), flags=re.IGNORECASE).strip()
    for pattern in _WRITTEN:
        try:
            parsed = datetime.strptime(words, pattern).date()
        except ValueError:
            continue
        only = parsed if parsed.year >= 2000 else None
        return "", only, only
    return "", None, None


def _resolve_dates(apps, date_order: dict[str, str]) -> None:
    """Learn from the clear dates whether each separator means day-first or month-first.

    date_order ("-" -> "day" or "month") is used only for a separator with no clear date in the file.
    """
    readings = {text: _readings(text) for text in {a.raw_date for a in apps if a.raw_date}}
    evidence = defaultdict(set)
    for separator, day_first, month_first in readings.values():
        if day_first and not month_first:
            evidence[separator].add("day")
        elif month_first and not day_first:
            evidence[separator].add("month")

    for app in apps:
        if not app.raw_date:
            app.date_problem = NO_DATE
            continue
        separator, day_first, month_first = readings[app.raw_date]
        if not day_first or not month_first or day_first == month_first:
            app.status_date = day_first or month_first
            app.date_problem = "" if app.status_date else BAD_DATE
        elif (order := evidence[separator] or {date_order.get(separator)}) == {"day"}:
            app.status_date, app.alt_date = day_first, month_first
        elif order == {"month"}:
            app.status_date, app.alt_date = month_first, day_first
        else:
            app.date_problem = UNCLEAR_DATE


# --- people ----------------------------------------------------------------

def _unify_spelling(apps, field) -> None:
    first_seen = {}
    for app in apps:
        value = getattr(app, field)
        if value:
            setattr(app, field, first_seen.setdefault(key(value), value))


def _identify_people(apps) -> None:
    emails_by_name = defaultdict(set)
    for app in apps:
        if app.email and app.name and not app.person:
            emails_by_name[key(app.name)].add(app.email.casefold())
    for app in apps:
        if app.person:
            continue
        known = emails_by_name.get(key(app.name), set())
        if app.email:
            app.person = app.email.casefold()
        elif len(known) == 1:
            app.person = next(iter(known))
        else:
            app.person = f"name {key(app.name)}"


def _resolve_repeats(apps, issues):
    """Merge identical rows for one person and job. If any differ, trust none of them."""
    groups = defaultdict(list)
    for app in apps:
        if app.job and not app.person.startswith("row "):
            groups[app.person, key(app.job)].append(app)

    dropped = set()
    for group in groups.values():
        if len(group) == 1:
            continue
        details = {(key(a.name), key(a.manager), key(a.status), a.status_date or a.raw_date.casefold(),
                    a.raw_score.casefold() if a.score is None else a.score) for a in group}
        if len(details) == 1:
            kept = next((a for a in group if a.email), group[0])
            for extra in (a for a in group if a is not kept):
                dropped.add(extra.row)
                issues.append(issue(extra, "Duplicate row", f"Same as row {kept.row}",
                                    "Nothing needed; counted once", False))
            continue
        for app in group:
            app.held = True
            others = ", ".join(str(a.row) for a in group if a is not app)
            issues.append(issue(app, "Rows disagree", f"{app.status or 'No status'}, {app.raw_date or 'no date'}; see row {others}",
                                "Keep the correct row and delete the rest", True))
    return [a for a in apps if a.row not in dropped], len(dropped)
