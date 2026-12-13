"""Independently cross-check NVDA, AMD and AVGO event windows against dated close tables."""
import argparse
import csv
import hashlib
import io
import json
import sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk.market_capture import MICRON_MONTHLY_SOURCE, download, monthly_equity_closes
from nightdesk.replay import closed_weekdays_between, replay

EQUITY_URL = "https://chartexchange.com/symbol/nasdaq-nvda/historical/"
PEER_EQUITY_URL = "https://chartexchange.com/symbol/nasdaq-amd/historical/"
AVGO_WINDOWS = {
    "avgo-fy26q1": "https://query1.finance.yahoo.com/v8/finance/chart/AVGO?period1=1772582400&period2=1772755200&interval=1d",
    "avgo-fy26q2": "https://query1.finance.yahoo.com/v8/finance/chart/AVGO?period1=1780444800&period2=1780617600&interval=1d",
    "avgo-fy26q3": "https://query1.finance.yahoo.com/v8/finance/chart/AVGO?period1=1788307200&period2=1788480000&interval=1d",
    "avgo-fy26q4": "https://query1.finance.yahoo.com/v8/finance/chart/AVGO?period1=1796774400&period2=1796947200&interval=1d",
    "avgo-fy25q1": "https://query1.finance.yahoo.com/v8/finance/chart/AVGO?period1=1741219200&period2=1741392000&interval=1d",
    "avgo-fy25q2": "https://query1.finance.yahoo.com/v8/finance/chart/AVGO?period1=1749081600&period2=1749254400&interval=1d",
}
SECOND_PEER_EQUITY_URL = "https://chartexchange.com/symbol/nasdaq-avgo/historical/"
MICRON_URL = "https://chartexchange.com/symbol/nasdaq-mu/historical/"
MICRON_MONTHS = ("2021-12", "2022-03", "2022-06", "2022-07", "2022-09", "2022-12", "2023-03", "2023-06", "2023-09", "2023-12", "2024-03", "2024-06", "2024-09", "2025-03", "2025-06")
MICRON_DECEMBER_URL = ("https://query1.finance.yahoo.com/v8/finance/chart/MU"
                       "?period1=1734480000&period2=1734652800&interval=1d")
NVIDIA_MAY_URL = "https://query1.finance.yahoo.com/v8/finance/chart/NVDA?period1=1748390400&period2=1748563200&interval=1d"
NVIDIA_MAY_2024_URL = 'https://query1.finance.yahoo.com/v8/finance/chart/NVDA?period1=1716336000&period2=1716508800&interval=1d'
NVIDIA_AUGUST_URL = 'https://query1.finance.yahoo.com/v8/finance/chart/NVDA?period1=1724803200&period2=1724976000&interval=1d'
NVIDIA_NOVEMBER_URL = 'https://query1.finance.yahoo.com/v8/finance/chart/NVDA?period1=1732060800&period2=1732233600&interval=1d'
NVIDIA_FEBRUARY_URL = "https://query1.finance.yahoo.com/v8/finance/chart/NVDA?period1=1740528000&period2=1740700800&interval=1d"
AMD_HISTORIC_WINDOWS = {
    "amd-fy23q4": "https://query1.finance.yahoo.com/v8/finance/chart/AMD?period1=1706572800&period2=1706745600&interval=1d",
    "amd-fy24q1": "https://query1.finance.yahoo.com/v8/finance/chart/AMD?period1=1714435200&period2=1714608000&interval=1d",
    "amd-fy24q2": "https://query1.finance.yahoo.com/v8/finance/chart/AMD?period1=1722297600&period2=1722470400&interval=1d",
    "amd-fy24q4": "https://query1.finance.yahoo.com/v8/finance/chart/AMD?period1=1738627200&period2=1738800000&interval=1d",
    "amd-fy25q1": "https://query1.finance.yahoo.com/v8/finance/chart/AMD?period1=1746489600&period2=1746662400&interval=1d",
    "amd-fy25q2": "https://query1.finance.yahoo.com/v8/finance/chart/AMD?period1=1754352000&period2=1754524800&interval=1d",
}
AMD_MAY_2026_URL = "https://query1.finance.yahoo.com/v8/finance/chart/AMD?period1=1777939200&period2=1778112000&interval=1d"
AMD_AUGUST_2026_URL = "https://query1.finance.yahoo.com/v8/finance/chart/AMD?period1=1785801600&period2=1785974400&interval=1d"
AMD_FEBRUARY_2026_URL = "https://query1.finance.yahoo.com/v8/finance/chart/AMD?period1=1770076800&period2=1770249600&interval=1d"
AMD_OCTOBER_URL = "https://quantellect.ai/us/stocks/nasdaq/amd/price-history/2024-10"
PEERS = {"amd-fy23q4": "AMD", "amd-fy24q1": "AMD", "mu-fy22q1": "MU", "mu-fy22q2": "MU", "mu-fy22q3": "MU", "mu-fy22q4": "MU", "avgo-fy26q1": "AVGO", "avgo-fy26q2": "AVGO", "avgo-fy26q3": "AVGO", "avgo-fy26q4": "AVGO", "avgo-fy25q1": "AVGO", "avgo-fy25q2": "AVGO", "amd-fy24q2": "AMD", "amd-fy24q4": "AMD", "amd-fy25q1": "AMD", "amd-fy25q2": "AMD", "amd-fy26q1": "AMD", "amd-fy26q2": "AMD", "amd-fy25q4": "AMD", "amd-fy26q3": "AMD", "amd-fy24q3": "AMD", "mu-fy23q1": "MU", "mu-fy23q2": "MU", "mu-fy23q3": "MU", "mu-fy23q4": "MU", "mu-fy24q1": "MU", "mu-fy24q2": "MU", "mu-fy24q3": "MU", "mu-fy24q4": "MU", "mu-fy25q1": "MU", "mu-fy25q2": "MU", "mu-fy25q3": "MU", "amd-fy25q3": "AMD", "avgo-fy25q3": "AVGO", "avgo-fy25q4": "AVGO", "mu-fy25q4": "MU", "mu-fy26q1": "MU", "mu-fy26q2": "MU", "mu-fy26q3": "MU", "mu-fy26q4": "MU"}
PERIODS = ("fy24q3", "fy24q4", "fy25q1", "fy25q2", "fy25q3", "fy25q4", "fy26q1", "fy26q2", "fy26q3", "q4", "q1", "q2", "q3", *PEERS)
INDEX_SEPTEMBER_2023_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2023-09-27&coed=2023-09-28"
INDEX_JUNE_2023_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2023-06-28&coed=2023-06-29"
INDEX_MARCH_2023_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2023-03-28&coed=2023-03-29"
INDEX_DECEMBER_2021_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2021-12-20&coed=2021-12-21"
INDEX_MARCH_2022_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2022-03-29&coed=2022-03-30"
INDEX_JUNE_2022_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2022-06-30&coed=2022-07-01"
INDEX_SEPTEMBER_2022_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2022-09-29&coed=2022-09-30"
INDEX_DECEMBER_2022_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2022-12-21&coed=2022-12-22"
INDEX_DECEMBER_2023_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2023-12-20&coed=2023-12-21"
INDEX_MARCH_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2024-03-20&coed=2024-03-21"
AMD_JANUARY_2024_INDEX_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2024-01-30&coed=2024-01-31"
AMD_APRIL_2024_INDEX_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2024-04-30&coed=2024-05-01"
INDEX_MAY_2024_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2024-05-22&coed=2024-05-23"
INDEX_AUGUST_2024_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2024-08-28&coed=2024-08-29"
INDEX_EARLY_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2024-06-26&coed=2024-06-27"
INDEX_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2024-09-25&coed=2026-11-18"


def equity_closes(raw):
    soup = BeautifulSoup(raw, "html.parser")
    for table in soup.find_all("table"):
        columns = [h.get_text(strip=True) for h in table.find_all("th")]
        if not columns or not columns[0].startswith("Date") or "Close" not in columns:
            continue
        ix = columns.index("Close")
        return {cells[0].get_text(strip=True): cells[ix].get_text(strip=True).replace(",", "")
                for row in table.find_all("tr") if len(cells := row.find_all("td")) > ix}
    raise ValueError("ChartExchange closing-price table unavailable")


def yahoo_daily_closes(raw, ticker):
    [series] = json.loads(raw)["chart"]["result"]
    if series["meta"]["symbol"] != ticker or series["meta"]["exchangeTimezoneName"] != "America/New_York":
        raise ValueError("Unexpected issuer or session timezone in Yahoo prices")
    [quote] = series["indicators"]["quote"]
    return {
        datetime.fromtimestamp(stamp, timezone.utc).date().isoformat(): rounded(Decimal(str(close)))
        for stamp, close in zip(series["timestamp"], quote["close"], strict=True)
    }


def rounded(value):
    return str(value.quantize(Decimal("0.01")))


def receipts(equities, index, periods=PERIODS):
    windows = {}
    for period in periods:
        fiscal_year = "26" if period == "q4" else "27"
        case_id = period if period.startswith("fy") else f"fy{fiscal_year}{period}"
        case_name = period if period in PEERS else f"nvda-{case_id}"
        case = replay(ROOT / "examples" / f"{case_name}.json")
        equity = equities[case["ticker"]]
        values = {}
        for key, table in (
            ("before_close", equity), ("after_close", equity),
            ("benchmark_before_close", index), ("benchmark_after_close", index),
        ):
            source_row = case["observations"][key]
            day = source_row["available"][:10]
            quote = Decimal(table[day])
            if quote != Decimal(source_row["value"]):
                raise ValueError(f"{period}: {key} differs for {day}")
            values[key] = quote
        stock_return = (values["after_close"] / values["before_close"] - 1) * 100
        market_return = (values["benchmark_after_close"] / values["benchmark_before_close"] - 1) * 100
        actual = {"close_to_close_return_pct": rounded(stock_return),
                  "benchmark_return_pct": rounded(market_return),
                  "return_vs_benchmark_pp": rounded(stock_return - market_return)}
        if any(case["metrics"][k] != v for k, v in actual.items()):
            raise ValueError(f"{period}: independently computed return differs")
        dates = [case["observations"][key]["available"][:10] for key in ("before_close", "after_close")]
        windows[period] = {
            "case": case_name,
            "input_sha256": case["input_sha256"],
            "dates": dates,
            "intervening_closed_weekdays": closed_weekdays_between(*dates, index),
            "source_rows": {key: str(value) for key, value in values.items()},
            "metrics": actual,
        }
    return windows


def verify_saved(path):
    captured = json.loads(path.read_text(encoding="utf-8-sig"))
    equities, index = {"NVDA": {}, "AMD": {}, "AVGO": {}, "MU": {}}, {}
    periods = tuple(captured["windows"])
    recent_additions = ("amd-fy23q4", "amd-fy24q1", "mu-fy22q1", "mu-fy22q2", "mu-fy22q3", "mu-fy22q4", "avgo-fy26q1", "avgo-fy26q2", "avgo-fy26q3", "avgo-fy26q4", "avgo-fy25q1", "avgo-fy25q2", "amd-fy24q2", "amd-fy24q4", "amd-fy25q1", "amd-fy25q2", "amd-fy26q1", "amd-fy26q2", "amd-fy25q4", "fy24q3", "fy24q4", "fy25q1", "fy25q2", "fy25q3", "amd-fy26q3", "fy26q1", "fy25q4", "mu-fy23q4", "mu-fy23q3", "mu-fy23q2", "mu-fy23q1", "amd-fy24q3")
    if set(periods) not in [set(PERIODS) - set(recent_additions[:count])
                            for count in range(len(recent_additions) + 1)]:
        raise ValueError("Saved market receipt has an unexpected case inventory")
    for period in periods:
        row = captured["windows"][period]
        before, after = row["dates"]
        equities[PEERS.get(period, "NVDA")].update({before: row["source_rows"]["before_close"], after: row["source_rows"]["after_close"]})
        index.update(row["intervening_closed_weekdays"])
        index.update({before: row["source_rows"]["benchmark_before_close"],
                      after: row["source_rows"]["benchmark_after_close"]})
    if receipts(equities, index, periods) != captured["windows"]:
        raise ValueError("Saved market receipt does not re-derive")
    return captured


EARLY_NVIDIA_WINDOWS = {
    "fy24q3": ("https://query1.finance.yahoo.com/v8/finance/chart/NVDA?period1=1700524800&period2=1700697600&interval=1d",
              "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2023-11-21&coed=2023-11-22"),
    "fy24q4": ("https://query1.finance.yahoo.com/v8/finance/chart/NVDA?period1=1708473600&period2=1708646400&interval=1d",
              "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2024-02-21&coed=2024-02-22"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, help="recompute from an independently captured JSON receipt")
    args = parser.parse_args()
    if args.receipt:
        print(json.dumps(verify_saved(args.receipt), indent=2))
        return
    equity_raw, index_raw = download(EQUITY_URL), download(INDEX_URL)
    peer_raw = download(PEER_EQUITY_URL)
    second_peer_raw = download(SECOND_PEER_EQUITY_URL)
    micron_raw = download(MICRON_URL)
    equities = {"MU": equity_closes(micron_raw), "NVDA": equity_closes(equity_raw), "AMD": equity_closes(peer_raw),
                "AVGO": equity_closes(second_peer_raw)}
    index = {row["observation_date"]: row["NASDAQCOM"]
             for row in csv.DictReader(io.StringIO(index_raw.decode("utf-8-sig")))}
    # Extend the shared FRED response to the December Broadcom event.
    avgo_december_index = download("https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2026-12-09&coed=2026-12-10")
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(avgo_december_index.decode("utf-8-sig")))})
    # The shared FRED response starts after the July 2024 AMD event.
    amd_july_index = download("https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2024-07-30&coed=2024-07-31")
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(amd_july_index.decode("utf-8-sig")))})
    amd_january_index = download(AMD_JANUARY_2024_INDEX_URL)
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(amd_january_index.decode("utf-8-sig")))})
    amd_april_index = download(AMD_APRIL_2024_INDEX_URL)
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(amd_april_index.decode("utf-8-sig")))})
    amd_later_sources = {}
    avgo_sources = {}
    for period, url in AVGO_WINDOWS.items():
        raw = download(url, user_agent="Mozilla/5.0")
        equities["AVGO"].update(yahoo_daily_closes(raw, "AVGO"))
        avgo_sources[period] = {"url": url, "body_sha256": hashlib.sha256(raw).hexdigest()}
    amd_windows = {**AMD_HISTORIC_WINDOWS, "amd-fy26q1": AMD_MAY_2026_URL, "amd-fy26q2": AMD_AUGUST_2026_URL}
    for period, url in amd_windows.items():
        raw = download(url, user_agent="Mozilla/5.0")
        equities["AMD"].update(yahoo_daily_closes(raw, "AMD"))
        amd_later_sources[period] = {"url": url, "body_sha256": hashlib.sha256(raw).hexdigest()}
    amd_later_sources["amd-fy23q4"].update(
        index_source=AMD_JANUARY_2024_INDEX_URL, index_body_sha256=hashlib.sha256(amd_january_index).hexdigest(),
    )
    amd_later_sources["amd-fy24q1"].update(
        index_source=AMD_APRIL_2024_INDEX_URL, index_body_sha256=hashlib.sha256(amd_april_index).hexdigest(),
    )
    amd_february_2026_raw = download(AMD_FEBRUARY_2026_URL, user_agent="Mozilla/5.0")
    equities["AMD"].update(yahoo_daily_closes(amd_february_2026_raw, "AMD"))
    amd_october_raw = download(AMD_OCTOBER_URL)
    equities["AMD"].update(monthly_equity_closes(amd_october_raw, "2024-10"))
    early_nvidia_sources = {}
    for period, (equity_url, index_url) in EARLY_NVIDIA_WINDOWS.items():
        equity_body = download(equity_url, user_agent="Mozilla/5.0")
        index_body = download(index_url)
        equities["NVDA"].update(yahoo_daily_closes(equity_body, "NVDA"))
        index.update({row["observation_date"]: row["NASDAQCOM"]
                      for row in csv.DictReader(io.StringIO(index_body.decode("utf-8-sig")))})
        early_nvidia_sources[period] = {
            "equity_source": equity_url, "equity_body_sha256": hashlib.sha256(equity_body).hexdigest(),
            "benchmark_source": index_url, "benchmark_body_sha256": hashlib.sha256(index_body).hexdigest(),
        }
    may_2024_index_raw = download(INDEX_MAY_2024_URL)
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(may_2024_index_raw.decode("utf-8-sig")))})
    august_index_raw = download(INDEX_AUGUST_2024_URL)
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(august_index_raw.decode("utf-8-sig")))})
    early_index_raw = download(INDEX_EARLY_URL)
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(early_index_raw.decode("utf-8-sig")))})
    march_index_raw = download(INDEX_MARCH_URL)
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(march_index_raw.decode("utf-8-sig")))})
    march_2023_raw = download(INDEX_MARCH_2023_URL)
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(march_2023_raw.decode("utf-8-sig")))})
    june_2023_raw = download(INDEX_JUNE_2023_URL)
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(june_2023_raw.decode("utf-8-sig")))})
    september_2023_raw = download(INDEX_SEPTEMBER_2023_URL)
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(september_2023_raw.decode("utf-8-sig")))})
    dec_2021_raw = download(INDEX_DECEMBER_2021_URL)
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(dec_2021_raw.decode("utf-8-sig")))})
    march_2022_raw = download(INDEX_MARCH_2022_URL)
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(march_2022_raw.decode("utf-8-sig")))})
    june_2022_raw = download(INDEX_JUNE_2022_URL)
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(june_2022_raw.decode("utf-8-sig")))})
    sep_2022_raw = download(INDEX_SEPTEMBER_2022_URL)
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(sep_2022_raw.decode("utf-8-sig")))})
    dec_2022_raw = download(INDEX_DECEMBER_2022_URL)
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(dec_2022_raw.decode("utf-8-sig")))})
    dec_2023_raw = download(INDEX_DECEMBER_2023_URL)
    index.update({row["observation_date"]: row["NASDAQCOM"]
                  for row in csv.DictReader(io.StringIO(dec_2023_raw.decode("utf-8-sig")))})
    nvidia_may_2024_raw = download(NVIDIA_MAY_2024_URL, user_agent="Mozilla/5.0")
    equities["NVDA"].update(yahoo_daily_closes(nvidia_may_2024_raw, "NVDA"))
    nvidia_august_raw = download(NVIDIA_AUGUST_URL, user_agent="Mozilla/5.0")
    equities["NVDA"].update(yahoo_daily_closes(nvidia_august_raw, "NVDA"))
    nvidia_november_raw = download(NVIDIA_NOVEMBER_URL, user_agent="Mozilla/5.0")
    equities["NVDA"].update(yahoo_daily_closes(nvidia_november_raw, "NVDA"))
    nvidia_february_raw = download(NVIDIA_FEBRUARY_URL, user_agent="Mozilla/5.0")
    equities["NVDA"].update(yahoo_daily_closes(nvidia_february_raw, "NVDA"))
    nvidia_may_raw = download(NVIDIA_MAY_URL, user_agent="Mozilla/5.0")
    equities["NVDA"].update(yahoo_daily_closes(nvidia_may_raw, "NVDA"))
    supplements = {}
    for month in MICRON_MONTHS:
        url = MICRON_MONTHLY_SOURCE + month
        raw = download(url)
        prices = monthly_equity_closes(raw, month)
        for day in prices.keys() & equities["MU"].keys():
            if Decimal(prices[day]) != Decimal(equities["MU"][day]):
                raise ValueError(f"Micron close differs across price sources on {day}")
        equities["MU"].update(prices)
        supplements[month] = {"url": url, "body_sha256": hashlib.sha256(raw).hexdigest()}
    december = download(MICRON_DECEMBER_URL, user_agent="Mozilla/5.0")
    equities["MU"].update(yahoo_daily_closes(december, "MU"))
    supplements["2024-12"] = {"url": MICRON_DECEMBER_URL, "body_sha256": hashlib.sha256(december).hexdigest()}
    print(json.dumps({"early_nvidia_sources": early_nvidia_sources,
                      "avgo_sources": avgo_sources,
                      "amd_2026_sources": amd_later_sources,
                      "amd_february_2026_source": AMD_FEBRUARY_2026_URL,
                      "amd_february_2026_body_sha256": hashlib.sha256(amd_february_2026_raw).hexdigest(),
                      "amd_october_source": AMD_OCTOBER_URL,
                      "amd_october_body_sha256": hashlib.sha256(amd_october_raw).hexdigest(),
                      "nvidia_february_source": NVIDIA_FEBRUARY_URL, "nvidia_february_body_sha256": hashlib.sha256(nvidia_february_raw).hexdigest(),
                      "nvidia_may_source": NVIDIA_MAY_URL, "nvidia_may_body_sha256": hashlib.sha256(nvidia_may_raw).hexdigest(),
                      "micron_monthly_sources": supplements, "equity_source": EQUITY_URL, "equity_body_sha256": hashlib.sha256(equity_raw).hexdigest(),
                      "peer_equity_source": PEER_EQUITY_URL, "peer_equity_body_sha256": hashlib.sha256(peer_raw).hexdigest(),
                      "second_peer_equity_source": SECOND_PEER_EQUITY_URL,
                      "second_peer_equity_body_sha256": hashlib.sha256(second_peer_raw).hexdigest(),
                      "micron_equity_source": MICRON_URL,
                      "micron_equity_body_sha256": hashlib.sha256(micron_raw).hexdigest(),
                      "march_2023_index_source": INDEX_MARCH_2023_URL, "march_2023_index_body_sha256": hashlib.sha256(march_2023_raw).hexdigest(),
                      "june_2023_index_source": INDEX_JUNE_2023_URL, "june_2023_index_body_sha256": hashlib.sha256(june_2023_raw).hexdigest(),
                      "september_2023_index_source": INDEX_SEPTEMBER_2023_URL, "september_2023_index_body_sha256": hashlib.sha256(september_2023_raw).hexdigest(),
                      "dec_2021_index_source": INDEX_DECEMBER_2021_URL, "dec_2021_index_body_sha256": hashlib.sha256(dec_2021_raw).hexdigest(),
                      "march_2022_index_source": INDEX_MARCH_2022_URL, "march_2022_index_body_sha256": hashlib.sha256(march_2022_raw).hexdigest(),
                      "june_2022_index_source": INDEX_JUNE_2022_URL, "june_2022_index_body_sha256": hashlib.sha256(june_2022_raw).hexdigest(),
                      "sep_2022_index_source": INDEX_SEPTEMBER_2022_URL, "sep_2022_index_body_sha256": hashlib.sha256(sep_2022_raw).hexdigest(),
                      "dec_2022_index_source": INDEX_DECEMBER_2022_URL, "dec_2022_index_body_sha256": hashlib.sha256(dec_2022_raw).hexdigest(),
                      "dec_2023_index_source": INDEX_DECEMBER_2023_URL, "dec_2023_index_body_sha256": hashlib.sha256(dec_2023_raw).hexdigest(),
                      "march_index_source": INDEX_MARCH_URL, "march_index_body_sha256": hashlib.sha256(march_index_raw).hexdigest(),
                      "early_index_source": INDEX_EARLY_URL, "early_index_body_sha256": hashlib.sha256(early_index_raw).hexdigest(),
                      "index_source": INDEX_URL, "index_body_sha256": hashlib.sha256(index_raw).hexdigest(),
                      "windows": receipts(equities, index)}, indent=2))


if __name__ == "__main__":
    main()
