"""Render the promoted public nightly status in the account-free review."""
from datetime import datetime
from html import escape


def nightly_status(state):
    if not state:
        return ""
    if state["schema_version"] != 1:
        raise ValueError("Unsupported public nightly state")
    run = state["latest_run"]
    if run is None:
        return ""
    previous = state["latest_brief_run"]
    coverage = run["coverage"]
    coverage_status = {"complete": "Complete", "partial": "Partial", "unavailable": "Unavailable"}[coverage["status"]]
    changes = run["changes"]
    change_status = (
        f'{changes["verified_count"]} verified changes'
        if changes["status"] != "unknown" else "Change count inconclusive due to incomplete coverage"
    )

    def timestamp(record):
        when = datetime.fromisoformat(record["as_of"])
        return f'<time datetime="{escape(when.isoformat())}">{when:%Y-%m-%d %H:%M UTC}</time>'

    latest_brief = timestamp(previous) if previous else "None confirmed in this publication"
    return (
        '<section class="nd-card nd-nightly-status" aria-label="Verified nightly status">'
        '<h2>Night shift status</h2><dl>'
        f'<dt>Latest verified run</dt><dd>{timestamp(run)}</dd>'
        f'<dt>Coverage</dt><dd>{coverage_status} · {coverage["confirmed_tickers"]} of '
        f'{coverage["expected_tickers"]} companies confirmed for attempted sources</dd>'
        f'<dt>Changes</dt><dd>{change_status}</dd>'
        f'<dt>Last complete brief recorded</dt><dd>{latest_brief}</dd></dl>'
        '<a href="nightly-state.json">Open run metadata</a></section>'
    )
