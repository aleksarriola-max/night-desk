"""Answer supported research questions from the published review bundle."""
from decimal import Decimal
from html import escape

from nightdesk.review_theme import display_time, document
from scripts.review_micron import micron_outcome
from scripts.review_nightly import FRESHNESS_SCRIPT, nightly_status
from scripts.review_workspaces import STYLE, WORKSPACE_SCRIPT_TAG, personal_desk, watch_controls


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
    ['micron-result', /\b(micron|mu)\b/, /\b(actual|reported|realized|real|reportado|publico)\b/],
    ['call', /\b(nvidia|nvda)\b/, /\b(quotes?|transcript|citas?|transcripcion|growth outlook)\b/],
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
  const copy = document.querySelector('[data-copy-mcp]');
  const command = document.querySelector('#nd-mcp-command');
  const copyStatus = document.querySelector('[data-mcp-copy-status]');
  if (navigator.clipboard?.writeText) {
    copy.hidden = false;
    copy.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(command.textContent);
        copyStatus.textContent = 'Setup command copied.';
      } catch {
        copyStatus.textContent = 'Clipboard unavailable. Select the command above to copy it.';
      }
    });
  }
  openTopic(location.hash.slice(5), false);
  form.hidden = false;
})();
</script>
"""


def question(topic, prompt, answer):
    return f'<details class="nd-card" id="ask-{topic}" data-ask-topic="{topic}"><summary>{escape(prompt)}</summary>{answer}</details>'


def write_ask_page(root, *, calendar_feed, nightly_state, micron_receipt, festive, featured_replay=True, observations_feed=None, replay=(), micron_seal=None):
    shift = nightly_status(nightly_state) or (
        '<p>This review has no promoted nightly summary. '
        '<a href="morning-brief.html">Open the archived Morning Brief</a>.</p>'
    )
    if nightly_state.get("latest_run"):
        shift += '<p>The public nightly summary contains batch totals. The brief lists individual SEC filings when public evidence is available.</p>'
    watchlist = personal_desk(calendar_feed, heading="Upcoming calls",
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
    before = '<p>The curated NVIDIA case is unavailable. <a href="replays.html">Browse the available archive</a>.</p>'
    call = '<p>A comparable pair of verified NVIDIA call statements is unavailable in this review.</p>'
    if featured_replay and replay:
        cutoff = replay[0]["as_of"]
        baseline = replay[0]["observations"].get("study_eps_reference")
        if baseline:
            before = (
                f'<p>At <time datetime="{escape(cutoff)}">{display_time(cutoff)}</time>, the archived '
                f'pre-release EPS reference was <strong>${Decimal(baseline["value"]):.2f} USD/share</strong>. '
                'Open the cutoff stage to inspect the reference basis and what was still unknown.</p>'
                '<p><a href="earnings.html#before">Open the pre-release evidence</a> · '
                '<a href="earnings.html?practice=1#before">Practice the replay</a></p>'
            )
        observations = replay[-1]["observations"]
        prior = observations.get("prior_fy28_growth")
        current = observations.get("current_fy28_growth")
        if prior and current and prior["unit"] == current["unit"] == "%":
            call = (
                '<p>The archived call review compares management’s FY2028 growth outlook statements.</p>'
                f'<p><a href="call.html#obs-prior_fy28_growth">Earlier statement: {Decimal(prior["value"]):g}%</a> · '
                f'<a href="call.html#obs-current_fy28_growth">Later statement: {Decimal(current["value"]):g}%</a>.</p>'
                '<p><a href="earnings.html#call">Open the call comparison</a> for the transcript excerpts and their citations.</p>'
            )
    result = (micron_outcome(root, micron_seal) if micron_seal else
              '<p>This review has no verified Micron release receipt for the sealed event.</p>')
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
        + question("micron-result", "Has Micron’s reported result been verified?", result)
        + question("before", "What was known before NVIDIA reported?", before)
        + question("call", "Which NVIDIA call statements changed?", call)
        + '<details class="nd-card"><summary>Use the Archil archive with an MCP client</summary>'
        '<p>Run this command from the Night Desk repository with your configured Archil environment.</p>'
        '<pre><code id="nd-mcp-command">claude mcp add night-desk -- python -m nightdesk.cli mcp</code></pre>'
        '<button type="button" data-copy-mcp hidden>Copy setup command</button><p data-mcp-copy-status role="status"></p>'
        '<p>Once connected, ask your client to open the latest archived brief with <code>nd_brief</code>. '
        'Use <code>nd_read</code> to inspect a cited line and <code>nd_verify</code> to check the archived claims.</p>'
        '<p><a href="agent.html">Browse the full MCP tool guide</a></p>'
        '</details></div>'
    )
    page = document("Ask Night Desk", content, "ask.html", festive=festive,
                    script=WORKSPACE_SCRIPT_TAG + FRESHNESS_SCRIPT + ASK_SCRIPT,
                    extra_style=STYLE + (
                        "[data-ask-form]{margin-bottom:1rem}[data-ask-form] input{width:min(100%,24rem);box-sizing:border-box}"
                        "#nd-mcp-command{white-space:pre-wrap;overflow-wrap:anywhere}"
                    ))
    (root / "ask.html").write_text(page, encoding="utf-8", newline="\n")
