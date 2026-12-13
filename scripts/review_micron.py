"""Render the sealed Micron comparison and its client-side EPS explorer."""
from decimal import Decimal
from html import escape


def micron_lab(receipt):
    reference = Decimal(receipt["eps_reference"]["value"])
    cards = []
    presets = []
    for fork in receipt["forks"]:
        result = fork["result"]
        above = result["branch"] == "above"
        presets.append(
            f'<button type="button" data-fork="{result["branch"]}" '
            f'data-eps="{escape(result["hypothetical_eps"])}">Use recorded {result["branch"]} scenario</button>'
        )
        stock_range = result["historical_stock_range_pct"]
        directions = result["historical_stock_directions"]
        history = (
            f'<p><strong>{Decimal(stock_range[0]):+.2f}% to {Decimal(stock_range[1]):+.2f}%</strong>'
            f' · middle 50% of next-close returns. Median {Decimal(result["historical_stock_median_pct"]):+.2f}%.</p>'
            f'<p>{directions["up"]} rose · {directions["down"]} fell.</p>'
            if stock_range else '<p><strong>Insufficient history.</strong> No returns in the sealed meet-or-miss cohort.</p>'
        )
        cards.append(
            f'<article class="nd-card" id="micron-{result["branch"]}">'
            f'<h3>{"Above guidance" if above else "Below guidance"}</h3>'
            f'<p>Hypothetical EPS <strong>${escape(result["hypothetical_eps"])}</strong> '
            f'· {Decimal(result["surprise_pct"]):+.2f}% · {result["historical_observations"]} comparable cases.</p>'
            + history + '</article>'
        )
    checkpoint = escape(receipt["checkpoint_sha256"])
    return (
        '<section class="nd-card" id="micron-lab" aria-labelledby="micron-lab-heading">'
        '<div class="nd-label">Run recorded on Archil</div><h2 id="micron-lab-heading">Micron scenario lab</h2>'
        f'<p>Both forks started from one checkpoint. Reference <strong>${reference:.2f}</strong> per share, '
        'the midpoint of Micron’s adjusted diluted EPS guidance.</p>'
        f'<p>Checkpoint <code title="{checkpoint}">{checkpoint[:12]}…</code> '
        '<a href="proof.html#micron-checkpoint-forks">Inspect checkpoint evidence</a> · '
        '<a href="micron-scenario-forks.json">Download receipt</a></p>'
        '<div class="nd-grid nd-two">' + ''.join(cards) + '</div>'
        f'<form id="micron-explorer" data-reference="{int(reference * 100)}" hidden>'
        '<h3>Explore locally</h3><label for="micron-eps">Hypothetical EPS (USD/share)</label> '
        f'<input id="micron-eps" inputmode="decimal" autocomplete="off" value="{reference:.2f}" '
        'aria-describedby="micron-explorer-result">'
        '<div>' + ' '.join(presets) + ' '
        '<button type="reset">Restore reference</button></div>'
        '<output id="micron-explorer-result" for="micron-eps" aria-live="polite"></output></form></section>'
    )


EXPLORER_SCRIPT = """
<script>
(() => {
  const form = document.querySelector('#micron-explorer');
  if (!form) return;
  const input = form.querySelector('input');
  const output = form.querySelector('output');
  const reference = Number(form.dataset.reference);
  const render = () => {
    const match = input.value.trim().match(/^(-?)([0-9]{1,5})(?:[.,]([0-9]{1,2}))?$/);
    input.setAttribute('aria-invalid', String(!match));
    if (!match) {
      output.textContent = 'Enter an EPS with up to five whole digits and two decimal places.';
      return;
    }
    const cents = (match[1] ? -1 : 1) *
      (Number(match[2]) * 100 + Number((match[3] || '').padEnd(2, '0')));
    const difference = ((cents - reference) * 100 / reference).toFixed(2);
    const relation = cents > reference ? 'above' : cents === reference ? 'at' : 'below';
    const cohort = cents > reference
      ? 'The same sealed beat cohort applies to every input above the reference.'
      : 'The sealed meet-or-miss cohort has insufficient history for a range.';
    output.textContent = difference + '% relative to guidance (' + relation + '). ' + cohort;
  };
  input.addEventListener('input', render);
  form.addEventListener('submit', event => { event.preventDefault(); render(); });
  form.addEventListener('reset', () => queueMicrotask(render));
  for (const button of form.querySelectorAll('[data-fork]')) {
    button.addEventListener('click', () => {
      input.value = button.dataset.eps;
      render();
    });
  }
  form.hidden = false;
  render();
})();
</script>
"""
