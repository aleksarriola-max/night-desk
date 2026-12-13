from datetime import UTC, datetime

import pytest

from scripts.refresh_earnings_calendar import parse_announced_call, refresh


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
    feed = {"events": [{"ticker": "MU", "period": "Q1 FY2027", "source_url": source, "call_at": initial}]}
    clock = datetime(2026, 12, 13, 16, tzinfo=UTC)
    updated, status = refresh(feed, checked_at=clock, load=lambda url:
        b"<p>Conference call on December 17, 2026 at 5:30 p.m. ET</p>")
    row = updated["events"][0]
    assert status[0]["status"] == "confirmed"
    assert row["revisions"][0]["previous_call_at"] == initial
    assert row["call_at"] == "2026-12-17T17:30:00-05:00"
    assert row["checked_at"] == clock.isoformat()
    assert feed["events"][0]["call_at"] == initial
    retained, status = refresh(updated, checked_at=clock, load=lambda url:
        b"<p>Conference call replay will be available on December 20, 2026 at 5:00 p.m. ET.</p>")
    assert retained == updated
    assert status[0]["status"] == "retained"


def test_ambiguous_call_is_not_imported():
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
