"""Compose the Tonight review page from verified dashboard inputs."""

import json
from datetime import date, datetime
from decimal import Decimal
from html import escape
from pathlib import PurePosixPath

from nightdesk.review_theme import display_time, document
from scripts import review_polish as P
from scripts.review_components import card, hero, tile
from scripts.review_nightly import FRESHNESS_SCRIPT
from scripts.review_workspaces import STYLE as WATCH_STYLE, WORKSPACE_SCRIPT_TAG, personal_desk, watch_controls


LEGACY_REVIEW_LINKS = """<script>
const oldSections={'#pre-release-captures':'sealed.html#pre-release-captures','#verification-receipts':'proof.html#verification-receipts','#research-checkpoints':'research.html#research-checkpoints','#scenario-evaluation':'research.html#scenario-evaluation'};
if(oldSections[location.hash])location.replace(oldSections[location.hash]);
</script>"""


def latest_replay_link(root, cases):
    newest = None
    for case in cases:
        path = PurePosixPath(case["replay"])
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("Replay index references an unsafe path")
        stages = json.loads((root / path).read_bytes())
        if len(stages) < 2:
            continue
        release = stages[1]
        available = datetime.fromisoformat(release["as_of"])
        if newest is None or available > newest[0]:
            newest = available, path.with_name("release.html"), release
    if newest is None:
        return ""
    _, path, release = newest
    when = release["as_of"]
    label = escape(f'{release["ticker"]} · {release["quarter"]}')
    return (f'<p><a href="{escape(path.as_posix())}" data-latest-replay>Latest archived replay · {label}</a><br>'
            f'<small>Release cutoff <time datetime="{escape(when)}">{display_time(when)}</time></small></p>')


def featured_card(replay, eligible_cases, latest_replay):
    featured = card("Earnings archive", "Choose a replay", latest_replay + '<a href="replays.html">Browse verified replays</a>')
    if replay:
        close = next(stage for stage in replay if "close_to_close_return_pct" in stage["metrics"])
        observations = replay[-1]["observations"]
        metrics = close["metrics"]
        revenue = Decimal(observations["revenue"]["value"])
        midpoint = Decimal(observations["revenue_guidance"]["value"])
        band = Decimal(observations["guidance_band_pct"]["value"]) / 100
        stock = Decimal(metrics["close_to_close_return_pct"])
        direction = "fell" if stock < 0 else "rose" if stock > 0 else "was flat"
        stock_narration = f"{direction} {abs(stock):.1f}%." if stock else "was flat."
        news = f"Beat the top of its guidance by ${revenue - midpoint * (1 + band):.1f}B. The stock {stock_narration}"
        mini = '<ol class="nd-mini-time">' + "".join(
            f'<li><a href="earnings.html#{key}"><strong>{label}</strong><small>{value}</small></a></li>'
            for key, label, value in (
                ("before", "cutoff", "consensus " + observations["study_eps_reference"]["value"]),
                ("release", "release", f"${revenue:.1f}B"),
                ("close", "next close", f"{stock:+.2f}%"),
                ("call", "call", "review"),
            )) + '</ol>'
        featured = card("Featured replay · NVDA Q3 FY2027", news, mini
                        + '<a class="nd-outline" href="earnings.html#call">Replay it</a> '
                        f'<a href="compare.html">Compare all {eligible_cases} events</a>' + latest_replay)
    return featured


def write_tonight(root, *, report, latest, nightly, nightly_state, calendar_feed, observations_feed,
                  replay, cases, eligible_cases, seal_count, has_seal, seal_summary, days,
                  countdown, festive, has_cover):
    report_state = "Verified snapshot" if report else "Historical review bundle"
    report_date = date.fromisoformat(report["cutoff"]) if report else None
    report_label = (f'<time datetime="{report_date.isoformat()}">{report_date:%a %b} {report_date.day}</time>'
                    if report_date else "Earnings archive")
    coverage = (
        tile("Coverage", report.get("verified_exhibits", len(cases)), "verified SEC exhibits" if report else "earnings replays")
        + tile("Changed", report.get("changes", eligible_cases), "filing changes" if report else "comparable events")
        + tile("Verifier", report.get("verified_claims", seal_count), "verified claims" if report else "archived seals")
        + '<div class="nd-card nd-status-key"><div class="nd-label">Run states</div>'
          '<div><b>Complete</b> · sources confirmed</div><div><b>Partial</b> · coverage gap named</div>'
          '<div><b>Quiet</b> · no verified changes</div></div>'
    )
    brief = ('<div class="nd-shift-row"><strong>Batch total</strong><span>SEC filing evidence</span>'
             f'<strong>{report["changes"]} verified filing changes</strong>'
             '<a class="nd-stamp" href="sec-night-shift-receipt.json">Run receipt</a></div>' if report
             else '<p>Open the public proof page to inspect the verified night shift.</p>')
    status = (P.night_pill(latest) if latest and not nightly else
              f'<a class="nd-status" href="proof.html"><span aria-hidden="true">●</span> {report_state}'
              f'<small>{report_label} · Archil</small></a>')
    archived_link = ""
    run = (nightly_state or {}).get("latest_run")
    if run and nightly:
        coverage_state = run["coverage"]["status"]
        outcome = {"complete": "Complete coverage", "partial": "Partial coverage",
                   "unavailable": "Coverage unavailable"}[coverage_state]
        brief_run = nightly_state["latest_brief_run"]
        if brief_run and brief_run != run:
            brief_label = "Earlier complete brief available"
        elif brief_run:
            brief_label = "Complete brief available"
        elif latest:
            brief_label = "Archived brief available"
            archived_link = ('<p><a class="nd-outline" href="morning-brief.html#archived-research-brief">'
                             'Read the archived Morning Brief</a></p>')
        else:
            brief_label = "No complete nightly brief available"
        status = (
            f'<a class="nd-status" data-coverage="{coverage_state}" href="#night-shift-status">'
            f'<span aria-hidden="true">●</span> {outcome}'
            f'<small>{brief_label}</small></a>'
        )
    if latest and not nightly:
        coverage = P.night_tiles(latest)
    if has_seal:
        seal_card = card(
            "Sealed before release", "Micron’s range is already <em>sealed.</em>",
            '<a class="nd-envelope" href="sealed.html#micron-lab" aria-label="Compare the Micron scenarios">'
            '<i aria-hidden="true">ND</i></a>' + seal_summary
            + '<div class="nd-seal-action">' + days
            + '<a class="nd-button" href="sealed.html">Open the seal</a></div>',
        )
    else:
        seal_card = card("Research", "Pre-release scenarios", '<p>No pre-release seal is included in this bundle.</p>')
    dashboard = (hero("Night Desk · Overnight research", "Tonight<em>.</em>", status)
                 + '<div class="nd-workspace" id="your-desk">' + personal_desk(
                     calendar_feed, heading="Your desk", nightly_state=nightly_state,
                     observations_feed=observations_feed, starter_symbols=True, daily_actions=True)
                 + watch_controls(filterable=False) + '</div>' + archived_link + nightly
                 + '<p><a class="nd-outline" href="ask.html">Ask Night Desk</a></p>'
                 + '<details class="nd-card"><summary>Review coverage</summary>'
                 + f'<div class="nd-grid nd-coverage">{coverage}</div></details>'
                 + '<div class="nd-grid nd-two nd-featured">'
                 + seal_card
                 + featured_card(replay, eligible_cases, latest_replay_link(root, cases))
                 + '</div>'
                 + (P.night_section(latest)
                    if latest and not nightly else '<section id="morning-brief" class="nd-card nd-brief"><header>'
                    '<h2>What changed overnight</h2><a href="morning-brief.html">Open Morning brief</a></header>'
                    + brief + '</section>')
                 + '<section id="earnings-week"><h2>Earnings week</h2>'
                 + '<a class="nd-advent" href="earnings-week.html"><span>Open the earnings calendar</span></a>'
                 + '</section>')
    if has_cover:
        dashboard += '<p><a href="hero.html">About Night Desk</a></p>'
    script = countdown + LEGACY_REVIEW_LINKS + WORKSPACE_SCRIPT_TAG + P.DRAWER + FRESHNESS_SCRIPT
    page = document("Tonight", dashboard, "review.html", festive=festive, script=script, extra_style=WATCH_STYLE)
    (root / "review.html").write_text(page, encoding="utf-8", newline="\n")
