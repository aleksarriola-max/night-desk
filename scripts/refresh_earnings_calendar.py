"""Refresh known issuer announcements without inventing unpublished dates."""
import argparse
from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from nightdesk.calendar_sources import DISCOVERY_INDEXES, ISSUER_HOSTS


ZONE = ZoneInfo("America/New_York")
MONTH = r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?"
ANNOUNCEMENT_PATHS = {
    "ACN": "/news/",
    "MU": "/news/press-release/",
    "NKE": "/investors/news-events-and-reports/investor-news/investor-news-details/",
    "ORCL": "/investor-news/news-details/",
}
SCHEDULE_TITLE = re.compile(r"\b(?:sets the date|to announce|to report|schedules|announces)\b", re.I)
EARNINGS_TITLE = re.compile(r"\b(?:earnings|quarter.{0,40}results)\b", re.I)
QUARTER_NUMBER = {"first": "1", "second": "2", "third": "3", "fourth": "4"}
QUARTER = re.compile(r"\b(?:Q([1-4])|(?:fiscal[ -]+)?(first|second|third|fourth)[ -]+quarter)\b", re.I)
FISCAL = re.compile(r"\b(?:fiscal(?:[ -]+year)?[ -]+|FY[ -]*)(20[0-9]{2}|[0-9]{2})\b", re.I)
MAX_CANDIDATES = 4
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
        if year:
            call_year = int(year)
        else:
            call_year = known_date.year
            month_name = month[:3].lower()
            if known_date.month == 12 and month_name == "jan":
                call_year += 1
            elif known_date.month == 1 and month_name == "dec":
                call_year -= 1
        stamp = f"{month[:3]} {dd} {call_year} {hour}:{minute or '00'} {meridiem.upper()}M"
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
        latest = max(
            (datetime.fromisoformat(row[key]) for key in ("checked_at", "last_failed_check_at") if row.get(key)),
            default=None,
        )
        if latest is not None and checked_at <= latest:
            diagnostics.append({"event_id": identity, "status": "stale_check", "latest_check_at": latest.isoformat()})
            continue
        try:
            raw = load(row["source_url"])
            proposed = parse_announced_call(raw, known_date=datetime.fromisoformat(row["call_at"]).date())
        except (OSError, ValueError) as problem:
            row["last_failed_check_at"] = clock
            diagnostics.append({"event_id": identity, "status": "retained", "reason": type(problem).__name__,
                                "call_at": row["call_at"], "last_confirmed_at": row.get("checked_at")})
            continue
        previous_at = row["call_at"]
        if proposed != previous_at:
            row.setdefault("revisions", []).append({
                "previous_call_at": row["call_at"], "call_at": proposed, "checked_at": clock,
                "source_sha256": sha256(raw).hexdigest(),
            })
            row["call_at"] = proposed
        row.pop("last_failed_check_at", None)
        row["checked_at"] = clock
        row["source_sha256"] = sha256(raw).hexdigest()
        diagnostics.append({"event_id": identity, "status": "revised" if proposed != previous_at else "confirmed",
                            "previous_call_at": previous_at, "call_at": proposed, "last_confirmed_at": clock})
    return updated, diagnostics


def explicit_period(text):
    quarter, year = QUARTER.search(text), FISCAL.search(text)
    if not quarter or not year:
        return None
    number = quarter[1] or QUARTER_NUMBER[quarter[2].lower()]
    fiscal = year[1] if len(year[1]) == 4 else "20" + year[1]
    return f"Q{number} FY{fiscal}"


def announcement_links(index, raw, ticker):
    """Find bounded issuer-owned announcement links, excluding results and unrelated webcasts."""
    host = ISSUER_HOSTS[ticker]
    prefix = ANNOUNCEMENT_PATHS[ticker]
    links = {}
    for anchor in BeautifulSoup(raw, "html.parser").find_all("a", href=True):
        url = urlsplit(urljoin(index, anchor["href"]))
        if ticker == "NKE" and url.netloc == "investors.nike.com":
            url = url._replace(netloc=host)
        if url.scheme != "https" or url.netloc != host or not url.path.lower().startswith(prefix):
            continue
        normalized = url._replace(query="", fragment="").geturl()
        title = " ".join(anchor.get_text(" ", strip=True).split())
        label = anchor.get("aria-label") or anchor.get("title") or ""
        slug = " ".join(part.replace("-", " ") for part in url.path.split("/") if part)
        hints = (title, label, slug)
        if ticker == "NKE" and not any(re.search(r"conference call|sets the date", hint, re.I) for hint in hints):
            continue
        if any(SCHEDULE_TITLE.search(hint) and EARNINGS_TITLE.search(hint) for hint in hints):
            links.setdefault(normalized, title)
        if len(links) >= MAX_CANDIDATES:
            break
    return links.items()


def discover(feed, *, checked_at, load=fetch, render_index=None):
    """Append newly confirmed future calls for configured issuers to a review candidate."""
    if checked_at.utcoffset() is None:
        raise ValueError("Discovery timestamps require a timezone")
    updated = deepcopy(feed)
    existing = {(row["ticker"], row["period"]) for row in updated["events"]}
    known_urls = {row["source_url"].rstrip("/") for row in updated["events"]}
    issuers = {row["ticker"]: row["issuer"] for row in updated["events"]}
    diagnostics = []
    for ticker, issuer in sorted(issuers.items()):
        index = DISCOVERY_INDEXES.get(ticker)
        if index is None:
            continue
        attempts = {}
        try:
            links = list(announcement_links(index, load(index), ticker))
            attempts["http"] = "links_found" if links else "no_links"
        except (OSError, ValueError) as problem:
            links = None
            attempts["http"] = f"HTTP {problem.code}" if isinstance(problem, HTTPError) else type(problem).__name__
        if not links and render_index is not None:
            try:
                links = list(announcement_links(index, render_index(index, ticker), ticker))
                attempts["browser"] = "links_found" if links else "no_links"
            except (OSError, ValueError) as problem:
                links = None
                attempts["browser"] = f"HTTP {problem.code}" if isinstance(problem, HTTPError) else type(problem).__name__
        if links is None:
            diagnostics.append({"ticker": ticker, "status": "index_unavailable", "index_url": index,
                                "attempts": attempts})
            continue
        added = 0
        for url, title in links:
            if url.rstrip("/") in known_urls:
                continue
            try:
                raw = load(url)
                soup = BeautifulSoup(raw, "html.parser")
                headings = " ".join(heading.get_text(" ", strip=True) for heading in soup.find_all("h1", limit=2))
                period = explicit_period(title) or explicit_period(headings)
                if not period or (ticker, period) in existing:
                    continue
                call_at = parse_announced_call(raw)
                if datetime.fromisoformat(call_at) <= checked_at:
                    continue
            except (OSError, ValueError):
                continue
            updated["events"].append({
                "ticker": ticker, "issuer": issuer, "period": period, "call_at": call_at,
                "release_note": "See the issuer announcement for release timing",
                "source_url": url, "checked_at": checked_at.astimezone(UTC).isoformat(),
                "source_sha256": sha256(raw).hexdigest(), "discovered_from": index,
            })
            existing.add((ticker, period))
            known_urls.add(url.rstrip("/"))
            added += 1
        diagnostics.append({"ticker": ticker, "index_url": index,
                            "status": "index_checked" if links else "no_parseable_links",
                            "candidate_links": len(links), "added": added})
    return updated, diagnostics


def render_issuer_index(page, url, ticker):
    from playwright.sync_api import Error, TimeoutError

    try:
        response = page.goto(url, wait_until="domcontentloaded", timeout=12_000)
    except Error as exc:
        raise ValueError("Issuer index could not be rendered") from exc
    if response is not None and not response.ok:
        raise HTTPError(url, response.status, "Issuer index request failed", None, None)
    if response is None or urlsplit(page.url).netloc != urlsplit(url).netloc:
        raise ValueError("Issuer index did not return a successful same-host page")
    try:
        page.locator(f'a[href*="{ANNOUNCEMENT_PATHS[ticker]}"]').first.wait_for(state="attached", timeout=5_000)
    except TimeoutError:
        pass
    return page.content().encode("utf-8")


def refresh_summary(diagnostics):
    """Give operators enough context to review a candidate without promoting it."""
    rows = ["### Earnings calendar candidate", "",
            "| Event or issuer | Outcome | Publication evidence |",
            "| --- | --- | --- |"]
    for item in diagnostics:
        identity = item.get("event_id") or item["ticker"]
        status = item["status"]
        if status == "revised":
            details = f'{item["previous_call_at"]} → {item["call_at"]}'
        elif status == "retained":
            confirmed = item.get("last_confirmed_at") or "confirmation time unavailable"
            details = f'{item["call_at"]} retained. Last confirmed {confirmed}. {item["reason"]}.'
        elif status == "stale_check":
            details = f'Existing check at {item["latest_check_at"]} kept.'
        elif status == "confirmed":
            details = f'{item["call_at"]} confirmed at {item["last_confirmed_at"]}.'
        elif status == "index_checked":
            details = f'{item["candidate_links"]} announcement links reviewed, {item["added"]} calls added.'
        elif status == "no_parseable_links":
            details = "No announcement links parsed from this issuer index."
        else:
            attempts = item.get("attempts", {})
            detail = ", ".join(f"{method}: {outcome}" for method, outcome in attempts.items())
            details = "Issuer index unavailable. Existing events were retained."
            if detail:
                details += f" Attempts: {detail}."
        cells = [escape(str(value)).replace("|", "&#124;") for value in (identity, status.replace("_", " "), details)]
        rows.append("| " + " | ".join(cells) + " |")
    return "\n".join(rows) + "\n"
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("calendar", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--discover", action="store_true", help="also discover new future calls from issuer indexes")
    parser.add_argument("--render-index", action="store_true", help="render JavaScript-driven issuer indexes with Chromium")
    parser.add_argument("--chromium", help="optional path to an installed Chromium executable")
    args = parser.parse_args()
    if args.render_index and not args.discover:
        parser.error("--render-index requires --discover")
    if args.calendar.resolve() == args.output.resolve():
        parser.error("Write the candidate calendar to a separate file")
    feed = json.loads(args.calendar.read_bytes())
    now = datetime.now(UTC)
    result, diagnostics = refresh(feed, checked_at=now)
    if args.render_index:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=args.chromium)
            page = browser.new_page()
            result, discovery = discover(result, checked_at=now,
                                         render_index=lambda url, ticker: render_issuer_index(page, url, ticker))
        diagnostics += discovery
    elif args.discover:
        result, discovery = discover(result, checked_at=now)
        diagnostics += discovery
    if args.discover:
        result["discovery"] = {"checked_at": now.isoformat(), "issuers": discovery}
    from scripts.review_workspaces import calendar_events

    calendar_events(result)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    if summary_path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary_path).open("a", encoding="utf-8") as log:
            log.write(refresh_summary(diagnostics))
    print(json.dumps(diagnostics, indent=2))


if __name__ == "__main__":
    main()
