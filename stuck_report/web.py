"""The one entry point the web page calls. Pure Python: the page only passes bytes in and shows what comes back."""
import configparser
import io
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .config import ConfigError, load_config
from .parser import InputError, key, parse_file
from .rules import BUCKETS, HELD, evaluate
from .workbook import write_manager_files, write_tracker

SECTIONS = ("limits", "statuses", "dates", "columns")  # the only settings there are; anything else in config.ini is left out
DEFAULT_SETTINGS: str | None = None  # the page's build sets this; otherwise config.ini next to the package is used
MANAGERS_FOLDER = "for-managers"
# The page's reason bar has three parts. Rules 3 and 4 are decided by status alone, so the status says which part.
REASON_GROUPS = {"assessment completed": "no_call", "interview requested": "not_booked"}
STEPS = 4  # read the file, check dates and statuses, sort by manager, build the Excel files


@dataclass(frozen=True)
class PageResult:
    summary: dict
    files: dict[str, bytes]
    zip_name: str
    zip_bytes: bytes


def build_outputs(csv_bytes: bytes, filename: str, as_of: date, limits: dict | None = None,
                  closed: list[str] | None = None, settings: str | None = None, progress=None,
                  open_statuses: list[str] | None = None) -> PageResult:
    """progress(step, detail) is called after each of the STEPS steps, if given."""
    progress = progress or (lambda step, detail: None)
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        settings_file = temp / "Settings"  # errors read "Settings: ..." on the page
        settings_file.write_text(_with_changes(_settings(settings), limits, closed, open_statuses), encoding="utf-8")
        config = load_config(settings_file)

        source = Path(filename.replace("\\", "/")).name or "export.csv"
        csv_file = temp / "input" / source
        csv_file.parent.mkdir()
        csv_file.write_bytes(csv_bytes)
        parsed = parse_file(csv_file, config.aliases, config.date_order)
        progress(1, {"rows": parsed.rows_read})
        report = evaluate(parsed, config.limits, config.closed, as_of, config.open)
        progress(2, {})

        out = temp / "out"
        out.mkdir()
        tracker = f"Full-tracker_{as_of.isoformat()}.xlsx"
        write_tracker(report, source, out / tracker)
        progress(3, {})
        files = {tracker: (out / tracker).read_bytes()}
        written = {}
        for file in write_manager_files(report, out / MANAGERS_FOLDER):
            written[file.manager] = name = f"{MANAGERS_FOLDER}/{file.path.name}"
            files[name] = file.path.read_bytes()
        zip_bytes = _zip(files)
        progress(4, {})

    summary = {
        "file": source,
        "rows_read": report.rows_read,
        "as_of": as_of.isoformat(),
        "tracker": tracker,
        "counts": {bucket: report.count(bucket) for bucket in BUCKETS},
        "held_back": report.count(HELD),
        "merged": report.merged,
        "review_rows": len({i.row for i in report.issues}),
        "managers": sorted((_manager(report, m, written[m]) for m in report.managers() if m in written),
                           key=lambda m: (-m["stuck"], m["label"].casefold())),
        "unassigned": {
            "stuck": len(report.stuck_for("")),
            "file": written.get(""),
            "rows": [{"name": r.app.name or r.app.email, "job": r.app.job, "status": r.app.status,
                      "reason": r.reason, "days": r.days} for r in report.stuck_for("")],
        },
        "review": [{"row": i.row, "name": i.name, "problem": i.problem, "fix": i.fix, "held": i.held}
                   for i in sorted(report.issues, key=lambda i: (not i.held, i.row))],
    }
    return PageResult(summary, files, f"Follow-up_{as_of.isoformat()}.zip", zip_bytes)


def _manager(report, manager: str, file: str) -> dict:
    stuck = report.stuck_for(manager)
    reasons = {"no_call": 0, "not_booked": 0, "other": 0}
    for result in stuck:
        reasons[REASON_GROUPS.get(key(result.app.status), "other")] += 1
    waits = [r.days for r in stuck if r.days is not None]
    return {"label": manager, "file": file, "stuck": len(stuck), "oldest": max(waits, default=None), "reasons": reasons}


def run_for_page(csv_bytes: bytes, filename: str, as_of: str, choices: dict, progress=None) -> dict:
    """What the page receives. Problems with the file or settings come back as a plain message to show."""
    try:
        result = build_outputs(csv_bytes, filename, date.fromisoformat(as_of),
                               choices.get("limits") or None, choices.get("closed"), progress=progress,
                               open_statuses=choices.get("open"))
    except InputError as error:
        columns = [[title, found] for title, found in error.columns] if error.columns else None
        return {"ok": False, "kind": "file", "message": str(error), "columns": columns}
    except ConfigError as error:
        return {"ok": False, "kind": "settings", "message": str(error), "columns": None}
    return {"ok": True, "summary": result.summary, "files": result.files,
            "zip_name": result.zip_name, "zip": result.zip_bytes}


def default_settings(settings: str | None = None) -> dict:
    """The day limits, finished statuses and other open statuses to show in the page's settings form."""
    ini = _parse(_settings(settings))
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "Settings"
        path.write_text(_settings(settings), encoding="utf-8")
        limits = load_config(path).limits
    closed = ini.get("statuses", "closed", fallback="Rejected, Hired, Withdrawn, Offer Accepted, Offer Declined")
    open_statuses = ini.get("statuses", "open", fallback="")
    return {"limits": limits, "closed": [s.strip() for s in closed.split(",") if s.strip()],
            "open": [s.strip() for s in open_statuses.split(",") if s.strip()]}


def settings_from_ini(text: str) -> str:
    """Keep only the sections the page may carry: no names or addresses."""
    source, kept = _parse(text), configparser.ConfigParser(delimiters=("=",), interpolation=None)
    for section in SECTIONS:
        if source.has_section(section):
            kept[section] = dict(source[section])
    out = io.StringIO()
    kept.write(out)
    return out.getvalue()


def _settings(settings: str | None) -> str:
    if settings is not None:
        return settings
    if DEFAULT_SETTINGS is not None:
        return DEFAULT_SETTINGS
    path = Path(__file__).resolve().parent.parent / "config.ini"
    return settings_from_ini(path.read_text(encoding="utf-8-sig")) if path.is_file() else ""


def _with_changes(text: str, limits: dict | None, closed: list[str] | None, open_statuses: list[str] | None = None) -> str:
    ini = _parse(text)
    for name, value in (limits or {}).items():
        if not ini.has_section("limits"):
            ini.add_section("limits")
        ini["limits"][name] = str(value).strip()
    if closed is not None:
        if not any(s.strip() for s in closed):
            raise ConfigError("Settings: list at least one status that means a candidate is finished, such as "
                              "Rejected. Otherwise every rejected candidate would count as overdue.")
        if not ini.has_section("statuses"):
            ini.add_section("statuses")
        ini["statuses"]["closed"] = ", ".join(s.strip() for s in closed if s.strip())
    if open_statuses is not None:
        if not ini.has_section("statuses"):
            ini.add_section("statuses")
        ini["statuses"]["open"] = ", ".join(s.strip() for s in open_statuses if s.strip())
    out = io.StringIO()
    ini.write(out)
    return out.getvalue()


def _parse(text: str) -> configparser.ConfigParser:
    ini = configparser.ConfigParser(delimiters=("=",), interpolation=None)
    try:
        ini.read_string(text)
    except configparser.Error as error:
        raise ConfigError(f"Settings can't be read: {error}") from None
    return ini


def _zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
    return buffer.getvalue()
