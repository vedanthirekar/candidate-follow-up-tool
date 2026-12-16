"""Read the settings: day limits, finished and open statuses, day/month order and other names for columns."""
import configparser
from dataclasses import dataclass
from pathlib import Path

from .parser import COLUMNS, key

DEFAULT_LIMITS = {
    "new_candidate_with_score": 0,
    "send_assessment_with_score": 7,
    "assessment_completed": 7,
    "interview_requested": 7,
    "offer_sent": 7,
    "any_other_status": 7,
}
DEFAULT_CLOSED = frozenset({"rejected", "hired", "withdrawn", "offer accepted", "offer declined"})
SEPARATORS = {"dash": "-", "slash": "/", "dot": "."}


class ConfigError(Exception):
    """A setting is wrong. The message is shown to the user as it is."""


@dataclass(frozen=True)
class Config:
    limits: dict[str, int]
    closed: frozenset[str]
    aliases: dict[str, list[str]]
    open: frozenset[str] = frozenset()  # open statuses the rules don't name; any other status is held back
    date_order: dict[str, str] | None = None  # separator -> "day" or "month", when the file can't tell


def load_config(path) -> Config:
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"Can't find the settings file: {path}")
    ini = configparser.ConfigParser(delimiters=("=",), interpolation=None)
    try:
        ini.read(path, encoding="utf-8-sig")
    except (configparser.Error, UnicodeDecodeError) as error:
        raise ConfigError(f"{path.name} can't be read: {error}") from None

    def section(name):
        return dict(ini[name]) if ini.has_section(name) else {}

    limits = dict(DEFAULT_LIMITS)
    for name, value in section("limits").items():
        if name not in limits:
            raise ConfigError(f"{path.name}: unknown limit '{name}'. Use one of: {', '.join(limits)}.")
        if not value.strip().isdecimal():
            raise ConfigError(f"{path.name}: '{name}' must be a whole number of days, not '{value}'.")
        limits[name] = int(value)

    aliases = {}
    for name, value in section("columns").items():
        if name not in COLUMNS:
            raise ConfigError(f"{path.name}: unknown column '{name}'. Use one of: {', '.join(COLUMNS)}.")
        aliases[name] = _items(value)

    date_order = {}
    for name, value in section("dates").items():
        if name not in SEPARATORS:
            raise ConfigError(f"{path.name}: unknown [dates] setting '{name}'. Use one of: {', '.join(SEPARATORS)}.")
        if value.strip().lower() not in ("day", "month"):
            raise ConfigError(f"{path.name}: [dates] '{name}' must be day or month, not '{value}'.")
        date_order[SEPARATORS[name]] = value.strip().lower()

    closed = section("statuses").get("closed")
    return Config(
        limits=limits,
        closed=frozenset(map(key, _items(closed))) if closed is not None else DEFAULT_CLOSED,
        aliases=aliases,
        open=frozenset(map(key, _items(section("statuses").get("open", "")))),
        date_order=date_order,
    )


def _items(text: str) -> list[str]:
    return [item.strip() for item in text.split(",") if item.strip()]
