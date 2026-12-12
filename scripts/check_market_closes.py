"""Independently cross-check both NVDA event windows against dated close tables."""
import csv
import hashlib
import io
import json
import sys
from decimal import Decimal
from pathlib import Path
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk.replay import replay

EQUITY_URL = "https://chartexchange.com/symbol/nasdaq-nvda/historical/"
INDEX_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2026-08-26&coed=2026-11-18"


def download(url):
    request = Request(url, headers={"User-Agent": "NightDesk verification/1.0"})
    with urlopen(request, timeout=30) as response:
        return response.read()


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


def rounded(value):
    return str(value.quantize(Decimal("0.01")))


def main():
    equity_raw, index_raw = download(EQUITY_URL), download(INDEX_URL)
    equity = equity_closes(equity_raw)
    index = {row["observation_date"]: row["NASDAQCOM"]
             for row in csv.DictReader(io.StringIO(index_raw.decode("utf-8-sig")))}
    windows = {}
    for period in ("q2", "q3"):
        case = replay(ROOT / "examples" / f"nvda-fy27{period}.json")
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
        windows[period] = {
            "dates": [case["observations"][key]["available"][:10] for key in ("before_close", "after_close")],
            "source_rows": {key: str(value) for key, value in values.items()},
            "metrics": actual,
        }
    print(json.dumps({"equity_source": EQUITY_URL, "equity_body_sha256": hashlib.sha256(equity_raw).hexdigest(),
                      "index_source": INDEX_URL, "index_body_sha256": hashlib.sha256(index_raw).hexdigest(),
                      "windows": windows}, indent=2))


if __name__ == "__main__":
    main()
