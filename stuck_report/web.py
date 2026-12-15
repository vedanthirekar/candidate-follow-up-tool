"""The one entry point the web page calls. Pure Python: the page only passes bytes in and shows what comes back."""
import configparser
import io
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .config import ConfigError, load_config
from .parser import InputError, parse_file
from .rules import BUCKETS, evaluate
from .workbook import write_manager_files, write_tracker

SECTIONS = ("limits", "statuses", "columns")  # never managers or office_manager: the page is shared
DEFAULT_SETTINGS: str | None = None  # the page's build sets this; otherwise config.ini next to the package is used
MANAGERS_FOLDER = "for-managers"
# The command's advice for a renamed column points at config.ini, which the page's user never sees.
COLUMN_ADVICE = ("add that name under [columns] in config.ini.",
                 "rename that column heading in the file to the name shown here, save it as CSV, and try again.")


@dataclass(frozen=True)
class PageResult:
    summary: dict
    files: dict[str, bytes]
    zip_name: str
    zip_bytes: bytes


def build_outputs(csv_bytes: bytes, filename: str, as_of: date, limits: dict | None = None,
                  closed: list[str] | None = None, settings: str | None = None) -> PageResult:
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        settings_file = temp / "Settings"  # errors read "Settings: ..." on the page
        settings_file.write_text(_with_changes(_settings(settings), limits, closed), encoding="utf-8")
        config = load_config(settings_file)

        source = Path(filename.replace("\\", "/")).name or "export.csv"
        csv_file = temp / "input" / source
        csv_file.parent.mkdir()
        csv_file.write_bytes(csv_bytes)
        report = evaluate(parse_file(csv_file, config.aliases), config.limits, config.closed, as_of)

        out = temp / "out"
        out.mkdir()
        write_tracker(report, config, source, out / "tracker.xlsx")
        files = {"tracker.xlsx": (out / "tracker.xlsx").read_bytes()}
        managers = []
        for file in write_manager_files(report, out / MANAGERS_FOLDER):
            name = f"{MANAGERS_FOLDER}/{file.path.name}"
            files[name] = file.path.read_bytes()
            managers.append({"label": file.label, "file": name, "stuck": file.stuck})

    summary = {
        "rows_read": report.rows_read,
        "as_of": as_of.isoformat(),
        "counts": {bucket: report.count(bucket) for bucket in BUCKETS},
        "merged": report.merged,
        "review_rows": len({i.row for i in report.issues}),
        "managers": managers,
    }
    return PageResult(summary, files, f"stuck-report-{as_of.isoformat()}.zip", _zip(files))


def run_for_page(csv_bytes: bytes, filename: str, as_of: str, choices: dict) -> dict:
    """What the page receives. Problems with the file or settings come back as a plain message to show."""
    try:
        result = build_outputs(csv_bytes, filename, date.fromisoformat(as_of),
                               choices.get("limits") or None, choices.get("closed"))
    except (InputError, ConfigError) as error:
        return {"ok": False, "message": str(error).replace(*COLUMN_ADVICE)}
    return {"ok": True, "summary": result.summary, "files": result.files,
            "zip_name": result.zip_name, "zip": result.zip_bytes}


def default_settings(settings: str | None = None) -> dict:
    """The day limits and closed statuses to show in the page's settings form."""
    ini = _parse(_settings(settings))
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "Settings"
        path.write_text(_settings(settings), encoding="utf-8")
        limits = load_config(path).limits
    closed = ini.get("statuses", "closed", fallback="Rejected, Hired, Withdrawn, Offer Accepted, Offer Declined")
    return {"limits": limits, "closed": [s.strip() for s in closed.split(",") if s.strip()]}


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


def _with_changes(text: str, limits: dict | None, closed: list[str] | None) -> str:
    ini = _parse(text)
    for name, value in (limits or {}).items():
        if not ini.has_section("limits"):
            ini.add_section("limits")
        ini["limits"][name] = str(value).strip()
    if closed is not None:
        if not any(s.strip() for s in closed):
            raise ConfigError("Settings: list at least one status that means a candidate is finished, such as "
                              "Rejected. Otherwise every rejected candidate would count as stuck.")
        if not ini.has_section("statuses"):
            ini.add_section("statuses")
        ini["statuses"]["closed"] = ", ".join(s.strip() for s in closed if s.strip())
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
