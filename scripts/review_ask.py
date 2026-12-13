"""Answer supported research questions from the published review bundle."""
from decimal import Decimal
from html import escape

from nightdesk.review_theme import document
from scripts.review_nightly import FRESHNESS_SCRIPT, nightly_status
from scripts.review_workspaces import SCRIPT, STYLE, personal_desk, watch_controls


def question(prompt, answer):
    return f'<details class="nd-card"><summary>{escape(prompt)}</summary>{answer}</details>'


def write_ask_page(root, *, events, nightly_state, micron_receipt, festive):
    shift = nightly_status(nightly_state) or (
        '<p>This review has no promoted nightly summary. '
        '<a href="morning-brief.html">Open the archived Morning Brief</a>.</p>'
    )
    if nightly_state.get("latest_run"):
        shift += '<p>The public nightly summary contains batch totals. The brief lists individual SEC filings when public evidence is available.</p>'
    watchlist = personal_desk(events, heading="Upcoming confirmed calls") + watch_controls(filterable=False)
    micron = '<p>The verified scenario receipt is unavailable in this review.</p>'
    if micron_receipt:
        reference = Decimal(micron_receipt["eps_reference"]["value"])
        results = {fork["result"]["branch"]: fork["result"] for fork in micron_receipt["forks"]}
        above, below = results["above"], results["below"]
        low, high = (Decimal(value) for value in above["historical_stock_range_pct"])
        micron = (
            f'<p>Micron’s adjusted diluted EPS guidance midpoint is <strong>${reference:.2f}</strong>. '
            f'At ${Decimal(above["hypothetical_eps"]):.2f}, the sealed beat cohort has '
            f'{above["historical_observations"]} cases. The middle half of next-close returns ran '
            f'from {low:+.2f}% to {high:+.2f}%.</p>'
            f'<p>At ${Decimal(below["hypothetical_eps"]):.2f}, the meet-or-miss cohort has '
            f'{below["historical_observations"]} qualifying cases. A historical range is unavailable.</p>'
            '<p><a href="sealed.html#micron-lab">Explore the inputs</a> · '
            '<a href="proof.html#micron-checkpoint-forks">Inspect the Archil receipt</a></p>'
        )
    content = (
        '<header class="nd-hero"><div><h1>Ask Night Desk</h1>'
        '<p>Choose a question to open the answer and its evidence.</p></div></header>'
        '<div class="nd-workspace">'
        + question("Which confirmed calls are on my watchlist?", watchlist)
        + question("What did the latest verified shift report?", shift)
        + question("What does Micron’s sealed history show?", micron)
        + question("What was known before NVIDIA reported?",
                   '<p>The pre-release stage contains the expectations and sources available at that cutoff. '
                   '<a href="earnings.html#before">Open the pre-release evidence</a> or '
                   '<a href="earnings.html?practice=1#before">practice the replay</a>.</p>')
        + '<details class="nd-card"><summary>Use the Archil archive with an MCP client</summary>'
        '<p>Run this command from the Night Desk repository with your configured Archil environment.</p>'
        '<pre><code>claude mcp add night-desk -- python -m nightdesk.cli mcp</code></pre>'
        '</details></div>'
    )
    page = document("Ask Night Desk", content, "ask.html", festive=festive, script=SCRIPT + FRESHNESS_SCRIPT)
    (root / "ask.html").write_text(page.replace("</style>", STYLE + "</style>", 1), encoding="utf-8")
