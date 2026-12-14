"""Render the nightly Actions summary from the run report and brief."""
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from re import fullmatch

from nightdesk.run_report import incomplete_source_rows, run_stage_rows


def publication_status(report):
    if report["published"] is True:
        return "Brief published"
    if report["publication_withheld"]:
        return "Publication held because source failures exceeded the coverage budget"
    if report["dry_run"]:
        return "Preview"
    if report["published"] is None:
        return "Publication unconfirmed"
    if report["verified_changes"] == 0:
        return "No verified changes"
    return "No brief published"


def render_summary(report, brief, outcome, *, archived_brief=None):
    execution = {"success": "Succeeded", "failure": "Failed", "skipped": "Skipped"}.get(outcome, "Unknown")
    lines = ["## Night Desk", "", f"Execution **{execution}**", ""]
    if report is None:
        lines.append("Run report unavailable. See the run step logs.")
    else:
        total = int(report["ticker_count"])
        confirmed = int(report["tickers_confirmed_for_attempted_sources"])
        changes = report["verified_changes"]
        change_label = "Unconfirmed" if changes is None else str(int(changes))
        lines.extend([
            f"**{publication_status(report)}**",
            "",
            "| Run metric | Result |",
            "| --- | --- |",
            f"| Companies confirmed for attempted sources | {confirmed} / {total} |",
            f"| Verified changes | {change_label} |",
            f"| Total time | {float(report['seconds']):.1f} s |",
        ])
        workflow = report.get("workflow") or {}
        if event := {"schedule": "Scheduled", "workflow_dispatch": "Manual"}.get(workflow.get("event")):
            lines.append(f"| Workflow trigger | {event} |")
        cron = workflow.get("schedule_cron")
        if event == "Scheduled" and isinstance(cron, str) and fullmatch(r"[A-Za-z0-9,*/ -]{5,80}", cron):
            lines.append(f"| Configured cron (UTC) | `{cron}` |")
        for key, label in (("started_at", "CLI started"), ("run", "Archil report timestamp"),
                           ("finished_at", "CLI finished")):
            try:
                observed = datetime.fromisoformat(report.get(key))
            except (TypeError, ValueError):
                continue
            if observed.utcoffset() is not None:
                lines.append(f"| {label} (UTC) | {observed.astimezone(UTC):%Y-%m-%d %H:%M:%S} |")
        if (attempt := str(workflow.get("attempt") or "")).isascii() and attempt.isdecimal():
            lines.append(f"| Workflow attempt | {attempt} |")
        for key, label, width in (("attempt_id", "Archil attempt ID", 32), ("coverage_sha256", "Coverage SHA-256", 64)):
            value = report.get(key) or ""
            if isinstance(value, str) and len(value) == width and all(char in "0123456789abcdef" for char in value):
                lines.append(f"| {label} | `{value}` |")
        coverage = report["source_coverage"]
        sources = {"filings": "SEC filings", "earnings": "Earnings history", "insiders": "SEC insider filings"}
        lines.extend(["", "| Source | Confirmed / attempted |", "| --- | --- |"])
        for key, label in sources.items():
            if row := coverage.get(key):
                result = "Skipped" if row["skipped"] else f'{int(row["confirmed"])} / {int(row["attempted"])}'
                lines.append(f"| {label} | {result} |")
        if stages := run_stage_rows(report):
            lines.extend(["", "| Stage | Status | Time |", "| --- | --- | --- |"])
            lines.extend(f"| {label} | {status} | {duration} |" for label, status, duration in stages)
        if failures := incomplete_source_rows(report):
            lines.extend(["", "| Source with incomplete refreshes | Companies |", "| --- | --- |"])
            lines.extend(f"| {label} | {tickers} |" for label, tickers in failures)
    if brief:
        label = ("Open the unpublished preview" if report and report["publication_withheld"]
                 else "Open the brief")
        lines.extend(["", "<details>", f"<summary>{label}</summary>", "", brief.strip(), "", "</details>"])
    if archived_brief and report is not None and report["published"] is not True:
        lines.extend(["", "<details>", "<summary>Open the last published brief with changes</summary>",
                      "", archived_brief.strip(), "", "</details>"])
    return "\n".join(lines) + "\n"


def main():
    output = Path("out")
    report = output / "run-report.json"
    brief = output / "latest_brief.md"
    archived = output / "site/last-change/brief.md"
    print(render_summary(
        json.loads(report.read_bytes()) if report.is_file() else None,
        brief.read_text(encoding="utf-8") if brief.is_file() else None,
        sys.argv[1],
        archived_brief=archived.read_text(encoding="utf-8") if archived.is_file() else None,
    ), end="")


if __name__ == "__main__":
    main()
