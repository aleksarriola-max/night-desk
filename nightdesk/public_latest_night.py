"""Allowlisted public projection for the legacy Archil overview cards."""
from datetime import datetime
from decimal import Decimal
import json
import re


TICKER = r"[A-Z][A-Z0-9.\-]{0,11}"
BRIEF = re.compile(r"briefs/20[0-9]{2}-[0-9]{2}-[0-9]{2}(?:-[0-9]+)?\.md")
REVISION = re.compile(
    rf"^(?P<t>{TICKER}) consensus EPS for the next print moved from "
    r"(?P<a>-?[0-9]+\.[0-9]+) to (?P<b>-?[0-9]+\.[0-9]+)(?: \((?P<p>[-+]?[0-9]+\.[0-9]+)%\))?"
)


def rows(value):
    return json.loads(value) if isinstance(value, str) else value


def run_summary(run):
    missing = rows(run.get("failed") or [])
    timestamp = str(run["ts"])
    if datetime.fromisoformat(timestamp).utcoffset() is None:
        raise ValueError("Archived run timestamp must include a timezone")
    result = {"ts": timestamp, "failed": [ticker for ticker in missing if re.fullmatch(TICKER, ticker)]}
    for field in ("tickers", "changes", "setups", "dropped"):
        count = int(run.get(field) or 0)
        if count < 0:
            raise ValueError("Archived run count cannot be negative")
        result[field] = count
    return result


def revision_claim(claim):
    if claim.get("kind") != "estimate_revision":
        return None
    match = REVISION.match(claim["text"])
    if not match or match["t"] != claim["ticker"]:
        return None
    ticker = match["t"]
    previous, latest = Decimal(match["a"]), Decimal(match["b"])
    summary = f"{ticker} consensus EPS for the next print moved from {previous:.2f} to {latest:.2f}"
    if previous > 0 and match["p"] is not None:
        summary += f' ({Decimal(match["p"]):+.1f}%)'
    evidence = []
    for line in rows(claim.get("evidence") or []):
        path = line.get("path") or ""
        match_path = re.fullmatch(rf"earnings/{re.escape(ticker)}/snapshots/[0-9]{{8}}T[0-9]{{6}}Z\.json", path)
        digest = line.get("line_sha256") or ""
        number = line.get("line")
        if match_path and re.fullmatch(r"[a-f0-9]{64}", digest) and type(number) is int and number > 0:
            evidence.append({"path": path, "line": number, "line_sha256": digest})
    if len({line["path"] for line in evidence}) < 2:
        return None
    return {"ticker": ticker, "kind": "estimate_revision", "text": summary, "evidence": json.dumps(evidence)}


def setup_claim(claim):
    ticker = claim.get("ticker") or ""
    if claim.get("kind") != "setup_verdict" or not re.fullmatch(TICKER, ticker):
        return None
    text = claim["text"].split(" (descriptive evidence", 1)[0]
    outcomes = {
        "the bar has looked conservative": "Historical setup: the bar has looked conservative.",
        "the bar has looked high": "Historical setup: the bar has looked high.",
        "no tilt": "Historical setup: no tilt.",
    }
    for original, safe in outcomes.items():
        if original in text:
            return {"ticker": ticker, "kind": "setup_verdict", "text": safe}
    return None


def public_latest_night(payload):
    brief = payload.get("brief")
    return {
        "runs": [run_summary(run) for run in payload.get("runs", [])],
        "brief": brief if brief and BRIEF.fullmatch(brief) else None,
        "claims": [clean for row in payload.get("claims", []) if (clean := revision_claim(row))],
        "setups": [clean for row in payload.get("setups", []) if (clean := setup_claim(row))],
    }
