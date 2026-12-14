"""Render the promoted public nightly status in the account-free review."""
from datetime import UTC, datetime
from html import escape

from nightdesk.run_report import SOURCE_LABELS


NIGHTLY_CHECKPOINT_UTC = (10, 30)
NIGHTLY_GRACE_HOURS = 2

FRESHNESS_SCRIPT = """
<script>
(() => {
  const now = new Date();
  for (const cutoff of document.querySelectorAll('[data-nightly-cutoff]')) {
    const verified = Date.parse(cutoff.dataset.nightlyCutoff);
    const due = new Date(now);
    const [hour, minute] = cutoff.dataset.checkpointUtc.split(':').map(Number);
    due.setUTCHours(hour, minute, 0, 0);
    const tolerance = Number(cutoff.dataset.graceHours) * 3600000;
    if (now - due < tolerance) due.setUTCDate(due.getUTCDate() - 1);
    if (!Number.isFinite(verified) || verified > now) {
      cutoff.dataset.refreshState = 'unknown';
      cutoff.textContent = 'Cannot determine freshness from this device clock.';
      continue;
    }
    const checkpoint = due.toISOString().slice(0, 16).replace('T', ' ') + ' UTC';
    const overdue = verified < due;
    cutoff.dataset.refreshState = overdue ? 'overdue' : 'current';
    cutoff.textContent = overdue
      ? 'The latest verified run predates the expected checkpoint of ' + checkpoint + '.'
      : 'The latest verified run is at or after the expected checkpoint of ' + checkpoint + '.';
  }
})();
</script>
"""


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
        when = datetime.fromisoformat(record["as_of"]).astimezone(UTC)
        return f'<time datetime="{escape(when.isoformat())}">{when:%Y-%m-%d %H:%M UTC}</time>'

    latest_brief = timestamp(previous) if previous else "None confirmed in this publication"
    brief_status = ""
    if previous and previous != run:
        if coverage["status"] != "complete":
            detail = "The latest run had incomplete coverage. The earlier complete brief remains available."
        elif changes["status"] == "none":
            detail = "The latest run found no verified changes. The earlier complete brief remains available."
        else:
            detail = "The earlier complete brief remains available."
        brief_status = f'<dt>Brief status</dt><dd>{detail}</dd>'
    source_rows = []
    for key, source in coverage.get("sources", {}).items():
        status = ("Skipped" if source["status"] == "skipped" else
                  f'{source["incomplete_ticker_count"]} companies incomplete')
        source_rows.append(f'<li>{escape(SOURCE_LABELS[key])} · {escape(status)}</li>')
    sources = (
        '<details><summary>Review coverage by source</summary><ul>' + "".join(source_rows) + '</ul></details>'
        if source_rows else ""
    )
    timing_details = ""
    if timings := run.get("timings"):
        started = timestamp({"as_of": timings["started_at"]})
        finished = timestamp({"as_of": timings["finished_at"]})
        phases = {"publish": "Verification and archive", **SOURCE_LABELS}
        samples = "".join(
            f'<li>{escape(phases[phase])} · {seconds:.3f} s</li>'
            for phase, seconds in timings["phase_wall_seconds"].items()
        )
        timing_details = (
            '<details><summary>Run timing</summary>'
            f'<p>Started {started} · verification finished {finished}. '
            f'Total through verification {timings["verified_wall_seconds"]:.3f} s.</p>'
            f'<ul>{samples}</ul><p>These are client wall times and exclude delivery through Pages.</p></details>'
        )
    cutoff = escape(run["as_of"])
    checkpoint = "{:02d}:{:02d}".format(*NIGHTLY_CHECKPOINT_UTC)
    provenance = ""
    if {"run_id", "run_attempt", "run_url"} <= run.keys():
        run_id = escape(run["run_id"])
        run_attempt = escape(run["run_attempt"])
        provenance = (f'<dt>GitHub run</dt><dd data-nightly-run="{run_id}" data-nightly-attempt="{run_attempt}">'
                      f'<a href="{escape(run["run_url"])}">Run {run_id} · attempt {run_attempt}</a></dd>')
    return (
        '<section class="nd-card nd-nightly-status" id="night-shift-status" tabindex="-1" aria-label="Verified nightly status">'
        '<h2>Night shift status</h2><dl>'
        f'<dt>Latest verified run</dt><dd>{timestamp(run)}</dd>{provenance}'
        f'<dt>Run freshness</dt><dd data-nightly-cutoff="{cutoff}" data-checkpoint-utc="{checkpoint}" '
        f'data-grace-hours="{NIGHTLY_GRACE_HOURS}">'
        f'Expected checkpoint daily at {checkpoint} UTC. See the verified run time above.</dd>'
        f'<dt>Coverage</dt><dd>{coverage_status} · {coverage["confirmed_tickers"]} of '
        f'{coverage["expected_tickers"]} companies confirmed for attempted sources</dd>'
        f'<dt>Changes</dt><dd>{change_status}</dd>'
        f'<dt>Last complete brief recorded</dt><dd>{latest_brief}</dd>{brief_status}</dl>'
        + sources + timing_details + '<a href="nightly-state.json">Open run metadata</a></section>'
    )



def scheduled_publication_proof(receipt):
    run = receipt["run"]
    before = receipt["brief_before"]
    after = receipt["brief_after"]
    coverage = run["coverage"]
    changes = run["changes"]

    def edition(brief):
        if brief is None:
            return "No complete edition recorded"
        when = datetime.fromisoformat(brief["as_of"]).astimezone(UTC)
        return f'{when:%Y-%m-%d %H:%M UTC} · run {escape(brief["run_id"])}'

    if changes["status"] == "none" and before is not None and before == after:
        result = "No verified changes. The same complete brief remained available."
    elif changes["status"] == "unknown":
        result = "Coverage was incomplete. This run cannot establish that there were no changes."
    else:
        result = f'{changes["verified_count"]} verified changes. Compare the editions below.'
    return (
        '<section class="nd-card" id="scheduled-publication-proof" tabindex="-1" aria-labelledby="scheduled-publication-title">'
        '<div class="nd-label">GITHUB ACTIONS SCHEDULE · PRODUCTION</div>'
        '<h2 id="scheduled-publication-title">The latest scheduled publication</h2>'
        f'<p>{result}</p><dl>'
        f'<dt>Scheduled run</dt><dd>{edition(run)}</dd>'
        f'<dt>Coverage</dt><dd>{coverage["confirmed_tickers"]} of {coverage["expected_tickers"]} companies</dd>'
        f'<dt>Complete brief before publication</dt><dd>{edition(before)}</dd>'
        f'<dt>Complete brief after publication</dt><dd>{edition(after)}</dd></dl>'
        f'<p><a class="nd-stamp" href="{escape(run["run_url"])}">Open the scheduled run receipt on GitHub</a> '
        '<a href="nightly-state.json">Inspect the publication state</a></p></section>'
    )


def coverage_gaps(state):
    run = (state or {}).get("latest_run")
    if not run:
        details = "<p>No promoted night shift is included. The calendar and replay archive have their own coverage.</p>"
    else:
        coverage = run["coverage"]
        gaps = []
        for key, source in coverage.get("sources", {}).items():
            label = escape(SOURCE_LABELS[key])
            if source["status"] == "skipped":
                gaps.append(f"<li>{label} was skipped.</li>")
            elif count := source["incomplete_ticker_count"]:
                gaps.append(f"<li>{label} incomplete for {count} of {coverage['expected_tickers']} companies.</li>")
        if gaps:
            details = "<ul>" + "".join(gaps) + "</ul>"
        elif coverage["status"] == "complete":
            details = "<p>All expected companies were confirmed for the sources in the latest verified run.</p>"
        else:
            details = "<p>The latest verified run does not establish complete coverage.</p>"
    return '<section class="nd-card" aria-labelledby="nd-gap-heading"><h2 id="nd-gap-heading">Coverage gaps</h2>' + details + '</section>'
