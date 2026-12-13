"""Inspect a scheduled Night Desk workflow attempt and optionally match its run report."""
import argparse
import json
import re
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

REPO = "aleksarriola-max/night-desk"
WORKFLOW = ".github/workflows/nightly.yml"
RUNS_URL = (f"https://api.github.com/repos/{REPO}/actions/workflows/nightly.yml/runs"
            "?branch=main&event=schedule&per_page=1")


def report_attempt_url(report):
    workflow = report["workflow"]
    match = re.fullmatch(rf"https://github[.]com/{re.escape(REPO)}/actions/runs/([1-9][0-9]*)",
                         workflow.get("run") or "")
    attempt = str(workflow.get("attempt") or "")
    if workflow.get("event") != "schedule" or match is None or not re.fullmatch(r"[1-9][0-9]*", attempt):
        raise ValueError("Run report requires a scheduled run URL and attempt number")
    return f"https://api.github.com/repos/{REPO}/actions/runs/{match[1]}/attempts/{attempt}"


def scheduled_status(runs, report=None, *, expected_utc=None):
    if not runs:
        if report is not None:
            raise ValueError("No scheduled run is available to match this report")
        return {"status": "awaiting_first_scheduled_run", "report_verified": False}
    run = runs[0]
    if run["event"] != "schedule" or run["head_branch"] != "main" or run["path"] != WORKFLOW:
        raise ValueError("GitHub returned a run outside the scheduled workflow on main")
    commit = run["head_sha"]
    url = f"https://github.com/{REPO}/actions/runs/{int(run['id'])}"
    if run["html_url"] != url or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("GitHub returned inconsistent run identity")
    output = {
        "status": "scheduled_run_in_progress" if run["status"] != "completed" else (
            "scheduled_run_succeeded" if run["conclusion"] == "success" else "scheduled_run_unsuccessful"
        ),
        "workflow_status": run["status"], "conclusion": run["conclusion"], "run_url": url,
        "commit": commit, "run_attempt": int(run["run_attempt"]), "created_at": run["created_at"],
        "report_verified": False,
    }
    cron = report["workflow"].get("schedule_cron") if report is not None else None
    if cron:
        output["schedule_cron"] = cron
        daily = re.fullmatch(r"([0-5]?[0-9]) ([01]?[0-9]|2[0-3]) \* \* \*", cron)
        if daily:
            reported_utc = time(int(daily[2]), int(daily[1]))
            if expected_utc is not None and reported_utc != expected_utc:
                raise ValueError("Expected UTC time differs from the report's daily cron")
            expected_utc = reported_utc
    if expected_utc is not None:
        created = datetime.fromisoformat(run["created_at"]).astimezone(timezone.utc)
        planned = datetime.combine(created.date(), expected_utc, timezone.utc)
        started_at = run.get("run_started_at")
        output["cadence"] = {
            "same_day_reference_utc": planned.isoformat(),
            "created_offset_seconds": int((created - planned).total_seconds()),
            "attempt_started_at": started_at,
            "first_attempt_queue_seconds": None,
        }
        if started_at and output["run_attempt"] == 1:
            started = datetime.fromisoformat(started_at)
            output["cadence"]["first_attempt_queue_seconds"] = int((started - created).total_seconds())
    if report is not None:
        expected = {"event": "schedule", "commit": commit, "run": url}
        provenance = report["workflow"]
        if (any(provenance.get(key) != value for key, value in expected.items())
                or int(provenance.get("attempt") or 1) != output["run_attempt"]):
            raise ValueError("Run report provenance differs from the scheduled run and attempt")
        for field, size in (("attempt_id", 32), ("coverage_sha256", 64)):
            if not re.fullmatch(f"[0-9a-f]{{{size}}}", report[field]):
                raise ValueError(f"Invalid run report {field}")
        output.update(report_verified=True, attempt_id=report["attempt_id"],
                      coverage_sha256=report["coverage_sha256"],
                      publication_stage=report["stages"]["publish"]["status"],
                      verified_changes=report["verified_changes"])
    return output


def workflow_daily_cron(workflow):
    # Match the repository's top-level schedule block, not examples in comments or job scripts.
    trigger = re.search(r"(?m)^on:[ \t]*(?:#[^\n]*)?\n((?:^[ \t]+[^\n]*\n|^\n)*)", workflow)
    schedule = re.search(r"(?m)^  schedule:[ \t]*(?:#[^\n]*)?\n((?:^    [^\n]*\n)*)",
                         trigger[1]) if trigger else None
    match = re.fullmatch(r"    - cron: ['\"]([0-5]?[0-9]) ([01]?[0-9]|2[0-3]) \* \* \*['\"]"
                         r"[ \t]*(?:#[^\n]*)?\n", schedule[1]) if schedule else None
    if match is None:
        raise ValueError("Expected one daily UTC cron in the pinned Night Desk workflow")
    return f"{match[1]} {match[2]} * * *", time(int(match[2]), int(match[1]))


def observe_daily_window(status, expected_utc, now):
    now = now.astimezone(timezone.utc)
    due = datetime.combine(now.date(), expected_utc, timezone.utc)
    if due > now:
        due -= timedelta(days=1)
    latest = status.get("created_at")
    observed = datetime.fromisoformat(latest) if latest else None
    return {
        "observed_at": now.isoformat(),
        "most_recent_due_at": due.isoformat(),
        "seconds_since_due": int((now - due).total_seconds()),
        "creation_observed_since_due": observed is not None and due <= observed <= now,
    }


def pinned_schedule_status(run, report, expected, workflows):
    status = scheduled_status([run], report)
    source = f"https://raw.githubusercontent.com/{REPO}/{status['commit']}/{WORKFLOW}"
    if source not in workflows:
        request = Request(source, headers={"User-Agent": "NightDesk schedule check"})
        with urlopen(request, timeout=20) as response:
            workflow = response.read(64_001)
        if len(workflow) > 64_000:
            raise ValueError("Pinned Night Desk workflow exceeds the size limit")
        workflows[source] = workflow_daily_cron(workflow.decode("utf-8"))
    cron, planned = workflows[source]
    if expected is not None and expected != planned:
        raise ValueError("Expected UTC time differs from the cron at the executed commit")
    if status.get("schedule_cron", cron) != cron:
        raise ValueError("Run report cron differs from the cron at the executed commit")
    status = scheduled_status([run], report, expected_utc=planned)
    status.update(workflow_cron=cron, workflow_cron_source=source)
    return status, planned


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, help="run-report.json extracted from the scheduled GitHub artifact")
    parser.add_argument("--expected-utc", metavar="HH:MM",
                        help="compare creation with this UTC time on the same date")
    parser.add_argument("--history", type=int, metavar="N",
                        help="include up to N recent scheduled runs with their pinned cron")
    args = parser.parse_args()
    if args.history is not None and (args.report or not 1 <= args.history <= 20):
        parser.error("--history requires 1 through 20 and cannot be used with --report")
    expected = None
    if args.expected_utc:
        if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", args.expected_utc):
            parser.error("--expected-utc requires HH:MM (24-hour UTC)")
        expected = time.fromisoformat(args.expected_utc)
    try:
        report = json.loads(args.report.read_bytes()) if args.report else None
        if report is not None:
            url = report_attempt_url(report)
        else:
            url = RUNS_URL.replace("per_page=1", f"per_page={args.history or 1}")
        request = Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "NightDesk schedule check"})
        with urlopen(request, timeout=20) as response:
            data = json.load(response)
        runs = [data] if report is not None else data["workflow_runs"]
        if runs:
            workflows = {}
            status, planned = pinned_schedule_status(runs[0], report, expected, workflows)
            if report is None:
                status["daily_window"] = observe_daily_window(status, planned, datetime.now(timezone.utc))
            if args.history is not None:
                status["recent_scheduled_runs"] = [
                    pinned_schedule_status(run, None, None, workflows)[0] for run in runs[:args.history]
                ]
        else:
            status = scheduled_status(runs, report, expected_utc=expected)
            if args.history is not None:
                status["recent_scheduled_runs"] = []
        print(json.dumps(status, indent=2))
    except (KeyError, OSError, TypeError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
