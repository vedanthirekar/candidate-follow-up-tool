from datetime import date

import pytest

from stuck_report.parser import InputError, parse_file

HEADER = "Candidate Name,Email,Job Title,Hiring Manager,Status,Status Date,Assessment Score"
CLEAR_DASH = "Zed Clear,zed@example.com,Clerk,Dana Wu,Rejected,17-11-2026,50"
CLEAR_SLASH = "Yan Clear,yan@example.com,Clerk,Dana Wu,Rejected,11/18/2026,50"


@pytest.fixture
def parse(tmp_path):
    def run(*lines, aliases=None, encoding="utf-8", date_order=None):
        path = tmp_path / "in.csv"
        path.write_bytes("\r\n".join(lines).encode(encoding))
        return parse_file(path, aliases, date_order)
    return run


def row(name="Ann Bee", email="ann@example.com", job="Plumber", manager="Mike Torres",
        status="Offer Sent", when="12-Nov-26", score="72"):
    return ",".join([name, email, job, manager, status, when, score])


def problems(result):
    return [(i.row, i.problem) for i in result.issues]


# --- columns ---------------------------------------------------------------

def test_reads_a_plain_row(parse):
    app = parse(HEADER, row()).applications[0]
    assert (app.row, app.name, app.email, app.job, app.manager, app.status) == (
        2, "Ann Bee", "ann@example.com", "Plumber", "Mike Torres", "Offer Sent")
    assert app.status_date == date(2026, 11, 12)
    assert app.score == 72


def test_columns_in_another_order_with_an_unknown_one(parse):
    result = parse("status date, STATUS ,Favourite Colour,Job Title,email,Hiring Manager,Assessment Score,Candidate Name",
                   "12-Nov-26,Offer Sent,blue,Plumber,ann@example.com,Mike Torres,72,Ann Bee")
    app = result.applications[0]
    assert (app.name, app.job, app.manager, app.status, app.score) == (
        "Ann Bee", "Plumber", "Mike Torres", "Offer Sent", 72)
    assert result.ignored_columns == ["Favourite Colour"]


def test_other_accepted_column_names(parse):
    result = parse("Applicant,Email,Job Title,Hiring Manager,Status,Status Date", "Ann,a@x.com,Plumber,Mike,Offer Sent,12-Nov-26",
                   aliases={"name": ["Applicant"]})
    assert result.applications[0].name == "Ann"


def test_exact_column_name_beats_an_alias(parse):
    result = parse(HEADER + ",Role", row() + ",Something else", aliases={"job": ["Role"]})
    assert result.applications[0].job == "Plumber"
    assert result.ignored_columns == ["Role"]


def test_same_column_twice_stops(parse):
    with pytest.raises(InputError, match="Status"):
        parse(HEADER + ",Status", row() + ",Rejected")


def test_missing_required_column_is_named(parse):
    with pytest.raises(InputError, match="Hiring Manager"):
        parse("Candidate Name,Email,Job Title,Status,Status Date", "Ann,a@x.com,Plumber,Offer Sent,12-Nov-26")


def test_missing_column_advice_is_for_the_person_with_the_file(parse):
    # They only have the page and their export, never a settings file.
    with pytest.raises(InputError, match="rename that column heading") as stopped:
        parse("Candidate Name,Email,Job Title,Status,Status Date", "Ann,a@x.com,Plumber,Offer Sent,12-Nov-26")
    assert "config.ini" not in str(stopped.value)


def test_missing_columns_come_with_a_found_or_missing_list(parse):
    # The page shows this as a table, so the office manager sees what to turn on in the export.
    with pytest.raises(InputError) as stopped:
        parse("Candidate Name,Email,Job Title,Status", "Ann,a@x.com,Plumber,Offer Sent")
    assert stopped.value.columns == [("Candidate Name or Email", True), ("Job Title", True),
                                     ("Hiring Manager", False), ("Status", True), ("Status Date", False)]


def test_other_file_problems_have_no_column_list(parse):
    with pytest.raises(InputError) as stopped:
        parse(HEADER + ",Status", row() + ",Rejected")
    assert stopped.value.columns is None


def test_name_column_may_be_missing_if_email_is_there(parse):
    result = parse("Email,Job Title,Hiring Manager,Status,Status Date", "a@x.com,Plumber,Mike,Offer Sent,12-Nov-26")
    assert result.applications[0].email == "a@x.com"


def test_missing_score_column_is_allowed_and_noted(parse):
    result = parse("Candidate Name,Email,Job Title,Hiring Manager,Status,Status Date", "Ann,a@x.com,Plumber,Mike,Offer Sent,12-Nov-26")
    assert result.applications[0].score is None
    assert any("Assessment Score" in n for n in result.notes)


# --- file shape ------------------------------------------------------------

def test_zero_byte_file(parse):
    with pytest.raises(InputError, match="empty"):
        parse("")


def test_header_only_file(parse):
    with pytest.raises(InputError, match="no candidates"):
        parse(HEADER, "", ",,,,,,")


def test_file_not_found(tmp_path):
    with pytest.raises(InputError, match="find"):
        parse_file(tmp_path / "nope.csv")


def test_blank_lines_are_skipped_but_row_numbers_match_excel(parse):
    result = parse(HEADER, "", ",,,,,,", row())
    assert result.rows_read == 1
    assert result.applications[0].row == 4


def test_semicolon_file(parse):
    result = parse(HEADER.replace(",", ";"), row().replace(",", ";"))
    assert result.applications[0].job == "Plumber"


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252", "utf-16"])
def test_encodings(parse, encoding):
    assert parse(HEADER, row(name="Zoë Núñez"), encoding=encoding).applications[0].name == "Zoë Núñez"


def test_stray_quote_stops_instead_of_swallowing_rows(parse):
    with pytest.raises(InputError, match="row 3"):
        parse(HEADER, row(), row(name='"Bob'), row(name="Cat", email="c@x.com"))


@pytest.mark.parametrize("line", [row() + ",extra", "Ann Bee,ann@example.com,Plumber"])
def test_wrong_number_of_cells_is_held(parse, line):
    result = parse(HEADER, line)
    assert result.applications[0].held
    assert problems(result) == [(2, "Wrong number of cells")]


def test_trailing_empty_cells_are_fine(parse):
    assert parse(HEADER, row() + ",,").issues == []


# --- dates -----------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "17-11-2026", "11/17/2026", "17.11.2026", "17-11-26", "17-Nov-26", "17-Nov-2026", "17 November 2026",
    "Nov 17, 2026", "November 17 2026", "17-Sept-26", "2026-11-17", "2026/11/17", "2026-11-17 09:30:00",
    "11/17/2026 9:30 AM", " 17-NOV-26 "])
def test_date_formats(parse, text):
    quoted = f'"{text}"'
    month = 9 if "Sept" in text else 11
    assert parse(HEADER, row(when=quoted)).applications[0].status_date == date(2026, month, 17)


def test_day_and_month_order_is_learned_per_separator(parse):
    result = parse(HEADER, CLEAR_DASH, CLEAR_SLASH, row(when="10-11-2026"),
                   row(email="b@x.com", when="10/11/2026"))
    dash, slash = result.applications[2:]
    assert (dash.status_date, dash.alt_date) == (date(2026, 11, 10), date(2026, 10, 11))
    assert (slash.status_date, slash.alt_date) == (date(2026, 10, 11), date(2026, 11, 10))


def test_no_evidence_for_the_order_is_not_guessed(parse):
    app = parse(HEADER, CLEAR_SLASH, row(when="10-11-2026")).applications[1]
    assert app.status_date is None
    assert app.date_problem == "Day and month order unclear"


def test_no_evidence_uses_the_configured_order(parse):
    result = parse(HEADER, row(when="03-11-2026"), row(email="b@x.com", when="03/11/2026"),
                   date_order={"-": "day", "/": "month"})
    dash, slash = result.applications
    assert (dash.status_date, dash.alt_date, dash.date_problem) == (date(2026, 11, 3), date(2026, 3, 11), "")
    assert (slash.status_date, slash.alt_date, slash.date_problem) == (date(2026, 3, 11), date(2026, 11, 3), "")


def test_evidence_in_the_file_beats_the_configured_order(parse):
    result = parse(HEADER, CLEAR_DASH, row(when="10-11-2026"), date_order={"-": "month"})
    assert result.applications[1].status_date == date(2026, 11, 10)


def test_mixed_evidence_is_not_guessed_even_with_a_configured_order(parse):
    result = parse(HEADER, CLEAR_DASH, row(when="11-18-2026"), row(email="b@x.com", when="10-11-2026"),
                   date_order={"-": "day"})
    assert result.applications[2].date_problem == "Day and month order unclear"


def test_mixed_evidence_is_not_guessed_but_clear_dates_still_work(parse):
    result = parse(HEADER, CLEAR_DASH, row(when="11-18-2026"), row(email="b@x.com", when="10-11-2026"))
    assert [a.status_date for a in result.applications] == [date(2026, 11, 17), date(2026, 11, 18), None]


def test_same_day_and_month_needs_no_evidence(parse):
    assert parse(HEADER, row(when="11-11-2026")).applications[0].status_date == date(2026, 11, 11)


@pytest.mark.parametrize("text", ["31-02-2026", "soon", "17-17-2026", "46338", "17-11-0026"])
def test_unreadable_dates(parse, text):
    app = parse(HEADER, row(when=text)).applications[0]
    assert (app.status_date, app.date_problem, app.raw_date) == (None, "Unreadable date", text)


@pytest.mark.parametrize("text", ["", "N/A", "tbd"])
def test_missing_dates(parse, text):
    assert parse(HEADER, row(when=text)).applications[0].date_problem == "No status date"


# --- missing values --------------------------------------------------------

@pytest.mark.parametrize("missing, problem", [
    ({"status": ""}, "No status"), ({"job": "N/A"}, "No job title"),
    ({"name": "", "email": ""}, "No name or email")])
def test_rows_missing_the_essentials_are_held(parse, missing, problem):
    result = parse(HEADER, row(**missing))
    assert result.applications[0].held
    assert problems(result) == [(2, problem)]


@pytest.mark.parametrize("text", ["", "  ", "N/A", "None", "-", "TBD", "Unassigned"])
def test_blank_looking_manager(parse, text):
    assert parse(HEADER, row(manager=text)).applications[0].manager == ""


@pytest.mark.parametrize("text, score", [("0", 0), ("72.5", 72.5), ("85%", 85), ("", None)])
def test_scores(parse, text, score):
    assert parse(HEADER, row(score=text)).applications[0].score == score


def test_unreadable_score_is_noted_but_not_held(parse):
    result = parse(HEADER, row(score="great"))
    assert result.applications[0].score is None
    assert not result.applications[0].held
    assert problems(result) == [(2, "Unreadable score")]


# --- same person -----------------------------------------------------------

def test_identical_rows_are_merged(parse):
    result = parse(HEADER, CLEAR_DASH, row(), row(email="ANN@example.com ", when="2026-11-12"))
    assert (result.rows_read, result.merged, len(result.applications)) == (3, 1, 2)
    assert problems(result) == [(4, "Duplicate row")]
    assert not result.applications[1].held


def test_merging_keeps_the_row_with_an_email(parse):
    result = parse(HEADER, row(email=""), row())
    assert [a.email for a in result.applications] == ["ann@example.com"]
    assert problems(result) == [(2, "Duplicate row")]


def test_disagreeing_rows_are_all_held(parse):
    result = parse(HEADER, row(), row(), row(status="New candidate"))
    assert result.merged == 0
    assert [a.held for a in result.applications] == [True, True, True]
    assert {p for _, p in problems(result)} == {"Rows disagree"}
    assert "3, 4" in result.issues[0].value


def test_two_jobs_are_two_applications_of_one_person(parse):
    result = parse(HEADER, row(), row(job="Electrician"))
    first, second = result.applications
    assert first.person == second.person
    assert not first.held and not second.held


def test_same_name_with_different_emails_is_two_people(parse):
    first, second = parse(HEADER, row(), row(email="other@example.com")).applications
    assert first.person != second.person


def test_blank_email_is_matched_by_name(parse):
    result = parse(HEADER, row(), row(name="ann bee", email="", status="Rejected"))
    assert [a.held for a in result.applications] == [True, True]


def test_blank_email_is_not_matched_when_the_name_is_shared(parse):
    result = parse(HEADER, row(), row(email="other@example.com"), row(email=""))
    assert len({a.person for a in result.applications}) == 3


def test_manager_spelling_is_unified(parse):
    result = parse(HEADER, row(manager="Dana Wu"), row(email="b@x.com", manager=" dana  WU "))
    assert [a.manager for a in result.applications] == ["Dana Wu", "Dana Wu"]


def test_invisible_characters_are_ignored(parse):
    result = parse(HEADER, row(manager="Dana Wu"), row(email="b@x.com", manager="Dana\u200b Wu\u200b"),
                   row(email="c@x.com", manager="Dana Wu", name="Cy\u00adDee\ufeff"))
    assert [a.manager for a in result.applications] == ["Dana Wu", "Dana Wu", "Dana Wu"]
    assert result.applications[2].name == "CyDee"


@pytest.mark.parametrize("data", [b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64,
                                  (HEADER + "\r\n" + row()).encode("utf-16-le")])
def test_old_excel_and_utf16_files_get_a_clear_message(tmp_path, data):
    path = tmp_path / "in.csv"
    path.write_bytes(data)
    with pytest.raises(InputError, match="CSV") as error:
        parse_file(path)
    assert '"' not in str(error.value)


def test_excel_file_is_explained(tmp_path):
    path = tmp_path / "in.csv"
    path.write_bytes(b"PK\x03\x04rest")
    with pytest.raises(InputError, match="CSV"):
        parse_file(path)
