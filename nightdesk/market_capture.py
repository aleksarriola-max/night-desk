"""Capture Micron and Nasdaq Composite regular closes for a release-only replay."""
import argparse
import csv
import hashlib
import io
import json
import re
from time import sleep
from datetime import date, datetime, time, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from .replay import closed_weekdays_between, timestamp

EASTERN = ZoneInfo("America/New_York")
CALENDAR = "https://www.nasdaq.com/market-activity/stock-market-holiday-schedule?lang=en"
CALENDAR_CANONICAL = CALENDAR.partition("?")[0]
BENCHMARK_TABLE = "https://fred.stlouisfed.org/data/NASDAQCOM"


MICRON_MONTHLY_SOURCE = "https://quantellect.ai/us/stocks/nasdaq/mu/price-history/"


def download(url, user_agent="NightDesk verification/1.0"):
    request = Request(url, headers={"User-Agent": user_agent})
    with urlopen(request, timeout=30) as response:
        return response.read()


def monthly_equity_closes(raw, month):
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(raw, "html.parser")
    expected = date.fromisoformat(month + "-01")
    prices = {}
    for table in soup.find_all("table"):
        header = table.find("tr")
        columns = [cell.get_text(strip=True) for cell in header.find_all("th")] if header else []
        if not columns or columns[0] != "Date" or "Close" not in columns:
            continue
        position = columns.index("Close")
        for row in table.find_all("tr")[1:]:
            cells = [cell.get_text(" ", strip=True) for cell in row.find_all(["th", "td"], recursive=False)]
            if len(cells) <= position:
                continue
            day = datetime.strptime(f"{expected.year} {cells[0]}", "%Y %b %d").date()
            if day.month != expected.month:
                raise ValueError("Monthly price table contains an unexpected month")
            prices[day.isoformat()] = cells[position].replace(",", "")
    if not prices:
        raise ValueError(f"Missing monthly equity prices for {month}")
    return prices


def fetch_market_document(url):
    for attempt in range(3):
        try:
            return download(url)
        except HTTPError as exc:
            if exc.code not in (429, 502, 503, 504) or attempt == 2:
                raise
        except (TimeoutError, URLError):
            if attempt == 2:
                raise
        sleep(2 ** attempt)


def benchmark_closes(day, fetch):
    dates = f"cosd={day}&coed={day + timedelta(days=7)}"
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&{dates}"
    try:
        raw = fetch(url)
    except (TimeoutError, URLError):
        url = BENCHMARK_TABLE
        raw = fetch(url)
        rows = dict(re.findall(r"^[ \t]*#(\d{4}-\d{2}-\d{2})\|[ \t]*([0-9.]+)[ \t\r]*$", raw.decode("utf-8"), re.MULTILINE))
        if not rows:
            raise ValueError("The FRED Nasdaq Composite table has no recognizable observations")
        start, end = day.isoformat(), (day + timedelta(days=7)).isoformat()
        return {key: value for key, value in rows.items() if start <= key <= end}, url, raw
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    return {row["observation_date"]: row["NASDAQCOM"] for row in rows}, url, raw


def nasdaq_calendar_exceptions(raw):
    from bs4 import BeautifulSoup

    exceptions = {}
    for table in BeautifulSoup(raw, "html.parser").find_all("table"):
        rows = [[cell.get_text(" ", strip=True) for cell in row.find_all(("th", "td"), recursive=False)]
                for row in table.find_all("tr")]
        if not rows or [cell.casefold() for cell in rows[0]] != ["holiday", "date", "market status"]:
            continue
        for cells in rows[1:]:
            if len(cells) != 3:
                continue
            holiday, date_text, status = cells
            day = datetime.strptime(date_text, "%B %d, %Y").date().isoformat()
            if status.casefold() == "closed":
                exceptions[day] = None
            elif hours := re.fullmatch(r"(\d{1,2}):(\d{2})\s*([ap])\.?m\.?(?:\s+ET)?", status, re.IGNORECASE):
                hour, minute, meridiem = hours.groups()
                exceptions[day] = time(int(hour) % 12 + (12 if meridiem.casefold() == "p" else 0), int(minute))
            elif "early close" in holiday.casefold():
                raise ValueError(f"Unrecognized Nasdaq early close time on {day}")
    if not exceptions:
        raise ValueError("Nasdaq calendar contains no recognized session exceptions")
    return exceptions


def session_close(day, provided, exceptions):
    if day not in exceptions:
        return provided or time(16)
    scheduled = exceptions[day]
    if scheduled is None:
        raise ValueError(f"Nasdaq calendar shows no regular session on {day}")
    if provided is not None and provided != scheduled:
        raise ValueError(f"Requested close differs from the Nasdaq calendar on {day}")
    return scheduled


class NasdaqCalendarUnavailable(ValueError):
    """Neither official Nasdaq URL supplied a usable session calendar."""


def read_nasdaq_calendar(fetch, *, year=None):
    failures = []
    for url in (CALENDAR, CALENDAR_CANONICAL):
        try:
            document = fetch(url)
            exceptions = nasdaq_calendar_exceptions(document)
            if year is not None and not any(day.startswith(f"{year}-") for day in exceptions):
                raise ValueError(f"Nasdaq calendar has no session exceptions for {year}")
        except (OSError, ValueError) as exc:
            failures.append(f"{url}: {exc}")
        else:
            return document
    details = " | ".join(failures)
    raise NasdaqCalendarUnavailable(
        f"Nasdaq calendar download failed ({details}). "
        "Supply the saved official HTML with --calendar-document."
    )


def expected_market_closes(release, raw_calendar):
    """Get the expected regular-close window from the issuer's actual release time."""
    release = release.astimezone(EASTERN)
    day = release.date()
    exceptions = nasdaq_calendar_exceptions(raw_calendar)
    years = {int(key[:4]) for key in exceptions}
    if day.year not in years or day.weekday() >= 5:
        raise ValueError("The Nasdaq calendar does not cover a regular release session")
    first = datetime.combine(day, session_close(day.isoformat(), None, exceptions), EASTERN)
    if release <= first:
        raise ValueError("This capture requires an after-close release")
    for offset in range(1, 8):
        candidate = day + timedelta(days=offset)
        if candidate.year not in years:
            raise ValueError("The Nasdaq calendar does not cover the next session")
        if candidate.weekday() < 5 and exceptions.get(candidate.isoformat(), time(16)) is not None:
            close = session_close(candidate.isoformat(), None, exceptions)
            return first, datetime.combine(candidate, close, EASTERN)
    raise ValueError("The Nasdaq calendar has no next regular session within one week")


class MarketClosesPending(ValueError):
    """The release or one of the regular closing observations is still pending."""

    def __init__(self, message, *, missing_closes=None):
        super().__init__(message)
        self.missing_closes = missing_closes or {}


def capture(case, *, now, fetch=fetch_market_document, release_close=None, next_close=None, use_calendar=False):
    if (case["ticker"], case["benchmark"]) != ("MU", "Nasdaq Composite"):
        raise ValueError("This capture supports Micron and the Nasdaq Composite")
    release = timestamp(case["sources"]["release"]["available"]).astimezone(EASTERN)
    day = release.date()
    if release > now:
        raise MarketClosesPending("The release time is still in the future")

    before = day.isoformat()
    raw_calendar = read_nasdaq_calendar(fetch, year=day.year) if use_calendar else None
    if use_calendar:
        expected_first, expected_last = expected_market_closes(release, raw_calendar)
        if expected_last > now:
            raise MarketClosesPending("The next closing window is still in the future")
        after = expected_last.date().isoformat()
    index, benchmark_url, benchmark_raw = benchmark_closes(day, fetch)
    if not use_calendar:
        if index.get(before, "") in ("", "."):
            raise MarketClosesPending(f"Awaiting the Nasdaq Composite close for {before}")
        after = next((key for key in sorted(index) if key > before and index[key] not in ("", ".")), None)
        if after is None:
            raise MarketClosesPending("Awaiting the next published Nasdaq Composite close")
    after_day = date.fromisoformat(after)
    calendar_document = {}
    exceptions = {}
    intervening = [day + timedelta(days=offset) for offset in range(1, (after_day - day).days)]
    weekdays = {candidate.isoformat() for candidate in intervening if candidate.weekday() < 5}
    if weekdays or use_calendar:
        raw = raw_calendar if use_calendar else read_nasdaq_calendar(fetch, year=day.year)
        exceptions = nasdaq_calendar_exceptions(raw)
        unconfirmed = sorted(weekdays - {key for key, close in exceptions.items() if close is None})
        if unconfirmed:
            raise ValueError("Nasdaq calendar does not confirm closure on " + ", ".join(unconfirmed))
        for key in weekdays:
            # FRED can either post a blank observation or omit the date entirely.
            index.setdefault(key, "")
        calendar_document = {"calendar": {"url": CALENDAR, "sha256": hashlib.sha256(raw).hexdigest(),
                                          "confirmed_closed_dates": sorted(weekdays)}}
    closed = closed_weekdays_between(before, after, index)
    first = datetime.combine(day, session_close(before, release_close, exceptions), EASTERN)
    last = datetime.combine(after_day, session_close(after, next_close, exceptions), EASTERN)
    if use_calendar and (first, last) != (expected_first, expected_last):
        raise ValueError("Published price window disagrees with the scheduled Nasdaq window")
    if release <= first:
        raise ValueError("This capture requires an after-close release")
    if last > now:
        raise MarketClosesPending("The next closing window is still in the future")

    monthly, equity = [], {}
    for month in sorted({before[:7], after[:7]}):
        url = MICRON_MONTHLY_SOURCE + month
        raw = fetch(url)
        equity.update(monthly_equity_closes(raw, month))
        monthly.append({"month": month, "url": url, "sha256": hashlib.sha256(raw).hexdigest()})
    missing_closes = {
        key: closing_day for key, table, closing_day in (
            ("before_close", equity, before), ("after_close", equity, after),
            ("benchmark_before_close", index, before), ("benchmark_after_close", index, after),
        ) if table.get(closing_day, "") in ("", ".")
    }
    if missing_closes:
        if "benchmark_before_close" in missing_closes:
            message = f"Awaiting the Nasdaq Composite close for {before}"
        elif "benchmark_after_close" in missing_closes:
            message = "Awaiting the next published Nasdaq Composite close"
        else:
            message = "Awaiting Micron stock closes for both market sessions"
        raise MarketClosesPending(message, missing_closes=missing_closes)

    return {
        "ticker": "MU", "benchmark": "Nasdaq Composite", "captured_at": now.isoformat(),
        "window": {
            "timing": "after_close", "before_close": first.isoformat(), "after_close": last.isoformat(),
            "release_session_open": datetime.combine(day, time(9, 30), EASTERN).isoformat(),
            "release_session_close": first.isoformat(), "quote_basis": "split-adjusted-close",
            "split_factor": "1", "calendar_source": CALENDAR,
        },
        "sources": {
            "equity": {"url": monthly[0]["url"], "documents": monthly},
            "benchmark": {"url": benchmark_url, "sha256": hashlib.sha256(benchmark_raw).hexdigest()},
            **calendar_document,
        },
        "source_rows": {"before_close": equity[before], "after_close": equity[after],
                        "benchmark_before_close": index[before], "benchmark_after_close": index[after]},
        "intervening_closed_weekdays": closed,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path, help="release-only Micron replay")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--documents-dir", type=Path, help="retain source bytes under their SHA-256 hashes")
    parser.add_argument("--verify", action="store_true", help="rebuild the existing receipt from retained bytes without network access")
    parser.add_argument("--calendar-document", type=Path, help="use a saved copy of Nasdaq's published schedule")
    parser.add_argument("--release-close", type=time.fromisoformat, help="release session close in Eastern time")
    parser.add_argument("--next-close", type=time.fromisoformat, help="next session close in Eastern time")
    args = parser.parse_args()
    if args.verify and args.documents_dir is None:
        parser.error("--verify requires --documents-dir")
    case = json.loads(args.release.read_bytes())
    try:
        if args.verify:
            verify_documents(case, json.loads(args.output.read_bytes()), args.documents_dir)
            print("Market receipt verified against retained documents.")
            return

        def fetch(url):
            if url == CALENDAR and args.calendar_document is not None:
                raw = args.calendar_document.read_bytes()
            else:
                raw = fetch_market_document(url)
            if args.documents_dir is not None:
                args.documents_dir.mkdir(parents=True, exist_ok=True)
                (args.documents_dir / hashlib.sha256(raw).hexdigest()).write_bytes(raw)
            return raw

        receipt = capture(case, now=datetime.now(EASTERN), fetch=fetch,
                          release_close=args.release_close, next_close=args.next_close,
                          use_calendar=args.calendar_document is not None)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


def market_documents(receipt):
    sources = receipt["sources"]
    source_docs = [sources["benchmark"], *sources["equity"]["documents"]]
    if calendar := sources.get("calendar"):
        source_docs.append(calendar)
    return {item["url"]: item["sha256"] for item in source_docs}


def verify_documents(case, receipt, directory):
    documents = market_documents(receipt)

    def fetch(url):
        digest = documents.get(url)
        if digest is None:
            raise URLError("Document URL absent from the stored receipt")
        if re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            raise ValueError("Invalid market document SHA-256")
        raw = (directory / digest).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Market document SHA-256 mismatch")
        return raw

    window = receipt["window"]
    rebuilt = capture(case, now=timestamp(receipt["captured_at"]), fetch=fetch,
                      use_calendar="calendar" in receipt["sources"],
                      release_close=timestamp(window["before_close"]).astimezone(EASTERN).time(),
                      next_close=timestamp(window["after_close"]).astimezone(EASTERN).time())
    if rebuilt != receipt:
        raise ValueError("Market receipt differs from the retained documents")


if __name__ == "__main__":
    main()
