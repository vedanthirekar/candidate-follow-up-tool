"""Fill the fixed email templates and save the drafts. Nothing here sends anything."""
import hashlib
import json
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path
from string import Template

from .config import ConfigError
from .parser import key
from .workbook import reason_counts, write_manager_files

XLSX = "vnd.openxmlformats-officedocument.spreadsheetml.sheet"
SHOWN = 10


def write_drafts(report, config, templates_dir, run_dir) -> list[dict]:
    run_dir = Path(run_dir)
    (run_dir / "drafts").mkdir(parents=True)
    drafts = []
    for file in write_manager_files(report, run_dir / "attachments"):
        stuck = report.stuck_for(file.manager)
        if file.manager:
            subject, body = _fill(Path(templates_dir) / "hiring_manager.txt", report, config, stuck, file.manager)
            address = config.managers.get(key(file.manager), "")
        else:
            subject, body = _fill(Path(templates_dir) / "unassigned.txt", report, config, stuck,
                                  config.office_name or "there")
            address = config.office_email
        drafts.append(_save(run_dir, file, address, subject, body))

    outbox = {"as_of": report.as_of.isoformat(), "drafts": drafts}
    (run_dir / "outbox.json").write_text(json.dumps(outbox, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return drafts


def _fill(path, report, config, stuck, name) -> tuple[str, str]:
    values = {
        "candidates": _plural(len(stuck), "candidate"),
        "as_of": f"{report.as_of:%d %b %Y}",
        "first_name": _first_name(name),
        "reasons": "\n".join(f"- {reason}: {count}" for reason, count in reason_counts(stuck)) or "- None",
        "longest_waiting": _longest_waiting(stuck),
        "office_manager": config.office_name or "Office Manager",
        "review_rows": _plural(len({i.row for i in report.issues}), "row"),
        "held_rows": _plural(len({i.row for i in report.issues if i.held}), "row"),
    }
    try:
        text = Template(path.read_text(encoding="utf-8-sig")).substitute(values)
    except (OSError, UnicodeDecodeError) as error:
        raise ConfigError(f"The email template {path.name} can't be read: {error}") from None
    except KeyError as error:
        raise ConfigError(f"{path.name} uses ${error.args[0]}, which doesn't exist. Use one of: {', '.join(values)}.") from None
    except ValueError:
        raise ConfigError(f"{path.name} has a stray $ sign. Write $$ for a dollar sign.") from None
    first, _, body = text.partition("\n")
    if not first.startswith("Subject:"):
        raise ConfigError(f"{path.name} must start with a line like 'Subject: ...'.")
    return first.removeprefix("Subject:").strip(), body.strip() + "\n"


def _longest_waiting(stuck) -> str:
    blocks = []
    for number, r in enumerate(stuck[:SHOWN], 1):
        wait = "waiting time unknown" if r.days is None else _plural(r.days, "day")
        block = [f"{number}. {r.app.name or r.app.email}, {r.app.job}: {r.app.status}, {wait}",
                 f"   {r.reason}", f"   Next step: {r.next_step}"]
        if r.also_applied:
            block.append(f"   Also applied: {r.also_applied}")
        blocks.append("\n".join(block))
    if len(stuck) > SHOWN:
        blocks.append(f"...and {len(stuck) - SHOWN} more in the attached sheet.")
    return "\n\n".join(blocks) or "None"


def _save(run_dir, file, address, subject, body) -> dict:
    sheet, slug, manager = file.path, file.slug, file.manager
    data = sheet.read_bytes()

    message = EmailMessage(policy=SMTP)
    if address:
        message["To"] = address
    message["Subject"] = subject
    message["X-Unsent"] = "1"  # opens as an editable draft in Outlook
    message.set_content(body)
    message.add_attachment(data, maintype="application", subtype=XLSX, filename=sheet.name)
    (run_dir / "drafts" / f"{slug}.eml").write_bytes(message.as_bytes())

    return {
        "id": slug,
        "for": manager or "Office manager",
        "to": [address] if address else [],
        "needs_recipient": not address,
        "subject": subject,
        "body": body,
        "attachments": [{"filename": sheet.name, "path": f"attachments/{sheet.name}",
                         "sha256": hashlib.sha256(data).hexdigest()}],
        "eml": f"drafts/{slug}.eml",
    }


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def _first_name(name: str) -> str:
    last, comma, first = name.partition(",")
    return ((first if comma and first.strip() else last).split() or [name])[0]

