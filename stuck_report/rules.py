"""Decide who is stuck, why, and what the office manager needs to review."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from .parser import Application, Issue, ParseResult, issue, key

STUCK, ON_TRACK, CLOSED, HELD = "Overdue", "On track", "Closed", "Held back"
BUCKETS = (STUCK, HELD, ON_TRACK, CLOSED)

SCORE_NEXT_STEP = "Review the score and move them to the right stage"
# (status, has a score) -> (limit name, reason, next step). Exactly one rule applies to each candidate.
SPECIFIC = {
    ("new candidate", True): (
        "new_candidate_with_score", "Already has a score, still marked New candidate", SCORE_NEXT_STEP),
    ("send assessment", True): (
        "send_assessment_with_score", "Has a score, still marked Send Assessment", SCORE_NEXT_STEP),
    **{("assessment completed", scored): (
        "assessment_completed", "Finished assessment, nobody has called", "Call the candidate, or reject them")
       for scored in (True, False)},
    **{("interview requested", scored): (
        "interview_requested", "Invited to interview, never booked", "Agree a time and book the interview")
       for scored in (True, False)},
    **{("offer sent", scored): (
        "offer_sent", "Offer unanswered", "Call the candidate about the offer")
       for scored in (True, False)},
}
GENERAL_NEXT_STEP = {
    "new candidate": "Decide whether to send the assessment",
    "send assessment": "Send the assessment, or remind them to finish it",
    "interview scheduled": "Confirm the interview happened and record the outcome",
}
UNKNOWN_FIX = ("If it means finished, add it to Finished statuses. If it's an open stage, add it to "
               "Other open statuses. Otherwise fix the spelling")
LONGEST_WAIT = 365  # a longer wait is more likely a mistyped year than a real one, so it's checked first
DATE_FIXES = {
    "No status date": "Add the date the status last changed",
    "Unreadable date": "Rewrite the date, for example 17-Nov-2026",
    "Day and month order unclear": "Rewrite the date with the month as a word, for example 17-Nov-2026",
}


@dataclass
class Result:
    app: Application
    bucket: str
    reason: str = ""
    next_step: str = ""
    days: int | None = None
    also_applied: str = ""


@dataclass
class Report:
    as_of: date
    rows_read: int
    merged: int
    results: list[Result]
    issues: list[Issue]
    ignored_columns: list[str]
    notes: list[str]

    def stuck_for(self, manager: str) -> list[Result]:
        """Stuck candidates of one manager ("" = no manager), longest wait first, unknown waits last."""
        mine = [r for r in self.results if r.bucket == STUCK and r.app.manager == manager]
        return sorted(mine, key=lambda r: (r.days is None, -(r.days or 0), r.app.row))

    def managers(self) -> list[str]:
        return sorted({r.app.manager for r in self.results if r.app.manager}, key=str.casefold)

    def count(self, bucket: str) -> int:
        return sum(r.bucket == bucket for r in self.results)


def evaluate(parsed: ParseResult, limits, closed, as_of: date, open_statuses=frozenset()) -> Report:
    issues = list(parsed.issues)
    results = [_judge(app, limits, closed, open_statuses, as_of, issues) for app in parsed.applications]
    _link_applications(results)
    issues.sort(key=lambda i: i.row)
    report = Report(as_of, parsed.rows_read, parsed.merged, results, issues, parsed.ignored_columns, parsed.notes)

    accounted = parsed.merged + sum(report.count(bucket) for bucket in BUCKETS)
    if accounted != parsed.rows_read:
        raise AssertionError(f"{parsed.rows_read} rows were read but only {accounted} are accounted for")
    return report


def _judge(app, limits, closed, open_statuses, as_of, issues) -> Result:
    if app.held:
        return Result(app, HELD)
    status = key(app.status)
    if status in closed:
        return Result(app, CLOSED)

    limit_name, reason, next_step = SPECIFIC.get((status, app.score is not None)) or (
        "any_other_status", f'No movement in "{app.status}"',
        GENERAL_NEXT_STEP.get(status, "Check with the candidate and update the status"))
    limit = limits[limit_name]

    def note(problem, value, fix, held=False):
        issues.append(issue(app, problem, value, fix, held))

    if not app.manager:
        note("No hiring manager", "", "Decide who owns this candidate")
    if status == "assessment completed" and app.score is None:
        note("Assessment completed but no score", app.raw_score, "Add the score")
    if status not in GENERAL_NEXT_STEP and (status, True) not in SPECIFIC and status not in open_statuses:
        note("Unknown status", app.status, UNKNOWN_FIX, True)
        return Result(app, HELD)

    in_future = app.status_date is not None and app.status_date > as_of
    days = (as_of - app.status_date).days if app.status_date and not in_future else None
    if days is not None and days > LONGEST_WAIT:
        note("Waiting over a year", app.raw_date, "Check the date. If it's right, update or close this candidate "
             "in your hiring system", True)
        return Result(app, HELD)
    stuck = limit == 0 or (days is not None and days > limit)
    held = days is None and not stuck

    if app.date_problem:
        note(app.date_problem, app.raw_date, DATE_FIXES[app.date_problem], held)
    elif in_future:
        note("Date is in the future", app.raw_date, "Correct the date", held)
    if held:
        return Result(app, HELD)

    if app.alt_date and app.alt_date <= as_of and limit > 0 and days is not None:
        if ((as_of - app.alt_date).days > limit) != stuck:
            note("Date could be read two ways", app.raw_date,
                 f"Read as {app.status_date:%d %b %Y}. If it means {app.alt_date:%d %b %Y}, "
                 f"they {'are not' if stuck else 'are'} overdue", False)
    if not stuck:
        return Result(app, ON_TRACK, days=days)
    return Result(app, STUCK, reason, next_step, days)


def _link_applications(results) -> None:
    """Note each person's other open applications."""
    by_person = defaultdict(list)
    for result in results:
        by_person[result.app.person].append(result)
    for group in by_person.values():
        if len(group) == 1:
            continue
        for result in group:
            others = {}
            for other in group:
                if key(other.app.job) != key(result.app.job) and other.app.job and other.bucket != CLOSED:
                    others[other.app.job] = "status unclear" if other.app.held else other.app.status
            result.also_applied = "; ".join(f"{job}, {stage}" for job, stage in others.items())
