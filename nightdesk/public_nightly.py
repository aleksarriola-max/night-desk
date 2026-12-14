"""Export the confirmed public fields of a Night Desk workflow run."""
import argparse
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from re import fullmatch

from .run_report import SOURCE_LABELS


def checked_count(value, field):
    if type(value) is not int or value < 0:
        raise ValueError(f"Invalid public count: {field}")
    return value


def checked_id(value, pattern, field):
    if not isinstance(value, str) or not fullmatch(pattern, value):
        raise ValueError(f"Invalid public identifier: {field}")
    return value


def public_filing_rows(rows, *, as_of, max_rows):
    filings = {}
    day = as_of.astimezone(ZoneInfo("America/New_York")).date()
    for item in rows:
        accession = checked_id(item["accession"], r"[0-9]{10}-[0-9]{2}-[0-9]{6}", "accession")
        folder = accession.replace("-", "")
        source = checked_id(item["source_url"],
                            rf"https://www\.sec\.gov/Archives/edgar/data/[0-9]+/{folder}/[A-Za-z0-9_.-]+\.html?",
                            "SEC filing URL")
        ticker = checked_id(item["ticker"], r"[A-Z][A-Z0-9.\-]{0,11}", "ticker")
        form = checked_id(item["form"], r"[A-Z0-9][A-Z0-9 /\-]{0,19}", "filing form")
        filed = date.fromisoformat(item["filed"])
        line = checked_count(item["line"], "filing text line")
        if filed > day or line == 0 or item["kind"] not in {"new_filing", "filing_high"}:
            raise ValueError("Invalid public filing observation")
        row = {
            "ticker": ticker, "kind": item["kind"], "accession": accession, "form": form,
            "filed": filed.isoformat(), "source_url": source, "line": line,
            "filing_sha256": checked_id(item["filing_sha256"], r"[a-f0-9]{64}", "filing hash"),
            "line_sha256": checked_id(item["line_sha256"], r"[a-f0-9]{64}", "filing line hash"),
        }
        key = ticker, accession
        if key in filings and filings[key] != row:
            raise ValueError("Conflicting observations for one SEC filing")
        filings[key] = row
    if len(filings) > max_rows:
        raise ValueError("Public filing count exceeds verified change count")
    return list(filings.values())


def public_timings(report):
    """Project only runtime clocks and bounded, numeric phase observations."""
    if report.get("started_at") is None and report.get("finished_at") is None:
        return None
    try:
        started = datetime.fromisoformat(report["started_at"])
        finished = datetime.fromisoformat(report["finished_at"])
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid nightly run timing window") from exc
    if started.utcoffset() is None or finished.utcoffset() is None or finished < started:
        raise ValueError("Invalid nightly run timing window")

    def duration(value):
        if type(value) not in {float, int} or not isfinite(value) or value < 0:
            raise ValueError("Invalid nightly stage duration")
        return round(value, 3)

    phases = {}
    for name in (*SOURCE_LABELS, "publish"):
        stage = report["stages"].get(name)
        if stage and not stage.get("skipped") and stage.get("seconds") is not None:
            phases[name] = duration(stage["seconds"])
    return {"started_at": started.astimezone(UTC).isoformat(),
            "finished_at": finished.astimezone(UTC).isoformat(),
            "verified_wall_seconds": duration(report["seconds"]), "phase_wall_seconds": phases}


def public_snapshot(report, *, repository, commit, run_id, run_attempt):
    """Fail closed on unconfirmed or mismatched input and exclude free-form report text."""
    checked_id(repository, r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", "repository")
    checked_id(commit, r"[a-f0-9]{40}", "commit")
    checked_id(run_id, r"[1-9][0-9]*", "run ID")
    checked_id(run_attempt, r"[1-9][0-9]*", "run attempt")
    workflow = report["workflow"]
    run_url = f"https://github.com/{repository}/actions/runs/{run_id}"
    if (workflow["commit"], workflow["run"], workflow["attempt"]) != (commit, run_url, run_attempt):
        raise ValueError("Night report provenance does not match this workflow")
    if (report["dry_run"] is not False or report["publication_withheld"] is not False
            or report["stages"]["publish"]["status"] not in {"confirmed", "confirmed_from_archil"}):
        raise ValueError("Night report has no confirmed production result")
    if type(report["published"]) is not bool:
        raise ValueError("Night report publication status is unavailable")
    as_of = datetime.fromisoformat(report["run"])
    if as_of.utcoffset() is None:
        raise ValueError("Night report timestamp must include an offset")
    total = checked_count(report["ticker_count"], "expected tickers")
    confirmed = checked_count(report["tickers_confirmed_for_attempted_sources"], "confirmed tickers")
    if confirmed > total:
        raise ValueError("Confirmed tickers exceeds expected tickers")
    changes = checked_count(report["verified_changes"], "verified changes")
    sources = {}
    for source in SOURCE_LABELS:
        failures = report["source_failures"][source]
        if not isinstance(failures, dict) or len(failures) > total:
            raise ValueError(f"Invalid source coverage: {source}")
        sources[source] = {
            "status": "skipped" if source in report["skipped_sources"] else "attempted",
            "incomplete_ticker_count": len(failures),
        }
    attempted = any(row["status"] == "attempted" for row in sources.values())
    incomplete = any(row["status"] == "skipped" or row["incomplete_ticker_count"] for row in sources.values())
    coverage = "unavailable" if not attempted or not total or not confirmed else (
        "partial" if incomplete or confirmed != total else "complete"
    )
    timings = public_timings(report)
    return {
        "schema_version": 1,
        "run_id": run_id,
        "run_attempt": run_attempt,
        "commit": commit,
        "run_url": run_url,
        **({"trigger": "schedule"} if workflow.get("event") == "schedule" else {}),
        "archil_attempt_id": checked_id(report["attempt_id"], r"[a-f0-9]{32}", "Archil attempt ID"),
        "coverage_sha256": checked_id(report["coverage_sha256"], r"[a-f0-9]{64}", "coverage hash"),
        "as_of": as_of.astimezone(UTC).isoformat(),
        "brief_written": report["published"],
        **({"timings": timings} if timings is not None else {}),
        "filing_observations": public_filing_rows(report.get("public_filing_changes", []),
                                                   as_of=as_of, max_rows=changes if report["published"] else 0),
        "coverage": {"status": coverage, "expected_tickers": total, "confirmed_tickers": confirmed, "sources": sources},
        "changes": {"status": "detected" if changes else "none" if coverage == "complete" else "unknown",
                    "verified_count": changes},
    }


def json_bytes(payload):
    return (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode("utf-8")


def write_public_artifact(snapshot, destination):
    destination.mkdir(parents=True, exist_ok=False)
    raw = json_bytes(snapshot)
    snapshot_name = "nightly-public.json"
    (destination / snapshot_name).write_bytes(raw)
    (destination / "manifest.json").write_bytes(json_bytes({
        "schema_version": 1,
        "run_id": snapshot["run_id"],
        "run_attempt": snapshot["run_attempt"],
        "commit": snapshot["commit"],
        "files": {snapshot_name: {"sha256": sha256(raw).hexdigest(), "bytes": len(raw)}},
    }))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("destination", type=Path)
    for flag in ("repository", "commit", "run-id", "run-attempt"):
        parser.add_argument("--" + flag, required=True)
    args = parser.parse_args()
    snapshot = public_snapshot(json.loads(args.report.read_bytes()), repository=args.repository,
                               commit=args.commit, run_id=args.run_id, run_attempt=args.run_attempt)
    write_public_artifact(snapshot, args.destination)


if __name__ == "__main__":
    main()
