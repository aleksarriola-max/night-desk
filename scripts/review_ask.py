"""Answer supported research questions from the published review bundle."""
from decimal import Decimal
from html import escape

from nightdesk.review_theme import document
from scripts.review_nightly import FRESHNESS_SCRIPT, nightly_status
from scripts.review_workspaces import SCRIPT, STYLE, personal_desk, watch_controls


ASK_SCRIPT = r"""
<script>
(() => {
  const form = document.querySelector('[data-ask-form]');
  const input = form.querySelector('input');
  const status = form.querySelector('[role=status]');
  const answers = [...document.querySelectorAll('[data-ask-topic]')];
  const rules = [
    ['watchlist', /\b(watchlist|watch list|favorites|favourites|favoritos|mi lista)\b/, /\b(calls?|earnings|llamadas?|resultados|upcoming|proxim[ao]s?)\b/],
    ['nightly', /\b(latest|overnight|night shift|ultima|ultimo|nocturn[ao])\b/, /\b(run|shift|changed|report|corrida|turno|cambio|informe|noche)\b/],
    ['micron', /\b(micron|mu)\b/, /\b(sealed|scenario|scenarios|history|sellad[ao]|escenario[s]?|histori[ac])\b/],
    ['before', /\b(nvidia|nvda)\b/, /\b(before|pre.release|cutoff|antes|corte)\b/],
  ];
  const unsupported = /\b(buy|sell|invest|tomorrow|forecast|predict|target price|comprar|vender|invertir|pronostico|manana|predice|precio objetivo)\b/;
  function openTopic(topic, focus) {
    const chosen = answers.find(answer => answer.dataset.askTopic === topic);
    if (!chosen) return false;
    for (const answer of answers) answer.open = answer === chosen;
    if (focus) chosen.querySelector('summary').focus();
    return true;
  }
  form.addEventListener('submit', event => {
    event.preventDefault();
    const normalized = input.value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
    const matches = unsupported.test(normalized) ? [] : rules.filter(([, entity, intent]) =>
      entity.test(normalized) && intent.test(normalized));
    if (matches.length === 1) {
      const topic = matches[0][0];
      openTopic(topic, true);
      history.replaceState(history.state, '', '#ask-' + topic);
      status.textContent = 'Opened the matching verified answer.';
    } else {
      for (const answer of answers) answer.open = false;
      if (location.hash.startsWith('#ask-')) history.replaceState(history.state, '', location.pathname + location.search);
      status.textContent = matches.length ? 'Choose one topic at a time from the questions below.'
        : 'This review cannot answer that question from its verified data. Try one of the questions below.';
    }
  });
  openTopic(location.hash.slice(5), false);
  form.hidden = false;
})();
</script>
"""


def question(topic, prompt, answer):
    return f'<details class="nd-card" id="ask-{topic}" data-ask-topic="{topic}"><summary>{escape(prompt)}</summary>{answer}</details>'


def write_ask_page(root, *, events, nightly_state, micron_receipt, festive, featured_replay=True, observations_feed=None):
    shift = nightly_status(nightly_state) or (
        '<p>This review has no promoted nightly summary. '
        '<a href="morning-brief.html">Open the archived Morning Brief</a>.</p>'
    )
    if nightly_state.get("latest_run"):
        shift += '<p>The public nightly summary contains batch totals. The brief lists individual SEC filings when public evidence is available.</p>'
    watchlist = personal_desk(events, heading="Upcoming confirmed calls",
                             nightly_state=nightly_state, observations_feed=observations_feed) + watch_controls(filterable=False)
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
        '<p>Ask about the published archive or choose a question below.</p></div></header>'
        '<form class="nd-card" data-ask-form hidden><label for="ask-question">Your research question</label> '
        '<input id="ask-question" type="text" required maxlength="200" '
        'placeholder="What does Micron’s sealed history show?"> '
        '<button type="submit">Find verified answer</button><p role="status"></p></form>'
        '<div class="nd-workspace">'
        + question("watchlist", "Which confirmed calls are on my watchlist?", watchlist)
        + question("nightly", "What did the latest verified shift report?", shift)
        + question("micron", "What does Micron’s sealed history show?", micron)
        + question("before", "What was known before NVIDIA reported?",
                   '<p>The pre-release stage contains the expectations and sources available at that cutoff. '
                   '<a href="earnings.html#before">Open the pre-release evidence</a> or '
                   '<a href="earnings.html?practice=1#before">practice the replay</a>.</p>'
                   if featured_replay else
                   '<p>The curated NVIDIA case is unavailable. <a href="replays.html">Browse the available archive</a>.</p>')
        + '<details class="nd-card"><summary>Use the Archil archive with an MCP client</summary>'
        '<p>Run this command from the Night Desk repository with your configured Archil environment.</p>'
        '<pre><code>claude mcp add night-desk -- python -m nightdesk.cli mcp</code></pre>'
        '</details></div>'
    )
    page = document("Ask Night Desk", content, "ask.html", festive=festive, script=SCRIPT + FRESHNESS_SCRIPT + ASK_SCRIPT)
    (root / "ask.html").write_text(page.replace("</style>", STYLE + "[data-ask-form]{margin-bottom:1rem}[data-ask-form] input{width:min(100%,24rem);box-sizing:border-box}" + "</style>", 1), encoding="utf-8")
