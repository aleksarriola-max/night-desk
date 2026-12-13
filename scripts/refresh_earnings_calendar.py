"""Refresh known issuer announcements without inventing unpublished dates."""
import argparse
from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup


ZONE = ZoneInfo("America/New_York")
ISSUER_HOSTS = {
    "ACN": "newsroom.accenture.com",
    "MU": "investors.micron.com",
    "NKE": "investors.nikeinc.com",
    "ORCL": "investor.oracle.com",
}
MONTH = r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?"
DATE = re.compile(rf"\b({MONTH})\.? ([0-9]{{1,2}})(?:st|nd|rd|th)?(?:,? (20[0-9]{{2}}))?\b", re.I)
TIME = re.compile(r"\b([0-9]{1,2})(?::([0-9]{2}))?\s*([ap])\.?m\.?"
                  r"\s*(E\.?T\.?|C\.?T\.?|M\.?T\.?|P\.?T\.?|(?:Eastern|Central|Mountain|Pacific)"
                  r"(?: Standard| Daylight)? Time)\b", re.I)
CALL = re.compile(r"\b(?:conference call|earnings call|live webcast)\b", re.I)
REPLAY = re.compile(r"\b(?:replay|recording|rebroadcast|archived (?:webcast|version|broadcast))\b", re.I)
CLOCKS = {"e": "America/New_York", "c": "America/Chicago", "m": "America/Denver", "p": "America/Los_Angeles"}


def parse_announced_call(raw, *, known_date=None):
    """Accept one explicit call time, carrying a nearby known year only if omitted."""
    soup = BeautifulSoup(raw, "html.parser")
    matches = set()
    for element in soup.find_all(["p", "li"]):
        text = " ".join(element.get_text(" ", strip=True).split())
        call = CALL.search(text)
        if not call or REPLAY.search(text):
            continue
        times = list(TIME.finditer(text, call.end()))
        if len(times) != 1:
            continue
        when, = times
        dates_in_clause = list(DATE.finditer(text, call.end()))
        dates_before = list(DATE.finditer(text, 0, call.start()))
        if len(dates_in_clause) == 1:
            day = dates_in_clause[0]
        elif not dates_in_clause and dates_before:
            day = dates_before[-1]
        else:
            continue
        month, dd, year = day.groups()
        if not year and known_date is None:
            continue
        hour, minute, meridiem, zone = when.groups()
        stamp = f"{month[:3]} {dd} {year or known_date.year} {hour}:{minute or '00'} {meridiem.upper()}M"
        local = datetime.strptime(stamp, "%b %d %Y %I:%M %p").replace(tzinfo=ZoneInfo(CLOCKS[zone[0].lower()]))
        if not year and abs((local.date() - known_date).days) > 31:
            continue
        if local.utcoffset() != local.replace(fold=1).utcoffset():
            continue
        matches.add(local.astimezone(ZONE).isoformat())
    if len(matches) != 1:
        raise ValueError("Publisher page did not identify one unambiguous conference call")
    return matches.pop()


def fetch(url):
    request = Request(url, headers={"User-Agent": "NightDesk earnings calendar evidence check"})
    with urlopen(request, timeout=15) as response:
        if urlsplit(response.url).hostname != urlsplit(url).hostname:
            raise ValueError("Publisher moved the announcement to another host")
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("Publisher response exceeded the size limit")
        return raw


def refresh(feed, *, checked_at, load=fetch):
    if checked_at.utcoffset() is None:
        raise ValueError("Calendar check timestamps require a timezone")
    clock = checked_at.astimezone(UTC).isoformat()
    updated = deepcopy(feed)
    diagnostics = []
    for row in updated["events"]:
        source = urlsplit(row["source_url"])
        if source.scheme != "https" or source.netloc != ISSUER_HOSTS.get(row["ticker"]):
            raise ValueError("Calendar source is outside the issuer's configured publication host")
        identity = f'{row["ticker"]}:{row["period"]}'
        try:
            raw = load(row["source_url"])
            proposed = parse_announced_call(raw, known_date=datetime.fromisoformat(row["call_at"]).date())
        except (OSError, ValueError) as problem:
            diagnostics.append({"event_id": identity, "status": "retained", "reason": type(problem).__name__})
            continue
        if proposed != row["call_at"]:
            row.setdefault("revisions", []).append({
                "previous_call_at": row["call_at"], "call_at": proposed, "checked_at": clock,
                "source_sha256": sha256(raw).hexdigest(),
            })
            row["call_at"] = proposed
        row["checked_at"] = clock
        row["source_sha256"] = sha256(raw).hexdigest()
        diagnostics.append({"event_id": identity, "status": "confirmed"})
    return updated, diagnostics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("calendar", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.calendar.resolve() == args.output.resolve():
        parser.error("Write the candidate calendar to a separate file")
    feed = json.loads(args.calendar.read_bytes())
    result, diagnostics = refresh(feed, checked_at=datetime.now(UTC))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(diagnostics, indent=2))


if __name__ == "__main__":
    main()
