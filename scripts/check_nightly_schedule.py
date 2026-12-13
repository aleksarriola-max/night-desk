"""Inspect the latest scheduled Night Desk workflow and optionally match its run report."""
import argparse
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

REPO = "aleksarriola-max/night-desk"
WORKFLOW = ".github/workflows/nightly.yml"
RUNS_URL = (f"https://api.github.com/repos/{REPO}/actions/workflows/nightly.yml/runs"
            "?branch=main&event=schedule&per_page=1")


def scheduled_status(runs, report=None):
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, help="run-report.json extracted from the scheduled GitHub artifact")
    args = parser.parse_args()
    request = Request(RUNS_URL, headers={"Accept": "application/vnd.github+json", "User-Agent": "NightDesk schedule check"})
    try:
        with urlopen(request, timeout=20) as response:
            data = json.load(response)
        report = json.loads(args.report.read_bytes()) if args.report else None
        print(json.dumps(scheduled_status(data["workflow_runs"], report), indent=2))
    except (KeyError, OSError, TypeError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
