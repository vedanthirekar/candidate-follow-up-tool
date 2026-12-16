from datetime import date, timedelta

import pytest

from stuck_report.config import DEFAULT_CLOSED, DEFAULT_LIMITS
from stuck_report.parser import parse_file
from stuck_report.rules import CLOSED, HELD, ON_TRACK, STUCK, evaluate

AS_OF = date(2026, 12, 12)
HEADER = "Candidate Name,Email,Job Title,Hiring Manager,Status,Status Date,Assessment Score"


def row(status="Offer Sent", days=8, score="", name="Ann Bee", email="ann@example.com", job="Plumber",
        manager="Mike Torres", when=None):
    if when is None:
        when = (AS_OF - timedelta(days=days)).isoformat()
    return ",".join([name, email, job, manager, status, when, score])


@pytest.fixture
def check(tmp_path):
    def run(*lines, as_of=AS_OF, open_statuses=frozenset({"phone screen"}), **limits):
        path = tmp_path / "in.csv"
        path.write_text("\n".join([HEADER, *lines]), encoding="utf-8")
        return evaluate(parse_file(path), {**DEFAULT_LIMITS, **limits}, DEFAULT_CLOSED, as_of, open_statuses)
    return run


def problems(report):
    return [(i.row, i.problem, i.held) for i in report.issues]


WEEK_RULES = [
    ("Send Assessment", "72", "Has a score, still marked Send Assessment", "send_assessment_with_score"),
    ("Assessment Completed", "72", "Finished assessment, nobody has called", "assessment_completed"),
    ("Interview Requested", "72", "Invited to interview, never booked", "interview_requested"),
    ("Offer Sent", "72", "Offer unanswered", "offer_sent"),
    ("Interview Scheduled", "72", 'No movement in "Interview Scheduled"', "any_other_status"),
    ("Send Assessment", "", 'No movement in "Send Assessment"', "any_other_status"),
    ("New candidate", "", 'No movement in "New candidate"', "any_other_status"),
    ("Phone Screen", "", 'No movement in "Phone Screen"', "any_other_status"),  # listed as open in check()
]


@pytest.mark.parametrize("status, score, reason, _", WEEK_RULES)
def test_stuck_after_more_than_seven_days(check, status, score, reason, _):
    result = check(row(status, 8, score)).results[0]
    assert (result.bucket, result.reason, result.days) == (STUCK, reason, 8)
    assert result.next_step


@pytest.mark.parametrize("status, score, _, __", WEEK_RULES)
def test_not_stuck_at_exactly_seven_days(check, status, score, _, __):
    result = check(row(status, 7, score)).results[0]
    assert (result.bucket, result.reason) == (ON_TRACK, "")


@pytest.mark.parametrize("status, score, _, limit", WEEK_RULES)
def test_raising_a_limit_is_respected_by_every_other_rule(check, status, score, _, limit):
    assert check(row(status, 14, score), **{limit: 14}).results[0].bucket == ON_TRACK
    assert check(row(status, 15, score), **{limit: 14}).results[0].bucket == STUCK


def test_new_candidate_with_a_score_is_stuck_at_once(check):
    result = check(row("New candidate", 0, "72")).results[0]
    assert (result.bucket, result.reason) == (STUCK, "Already has a score, still marked New candidate")


def test_new_candidate_with_a_score_and_no_date_is_still_stuck(check):
    report = check(row("New candidate", score="72", when=""))
    assert (report.results[0].bucket, report.results[0].days) == (STUCK, None)
    assert problems(report) == [(2, "No status date", False)]


def test_zero_is_a_real_score(check):
    assert check(row("New candidate", 0, "0")).results[0].bucket == STUCK


def test_status_wording_ignores_case_and_hyphens(check):
    assert check(row("interview-requested")).results[0].reason == "Invited to interview, never booked"


@pytest.mark.parametrize("status", ["Rejected", "hired", "Withdrawn", "Offer Accepted", "Offer Declined"])
def test_closed_is_never_stuck_and_needs_no_review(check, status):
    report = check(row(status, 300, manager="", when=""), row(status, 300, email="b@x.com"))
    assert [r.bucket for r in report.results] == [CLOSED, CLOSED]
    assert report.issues == []


# --- held back or noted ----------------------------------------------------

@pytest.mark.parametrize("when, problem", [
    ("", "No status date"), ("soon", "Unreadable date"), ("10-11-2026", "Day and month order unclear"),
    ("2026-12-13", "Date is in the future")])
def test_rows_without_a_usable_date_are_held(check, when, problem):
    report = check(row(when=when))
    assert (report.results[0].bucket, report.results[0].days) == (HELD, None)
    assert problems(report) == [(2, problem, True)]


def test_rows_that_disagree_are_held(check):
    report = check(row("Offer Sent", 20), row("New candidate", 10, "72"))
    assert [r.bucket for r in report.results] == [HELD, HELD]


def test_no_manager_is_still_stuck_and_noted(check):
    report = check(row(manager=""))
    assert report.results[0].bucket == STUCK
    assert report.stuck_for("") == report.results
    assert problems(report) == [(2, "No hiring manager", False)]


def test_completed_without_a_score_is_noted(check):
    report = check(row("Assessment Completed", 8))
    assert report.results[0].bucket == STUCK
    assert problems(report) == [(2, "Assessment completed but no score", False)]


def test_unknown_status_is_held_back(check):
    report = check(row("Background Check", 30))
    assert report.results[0].bucket == HELD
    assert problems(report) == [(2, "Unknown status", True)]
    assert "Other open statuses" in report.issues[0].fix


def test_other_open_status_uses_the_any_other_limit(check):
    report = check(row("Background Check", 8), open_statuses=frozenset({"background check"}))
    assert (report.results[0].bucket, report.results[0].reason) == (STUCK, 'No movement in "Background Check"')
    assert problems(report) == []


@pytest.mark.parametrize("status, score", [("Offer Sent", ""), ("New candidate", "72")])
def test_a_wait_of_over_a_year_is_held_back(check, status, score):
    assert check(row(status, 365, score)).results[0].bucket == STUCK
    report = check(row(status, 366, score))
    assert report.results[0].bucket == HELD
    assert problems(report) == [(2, "Waiting over a year", True)]


def test_other_reading_of_a_date_is_noted_only_when_it_changes_the_answer(check):
    day_first = row("Rejected", when="17-11-2026", email="z@x.com")
    report = check(day_first, row(when="11-12-2026"), row(when="10-11-2026", email="b@x.com"))
    assert [r.bucket for r in report.results] == [CLOSED, ON_TRACK, STUCK]
    assert problems(report) == [(3, "Date could be read two ways", False)]


# --- same person, two jobs -------------------------------------------------

def test_other_open_application_is_shown(check):
    report = check(row("Offer Sent", when=""), row("Interview Scheduled", job="Electrician"))
    assert report.results[0].also_applied == "Electrician, Interview Scheduled"
    assert report.results[1].also_applied == "Plumber, Offer Sent"


def test_closed_application_is_not_shown(check):
    assert check(row(), row("Rejected", job="Electrician")).results[0].also_applied == ""


def test_contradicting_application_is_shown_once_as_unclear(check):
    report = check(row(), row("Offer Sent", job="Clerk"), row("New candidate", job="Clerk"))
    assert report.results[0].also_applied == "Clerk, status unclear"


# --- report ----------------------------------------------------------------

def test_managers_and_longest_wait_first(check):
    report = check(row(days=9), row(days=30, email="b@x.com"), row(days=3, email="c@x.com"),
                   row("New candidate", score="5", when="", email="d@x.com"),
                   row(manager="Dana Wu", email="e@x.com"), row(manager="", email="f@x.com"))
    assert report.managers() == ["Dana Wu", "Mike Torres"]
    assert [r.days for r in report.stuck_for("Mike Torres")] == [30, 9, None]


def test_every_row_is_accounted_for(check):
    report = check(row(), row(), row("Rejected", email="b@x.com"), row(when="", email="c@x.com"),
                   row(days=1, email="d@x.com"))
    assert [report.count(b) for b in (STUCK, ON_TRACK, CLOSED, HELD)] == [1, 1, 1, 1]
    assert report.merged == 1
    assert report.rows_read == 5


def test_a_lost_row_fails_the_run(tmp_path):
    path = tmp_path / "in.csv"
    path.write_text("\n".join([HEADER, row()]), encoding="utf-8")
    parsed = parse_file(path)
    parsed.rows_read = 2
    with pytest.raises(AssertionError, match="rows"):
        evaluate(parsed, DEFAULT_LIMITS, DEFAULT_CLOSED, AS_OF)
