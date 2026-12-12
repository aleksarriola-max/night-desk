"""Capture Micron and Nasdaq Composite regular closes for a release-only replay."""
import argparse
import csv
import hashlib
import io
import json
import re
import sys
from time import sleep
from datetime import datetime, time, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk.replay import closed_weekdays_between, timestamp
from scripts.check_market_closes import MICRON_MONTHLY_SOURCE, monthly_equity_closes, download

EASTERN = ZoneInfo("America/New_York")
CALENDAR = "https://www.nasdaq.com/market-activity/stock-market-holiday-schedule"
BENCHMARK_TABLE = "https://fred.stlouisfed.org/data/NASDAQCOM"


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


def capture(case, *, now, fetch=fetch_market_document, release_close=time(16), next_close=time(16)):
    if (case["ticker"], case["benchmark"]) != ("MU", "Nasdaq Composite"):
        raise ValueError("This capture supports Micron and the Nasdaq Composite")
    release = timestamp(case["sources"]["release"]["available"]).astimezone(EASTERN)
    day = release.date()
    first = datetime.combine(day, release_close, EASTERN)
    if release <= first:
        raise ValueError("This capture requires an after-close release")
    if release > now:
        raise ValueError("The release time is still in the future")

    index, benchmark_url, benchmark_raw = benchmark_closes(day, fetch)
    before = day.isoformat()
    if index.get(before, "") in ("", "."):
        raise ValueError(f"Awaiting the Nasdaq Composite close for {before}")
    after = next((key for key in sorted(index) if key > before and index[key] not in ("", ".")), None)
    if after is None:
        raise ValueError("Awaiting the next published Nasdaq Composite close")
    closed = closed_weekdays_between(before, after, index)
    last = datetime.combine(datetime.fromisoformat(after).date(), next_close, EASTERN)
    if last > now:
        raise ValueError("The next closing window is still in the future")

    monthly, equity = [], {}
    for month in sorted({before[:7], after[:7]}):
        url = MICRON_MONTHLY_SOURCE + month
        raw = fetch(url)
        equity.update(monthly_equity_closes(raw, month))
        monthly.append({"month": month, "url": url, "sha256": hashlib.sha256(raw).hexdigest()})
    if before not in equity or after not in equity:
        raise ValueError("Awaiting Micron stock closes for both market sessions")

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
        },
        "source_rows": {"before_close": equity[before], "after_close": equity[after],
                        "benchmark_before_close": index[before], "benchmark_after_close": index[after]},
        "intervening_closed_weekdays": closed,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path, help="release-only Micron replay")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--release-close", type=time.fromisoformat, default=time(16), help="release session close in Eastern time")
    parser.add_argument("--next-close", type=time.fromisoformat, default=time(16), help="next session close in Eastern time")
    args = parser.parse_args()
    case = json.loads(args.release.read_bytes())
    try:
        receipt = capture(case, now=datetime.now(EASTERN), release_close=args.release_close, next_close=args.next_close)
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
