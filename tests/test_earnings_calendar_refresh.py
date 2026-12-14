from datetime import UTC, date, datetime, timedelta

import pytest

from scripts.refresh_earnings_calendar import parse_announced_call, refresh, refresh_summary


@pytest.mark.parametrize("publisher, snippet, expected", [
    ("ORCL", "Conference call on December 14, 2026, at 5 p.m. Eastern Time", "2026-12-14T17:00:00-05:00"),
    ("ACN", "Conference call on December 17, 2026 at 8:00 a.m. ET", "2026-12-17T08:00:00-05:00"),
    ("MU", "Live webcast on December 17, 2026 at 4:30 p.m. Eastern Time", "2026-12-17T16:30:00-05:00"),
    ("NKE", "Earnings call on June 18, 2026 at 5:00 p.m. ET", "2026-06-18T17:00:00-04:00"),
])
def test_explicit_eastern_time_in_publisher_call_text(publisher, snippet, expected):
    assert parse_announced_call(f"<p>{snippet}</p>".encode()) == expected, publisher


def test_calendar_revisions_and_failed_refresh_retains_known_call():
    source = "https://investors.micron.com/announcement.htm"
    initial = "2026-12-17T16:30:00-05:00"
    feed = {"schema": 1, "timezone": "America/New_York", "events": [
        {"ticker": "MU", "issuer": "Micron", "period": "Q1 FY2027", "source_url": source,
         "call_at": initial, "release_note": "After the close"},
    ]}
    clock = datetime(2026, 12, 13, 16, tzinfo=UTC)
    updated, status = refresh(feed, checked_at=clock, load=lambda url:
        b"<p>Conference call on December 17, 2026 at 5:30 p.m. ET</p>")
    row = updated["events"][0]
    assert status[0]["status"] == "revised"
    assert initial in refresh_summary(status)
    assert "2026-12-17T17:30:00-05:00" in refresh_summary(status)
    assert row["revisions"][0]["previous_call_at"] == initial
    assert row["call_at"] == "2026-12-17T17:30:00-05:00"
    assert row["checked_at"] == clock.isoformat()
    assert feed["events"][0]["call_at"] == initial
    failed_at = clock + timedelta(hours=1)
    retained, status = refresh(updated, checked_at=failed_at, load=lambda url:
        b"<p>Conference call replay will be available on December 20, 2026 at 5:00 p.m. ET.</p>")
    assert retained["events"][0] == {**row, "last_failed_check_at": failed_at.isoformat()}
    assert status[0]["status"] == "retained"
    assert status[0]["last_confirmed_at"] == clock.isoformat()
    assert "retained. Last confirmed" in refresh_summary(status)
    from scripts.review_workspaces import calendar_downloads, calendar_events, event_card, personal_desk
    event = ("MU", "Micron", "Q1 FY2027", row["call_at"], "After the close", source)
    html = event_card(event, None, retained["events"][0])
    assert "data-call-tentative" in html
    assert "Latest source check could not reconfirm this time" in html
    assert "Last known call time from the company announcement." in html
    assert "Publisher-confirmed earnings call." not in html
    assert f'datetime="{clock.isoformat()}"' in html
    assert f'datetime="{failed_at.isoformat()}"' in html
    desk = personal_desk(retained, heading="Your desk")
    assert "<template data-retained " in desk
    assert "Review last known call" in desk
    assert "Add tentative call to calendar" in html
    invite = calendar_downloads(retained)["calendar-mu-2026-12-17.ics"]
    assert b"STATUS:TENTATIVE\r\n" in invite
    assert b"DTSTAMP:20261213T170000Z\r\n" in invite
    assert b"DTSTART:20261217T223000Z\r\n" in invite
    recovered, _ = refresh(retained, checked_at=failed_at + timedelta(hours=1), load=lambda url:
        b"<p>Conference call on December 17, 2026 at 5:30 p.m. ET</p>")
    for current, last_check in ((retained, failed_at), (recovered, failed_at + timedelta(hours=1))):
        for stale_clock in (last_check, last_check - timedelta(minutes=1)):
            replayed, diagnostics = refresh(current, checked_at=stale_clock, load=lambda _: pytest.fail("stale check fetched"))
            assert replayed == current
            assert diagnostics[0]["status"] == "stale_check"
            assert last_check.isoformat() in refresh_summary(diagnostics)
    assert calendar_events(retained)
    for invalid_time in (clock, clock - timedelta(minutes=1)):
        invalid = {**retained, "events": [{**retained["events"][0], "last_failed_check_at": invalid_time.isoformat()}]}
        with pytest.raises(ValueError, match="failure must follow the last confirmation"):
            calendar_events(invalid)
    assert "last_failed_check_at" not in recovered["events"][0]
    assert "Latest source check could not reconfirm this time" not in event_card(event, None, recovered["events"][0])
    assert "Open confirmed call" in personal_desk(recovered, heading="Your desk")
    confirmed = calendar_downloads(recovered)["calendar-mu-2026-12-17.ics"]
    assert b"STATUS:TENTATIVE" not in confirmed
    assert b"DTSTAMP:20261213T180000Z\r\n" in confirmed
    assert b"UID:MU-Q1-FY2027@night-desk" in confirmed and b"UID:MU-Q1-FY2027@night-desk" in invite


@pytest.mark.parametrize("known, announcement, expected", [
    (date(2026, 12, 29), b"<p>Earnings call on January 4 at 8:00 a.m. ET</p>", "2027-01-04T08:00:00-05:00"),
    (date(2027, 1, 4), b"<p>Earnings call on December 30 at 5:00 p.m. ET</p>", "2026-12-30T17:00:00-05:00"),
])
def test_yearless_revision_can_cross_new_year(known, announcement, expected):
    assert parse_announced_call(announcement, known_date=known) == expected


def test_ambiguous_call_is_not_imported():
    with pytest.raises(ValueError, match="unambiguous"):
        parse_announced_call(b"<p>The conference call will begin at 5 p.m. ET.</p>", known_date=date(2026, 12, 17))
    with pytest.raises(ValueError, match="unambiguous"):
        parse_announced_call(b"<p>Conference call on November 1, 2026 at 1:30 a.m. ET</p>")
    with pytest.raises(ValueError, match="unambiguous"):
        parse_announced_call(b"<p>Conference call on December 17, 2026 after the close.</p>")


@pytest.mark.parametrize("snippet, expected", [
    ("We will hold our earnings conference call on Dec. 17, 2026, at 2:30 p.m. Mountain time.",
     "2026-12-17T16:30:00-05:00"),
    ("Results will be released December 14th after the close. A conference call starts at 4:00 p.m. Central Time.",
     "2026-12-14T17:00:00-05:00"),
    ("Results December 17, 2026 at 1:15 p.m. PT. A conference call begins at 2:00 p.m. PT.",
     "2026-12-17T17:00:00-05:00"),
    ("Earnings call at 8:00 a.m. ET on Thursday, December 17, 2026.",
     "2026-12-17T08:00:00-05:00"),
])
def test_publisher_timezones_and_distinct_release_and_call_times(snippet, expected):
    assert parse_announced_call(f"<p>{snippet}</p>".encode(),
                                known_date=datetime.fromisoformat(expected).date()) == expected


def test_archived_playback_deadline_cannot_override_the_call():
    html = (b"<p>Results December 17, 2026 at 1:15 p.m. PT. A conference call begins at 2:00 p.m. PT.</p>"
            b"<p>The conference call is streamed live. An archived version is available through "
            b"9:00 p.m. PT, January 8, 2027.</p>")
    assert parse_announced_call(html) == "2026-12-17T17:00:00-05:00"


def test_discovery_checks_first_party_period_and_call_date_without_replacing_known_rows():
    from scripts.refresh_earnings_calendar import DISCOVERY_INDEXES, discover

    ticker = "ORCL"
    index = DISCOVERY_INDEXES[ticker]
    known = {"ticker": ticker, "issuer": "Oracle", "period": "Q2 FY2027",
             "source_url": "https://investor.oracle.com/investor-news/news-details/2026/known/"}
    new_base = "https://investor.oracle.com/investor-news/news-details/2027/"
    valid = new_base + "q3/"
    past = new_base + "q1/"
    unknown = new_base + "unlabeled/"
    pages = {
        index: f"""
            <a href="{valid}">Oracle Sets the Date for its Third Quarter Fiscal Year 2027 Earnings Announcement</a>
            <a href="{past}">Oracle Sets the Date for its First Quarter Fiscal Year 2027 Earnings Announcement</a>
            <a href="{unknown}">Oracle Sets the Date for its earnings announcement</a>
            <a href="https://elsewhere.example/"><b>Oracle Announces Q4 FY27 Earnings</b></a>
        """.encode(),
        valid: b"<p>Conference call on March 11, 2027 at 4:00 p.m. CT.</p>",
        past: b"<p>Earnings call on September 10, 2026 at 4:00 p.m. CT.</p>",
        unknown: b"<p>Earnings call on March 11, 2027 at 4:00 p.m. CT.</p>",
    }
    now = datetime(2026, 12, 13, tzinfo=UTC)
    result, diagnostics = discover({"events": [known]}, checked_at=now, load=pages.__getitem__)
    assert result["events"][0] == known
    assert diagnostics == [{"ticker": "ORCL", "index_url": index, "status": "index_checked", "candidate_links": 3, "added": 1}]
    new, = result["events"][1:]
    assert new["period"] == "Q3 FY2027" and new["call_at"] == "2027-03-11T17:00:00-05:00"
    repeated, diagnostics = discover(result, checked_at=now, load=pages.__getitem__)
    assert repeated == result and diagnostics[0]["added"] == 0

def test_discovery_finds_issuer_schedule_link_with_generic_visible_label():
    from scripts.refresh_earnings_calendar import DISCOVERY_INDEXES, announcement_links

    path = "/news/2026/accenture-to-announce-first-quarter-fiscal-2027-results"
    raw = f"""
        <a href="{path}">Read more</a>
        <a href="/news/2026/accenture-reports-first-quarter-fiscal-2027-results">Read more</a>
        <a href="https://example.org{path}">Read more</a>
    """.encode()
    assert list(announcement_links(DISCOVERY_INDEXES["ACN"], raw, "ACN")) == [
        ("https://newsroom.accenture.com" + path, "Read more")
    ]


def test_failed_rendered_index_is_unavailable_and_retains_the_known_call():
    from types import SimpleNamespace
    from scripts.refresh_earnings_calendar import DISCOVERY_INDEXES, discover, render_issuer_index

    feed = {"events": [{
        "ticker": "MU", "issuer": "Micron", "period": "Q1 FY2027",
        "source_url": "https://investors.micron.com/news/press-release/2026/known/default.aspx",
    }]}
    index = DISCOVERY_INDEXES["MU"]
    page = SimpleNamespace(url=index, goto=lambda *_args, **_kwargs: SimpleNamespace(ok=False, status=403))
    refreshed, report = discover(
        feed, checked_at=datetime(2026, 12, 14, tzinfo=UTC), load=lambda _: b"<html></html>",
        render_index=lambda url, ticker: render_issuer_index(page, url, ticker),
    )
    assert refreshed == feed
    assert report == [{"ticker": "MU", "status": "index_unavailable", "index_url": index,
                       "attempts": {"http": "no_links", "browser": "HTTP 403"}}]
    assert "browser: HTTP 403" in refresh_summary(report)


def test_rendered_issuer_index_recovers_when_the_http_index_fails():
    from scripts.refresh_earnings_calendar import DISCOVERY_INDEXES, discover

    known = "https://investor.oracle.com/investor-news/news-details/2026/Oracle-Sets-the-Date-for-Earnings/"
    feed = {"events": [{"ticker": "ORCL", "issuer": "Oracle", "period": "Q2 FY2027", "source_url": known}]}

    def failed_http(url):
        assert url == DISCOVERY_INDEXES["ORCL"]
        raise OSError("index unavailable")

    def browser_index(url, ticker):
        assert url == DISCOVERY_INDEXES[ticker]
        return f'<a href="{known}">Oracle Sets the Date for Earnings</a>'.encode()

    calendar, report = discover(feed, checked_at=datetime(2026, 12, 14, tzinfo=UTC),
                                load=failed_http, render_index=browser_index)
    assert calendar == feed
    assert report == [{"ticker": "ORCL", "index_url": DISCOVERY_INDEXES["ORCL"],
                       "status": "index_checked", "candidate_links": 1, "added": 0}]


def test_calendar_can_render_without_the_optional_html_parser():
    import subprocess
    import sys

    subprocess.run(
        [sys.executable, "-c",
         "import sys; sys.modules['bs4'] = None; "
         "from scripts.review_workspaces import calendar_discovery, load_calendar; "
         "assert 'investor.oracle.com' in calendar_discovery(load_calendar())"],
        check=True,
    )
