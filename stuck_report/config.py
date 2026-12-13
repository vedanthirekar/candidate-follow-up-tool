"""Read config.ini, the only place limits and addresses are set."""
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


class ConfigError(Exception):
    """A setting or template is wrong. The message is shown to the user as it is."""


@dataclass(frozen=True)
class Config:
    limits: dict[str, int]
    closed: frozenset[str]
    managers: dict[str, str]
    office_name: str
    office_email: str
    aliases: dict[str, list[str]]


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

    closed = section("statuses").get("closed")
    office = section("office_manager")
    return Config(
        limits=limits,
        closed=frozenset(map(key, _items(closed))) if closed is not None else DEFAULT_CLOSED,
        managers={key(name): _address(path, value) for name, value in section("managers").items()},
        office_name=office.get("name", "").strip(),
        office_email=_address(path, office.get("email", "")),
        aliases=aliases,
    )


def _items(text: str) -> list[str]:
    return [item.strip() for item in text.split(",") if item.strip()]


def _address(path, text: str) -> str:
    text = text.strip()
    local, _, domain = text.partition("@")
    if text and (not local or "." not in domain or any(c in text for c in " ,;<>") or text.count("@") != 1):
        raise ConfigError(f"{path.name}: '{text}' is not a valid email address.")
    return text
