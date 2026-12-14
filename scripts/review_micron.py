"""Render the sealed Micron comparison and its client-side EPS explorer."""
from decimal import Decimal
from html import escape

from nightdesk.review_theme import display_time


def micron_outcome(root, seal_name):
    """Present the separately verified release or market receipt beside the original seal."""
    import json

    stem = seal_name.removesuffix("-seal.json")
    release_path = root / f"{stem}-release-receipt.json"
    market_path = root / f"{stem}-market-receipt.json"
    if not release_path.is_file() and not market_path.is_file():
        return ('<section class="nd-card" id="micron-outcome" tabindex="-1" data-micron-state="awaiting-release">'
                '<h2>Reported result</h2>'
                '<p>No verified release is included yet. Return scoring requires the next regular market close.</p></section>')
    complete = market_path.is_file()
    path = market_path if complete else release_path
    result = json.loads(path.read_bytes())
    reported = Decimal(result["reported_adjusted_eps"]["value"])
    delta = Decimal(result["eps_surprise_usd_per_share"])
    relative_eps = result["eps_surprise_pct"]
    percentage = f' ({Decimal(relative_eps):+.2f}%)' if relative_eps is not None else ""
    branch = {"beat": "Above guidance", "meet_or_miss": "At or below guidance"}[result["realized_scenario"]]
    accepted = result["actual_release"]["available"]
    state = "scored" if complete else "awaiting-close"
    summary = (
        f'<section class="nd-card" id="micron-outcome" tabindex="-1" data-micron-state="{state}"><h2>Reported result</h2>'
        f'<p><strong>{branch}</strong> · ${reported:.2f} adjusted diluted EPS per share · '
        f'{delta:+.2f} USD/share versus the sealed reference{percentage}.</p>'
        f'<p>Release available <time datetime="{escape(accepted)}">{display_time(accepted)}</time>.</p>'
    )
    if complete:
        actual = Decimal(result["observed_equity_return_unrounded_pct"])
        relative = Decimal(result["observed_relative_return_pp"])
        window = result["market_window"]
        from scripts.replay_bundle import outcome_interval

        stock_score = outcome_interval("Stock return", result["sealed_stock_range_pct"],
                                       result["stock_interval_covered"], "%")
        relative_score = outcome_interval("Nasdaq-relative return", result["sealed_range_pp"],
                                          result["interval_covered"], "percentage points")
        summary += (
            f'<p>{escape(window["before_close"][:10])} to {escape(window["after_close"][:10])} regular closes · '
            f'<strong>{actual:+.2f}%</strong> stock return · {relative:+.2f} pp relative to '
            f'{escape(result["benchmark"])}.</p>'
            f'<ul><li>{stock_score}</li><li>{relative_score}</li></ul>'
        )
    else:
        summary += '<p>Return scoring is pending the completed market window.</p>'
    links = []
    if release_path.is_file():
        links.append(f'<a href="{escape(release_path.name)}">Verified release receipt</a>')
        if (root / "sealed-release-evidence.html").is_file():
            links.append('<a href="sealed-release-evidence.html">Archived SEC exhibit</a>')
    if complete:
        links.append(f'<a href="{escape(market_path.name)}">Verified market scoring receipt</a>')
    return summary + '<p>' + ' · '.join(links) + '</p></section>'


def micron_lab(receipt, seal):
    reference = Decimal(receipt["eps_reference"]["value"])
    benchmark_name = seal["packet"]["scenario"]["benchmark"]
    cards = []
    presets = []
    for fork in receipt["forks"]:
        result = fork["result"]
        above = result["branch"] == "above"
        stock_range = result["historical_stock_range_pct"]
        directions = result["historical_stock_directions"]
        observations = result["historical_observations"]
        relative_range = result["historical_relative_range_pp"]
        relative_count = result["historical_relative_observations"]
        cohort = "above-guidance" if above else "at-or-below-guidance"
        details = (
            f'The sealed {cohort} cohort has {observations} comparable cases. '
            f'The middle 50% of next-close returns ranged from {Decimal(stock_range[0]):+.2f}% '
            f'to {Decimal(stock_range[1]):+.2f}%.'
            if stock_range else
            f'The sealed {cohort} cohort has insufficient history for a range ({observations} comparable cases).'
        )
        benchmark = (
            f'Against the {benchmark_name}, the middle 50% ranged from {Decimal(relative_range[0]):+.2f} to '
            f'{Decimal(relative_range[1]):+.2f} percentage points ({relative_count} comparable cases).'
            if relative_range else
            f'{benchmark_name} relative range unavailable ({relative_count} comparable cases).'
        )
        presets.append(
            f'<button type="button" aria-pressed="false" data-fork="{result["branch"]}" '
            f'data-eps="{escape(result["hypothetical_eps"])}" data-cohort="{escape(details + " " + benchmark, quote=True)}">'
            f'Use recorded {result["branch"]} scenario</button>'
        )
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
            + history + f'<p>{escape(benchmark)}</p></article>'
        )
    checkpoint = escape(receipt["checkpoint_sha256"])
    sealed_at = seal.get("proof", {}).get("observed_by_archil")
    date = f'<p>Seal observed on Archil <time datetime="{escape(sealed_at)}">{display_time(sealed_at)}</time>.</p>' if sealed_at else ""
    fork_diagram = (
        '<svg class="nd-fork-diagram" aria-hidden="true" viewBox="0 0 240 32" width="100%" height="32" '
        'preserveAspectRatio="none" focusable="false"><path d="M120 0v10m0 0H60v22m60-22h60v22" '
        'stroke="currentColor" stroke-width="1.5" vector-effect="non-scaling-stroke" fill="none"/></svg>'
    )
    return (
        '<section class="nd-card" id="micron-lab" tabindex="-1" aria-labelledby="micron-lab-heading">'
        '<div class="nd-label">Run recorded on Archil</div><h2 id="micron-lab-heading">Micron scenario lab</h2>'
        f'<p>Both forks started from one checkpoint. Reference <strong>${reference:.2f}</strong> per share, '
        'the midpoint of Micron’s adjusted diluted EPS guidance.</p>'
        '<p><a href="#micron-outcome">See Micron&#39;s reported EPS</a>.</p>'
        f'<p>Checkpoint <code title="{checkpoint}">{checkpoint[:12]}…</code> '
        f'<button type="button" data-copy-checkpoint="{checkpoint}" hidden>Copy checkpoint SHA-256</button> '
        '<span data-checkpoint-copy-status role="status"></span> '
        '<a href="proof.html#micron-checkpoint-forks">Inspect checkpoint evidence</a> · '
        '<a href="micron-scenario-forks.json">Download receipt</a></p>'
        + date + fork_diagram + '<div class="nd-grid nd-two">' + ''.join(cards) + '</div>'
        '<noscript><p>The two recorded scenarios and their receipts are available above. '
        'Enable JavaScript to enter or share a hypothetical EPS.</p></noscript>'
        f'<form id="micron-explorer" data-reference="{int(reference * 100)}" hidden>'
        '<h3>Explore locally</h3><p>Your input selects one of the two original cohorts. '
        'The range summarizes historical returns from that cohort.</p>'
        '<label for="micron-eps">Hypothetical EPS (USD/share)</label> '
        f'<input id="micron-eps" inputmode="decimal" autocomplete="off" value="{reference:.2f}" '
        'aria-describedby="micron-eps-hint" aria-errormessage="micron-explorer-result">'
        '<p id="micron-eps-hint">Use up to five whole digits and two decimal places. A period or comma works as the decimal separator.</p>'
        '<div class="nd-micron-actions" role="group" aria-label="Example EPS values">' + ' '.join(presets) + ' '
        '<button type="reset">Restore reference</button></div>'
        '<output id="micron-explorer-result" for="micron-eps" aria-label="Scenario result" aria-live="polite" aria-atomic="true"></output>'
        '<div class="nd-micron-actions"><button type="button" data-share-scenario>Copy scenario link</button>'
        '<span role="status" data-share-status></span></div>'
        '<label data-share-fallback hidden>Scenario link <input type="url" readonly></label></form></section>'
    )


EXPLORER_SCRIPT = """
<script>
(() => {
  const form = document.querySelector('#micron-explorer');
  if (!form) return;
  const copy = document.querySelector('[data-copy-checkpoint]');
  const copyStatus = document.querySelector('[data-checkpoint-copy-status]');
  copy.hidden = !navigator.clipboard?.writeText;
  copy.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(copy.dataset.copyCheckpoint);
      copyStatus.textContent = 'Checkpoint SHA-256 copied.';
    } catch {
      copyStatus.textContent = 'Clipboard unavailable. Open the receipt for the full SHA-256.';
    }
  });
  const input = form.querySelector('input');
  const output = form.querySelector('output');
  const share = form.querySelector('[data-share-scenario]');
  const shareStatus = form.querySelector('[data-share-status]');
  const shareFallback = form.querySelector('[data-share-fallback]');
  const shareField = shareFallback.querySelector('input');
  const epsPattern = /^(-?)([0-9]{1,5})(?:[.,]([0-9]{1,2}))?$/;
  const shared = new URLSearchParams(location.search).get('scenario-eps');
  if (shared && epsPattern.test(shared)) input.value = shared.replace(',', '.');
  const reference = Number(form.dataset.reference);
  const presets = [...form.querySelectorAll('[data-fork]')];
  let pendingResult;
  let scenarioVersion = 0;
  const showResult = text => {
    if (output.textContent !== text) output.textContent = text;
    output.removeAttribute('aria-busy');
  };
  const render = () => {
    scenarioVersion++;
    clearTimeout(pendingResult);
    const match = input.value.trim().match(epsPattern);
    share.disabled = !match;
    shareStatus.textContent = '';
    shareFallback.hidden = true;
    input.setAttribute('aria-invalid', String(!match));
    for (const button of presets) {
      button.setAttribute('aria-pressed', String(Boolean(match) &&
        Number(input.value.trim().replace(',', '.')) === Number(button.dataset.eps)));
    }
    if (!match) {
      showResult('Enter an EPS with up to five whole digits and two decimal places.');
      return;
    }
    const cents = (match[1] ? -1 : 1) *
      (Number(match[2]) * 100 + Number((match[3] || '').padEnd(2, '0')));
    const delta = cents - reference;
    const sign = delta > 0 ? '+' : delta < 0 ? '−' : '';
    const dollars = sign + '$' + (Math.abs(delta) / 100).toFixed(2);
    const difference = sign + (Math.abs(delta) * 100 / reference).toFixed(2);
    const relation = cents > reference ? 'above' : cents === reference ? 'at' : 'below';
    const branch = cents > reference ? 'above' : 'below';
    const cohort = presets.find(button => button.dataset.fork === branch)?.dataset.cohort || '';
    showResult(dollars + ' per share (' + difference + '%) relative to guidance (' + relation + '). ' + cohort);
  };
  input.addEventListener('input', () => {
    scenarioVersion++;
    clearTimeout(pendingResult);
    output.setAttribute('aria-busy', 'true');
    pendingResult = setTimeout(render, 300);
  });
  form.addEventListener('submit', event => { event.preventDefault(); render(); });
  form.addEventListener('reset', event => {
    event.preventDefault();
    input.value = input.defaultValue;
    render();
  });
  for (const button of presets) {
    button.addEventListener('click', () => {
      input.value = button.dataset.eps;
      render();
    });
  }
  share.addEventListener('click', async () => {
    render();
    if (share.disabled) return;
    const version = scenarioVersion;
    const link = new URL(location.pathname, location.origin);
    link.searchParams.set('scenario-eps', input.value.trim().replace(',', '.'));
    link.hash = 'micron-lab';
    try {
      await navigator.clipboard.writeText(link.href);
      if (version !== scenarioVersion) return;
      shareStatus.textContent = 'Scenario link copied. Anyone with it can see the hypothetical EPS.';
    } catch {
      if (version !== scenarioVersion) return;
      shareFallback.hidden = false;
      shareField.value = link.href;
      shareField.focus();
      shareField.select();
      shareStatus.textContent = 'Copy the selected scenario link.';
    }
  });
  form.hidden = false;
  render();
})();
</script>
"""
