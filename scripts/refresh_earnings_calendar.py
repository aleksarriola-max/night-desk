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
DATE = re.compile(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December) "
                  r"[0-9]{1,2}, 20[0-9]{2}\b", re.I)
TIME = re.compile(r"\b([0-9]{1,2})(?::([0-9]{2}))?\s*([ap])\.?m\.?"
                  r"\s*(?:E\.?T\.?\b|Eastern(?: Standard| Daylight)? Time\b)", re.I)
CALL = re.compile(r"\b(?:conference call|earnings call|live webcast)\b", re.I)
REPLAY = re.compile(r"\b(?:replay|recording|rebroadcast|archived webcast)\b", re.I)


def parse_announced_call(raw):
    """Accept one explicit Eastern event date/time in publisher call text."""
    soup = BeautifulSoup(raw, "html.parser")
    matches = set()
    for element in soup.find_all(["p", "li"]):
        text = element.get_text(" ", strip=True).replace("\u00a0", " ")
        if not CALL.search(text) or REPLAY.search(text):
            continue
        days, times = DATE.findall(text), list(TIME.finditer(text))
        if len(set(days)) != 1 or len(times) != 1:
            continue
        hour, minute, period = times[0].groups()
        call = datetime.strptime(f"{days[0]} {hour}:{minute or '00'} {period.upper()}M",
                                 "%B %d, %Y %I:%M %p").replace(tzinfo=ZONE)
        if call.fold != call.replace(fold=1).fold and call.utcoffset() != call.replace(fold=1).utcoffset():
            continue
        matches.add(call.isoformat())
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
            proposed = parse_announced_call(raw)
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
