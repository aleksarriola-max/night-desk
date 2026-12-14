"""Static research brief for each visible phase of a historical replay."""
import json
import math
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from html import escape
from pathlib import Path
from urllib.parse import quote, urlsplit

from .review_theme import FAVICON
from .replay import phases, replay
from .return_study import SURPRISE_THRESHOLDS, event, scenario_bucket, scenario_preview_with_thresholds, surprise_threshold

PHASES = (
    ("index.html", "Before the release"),
    ("release.html", "Results published"),
    ("market.html", "Next session closed"),
    ("call.html", "Call review"),
)
SEC_TEXT_FRAGMENTS = {
    "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000073/q2fy27pr.htm": {
        "revenue_guidance": "$108.0 billion, plus or minus 2%",
        "guidance_band_pct": "$108.0 billion, plus or minus 2%",
        "prior_gaap_eps": "$2.46 and $2.22",
    },
    "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000088/q3fy27pr.htm": {
        "revenue": "reported revenue for the third quarter",
        "gaap_eps": "$2.70 and $2.68",
        "adjusted_eps": "$2.70 and $2.68",
        "gross_margin_q3": "74.8% and 74.9%",
        "revenue_guidance_q4": "$130.0 billion, plus or minus 3%",
        "revenue_guidance_q4_band": "$130.0 billion, plus or minus 3%",
        "gross_margin_q4_low": "between 71.0% and 72.0%",
        "gross_margin_q4_high": "between 71.0% and 72.0%",
        "q4_extra_weeks": "which includes an additional week",
    },
}
NVDA_Q3_NEWSQUAWK = ("https://www.newsquawk.com/headlines/"
                     "newsquawk-daily-us-earnings-estimates---17th-november-hd-dis-nvda")
NVDA_Q3_ESTIMATE_BASIS = "The public calendar lists expected EPS. The study assumes an adjusted basis."
OBSERVATIONS = {
    "nvda_blackwell_revenue": "Blackwell architecture revenue",
    "nvda_adjusted_gross_margin": "Quarterly gross margin · adjusted",
    "nvda_prior_adjusted_gross_margin_recap": "Prior-quarter gross margin · adjusted, as cited",
    "nvda_next_adjusted_gross_margin_guide": "Next-quarter gross margin guidance midpoint · adjusted",
    "nvda_next_gross_margin_guide_band": "Next-quarter gross margin guidance band · basis points",
    "nvda_gross_margin_excluding_h20": "Adjusted gross margin excluding the H20 charge",
    "nvda_h20_charge": "H20 excess inventory and purchase obligation charge",
    "avgo_ai_semi_growth": "Broadcom AI semiconductor revenue growth year over year",
    "avgo_ai_revenue": "Broadcom AI revenue",
    "avgo_ai_revenue_growth": "Broadcom AI revenue growth year over year",
    "avgo_next_revenue_guidance": "Broadcom next-quarter total revenue outlook",
    "avgo_next_ai_revenue": "Broadcom next-quarter AI semiconductor revenue outlook",
    "avgo_next_operating_margin": "Broadcom next-quarter operating margin outlook · non-GAAP",
    "amd_data_center_gpu_outlook_floor": "FY2024 data center GPU revenue outlook · above this level",
    "amd_data_center_gpu_prior_outlook": "July GPU revenue outlook · recalled in Q3",
    "amd_gpu_inference_emphasis": "Primary use behind early GPU adoption",
    "amd_data_center_growth": "AMD Data Center revenue growth year over year",
    "amd_mi308_q4_china_revenue": "Reported Q4 MI308 China revenue",
    "amd_mi308_q1_china_guidance": "Q1 outlook for MI308 China revenue",
    "amd_mi308_revenue_in_guidance": "MI308 revenue included in Q4 guidance",
    "amd_anthropic_helios_deployment": "Anthropic Helios deployment timetable",
    "amd_helios_ramp_timing": "Helios ramp timing",
    "amd_helios_initial_workload_customers": "Customers running workloads on the first Helios systems",
    "nvda_china_compute_outlook": "China Data Center compute assumption",
    "nvda_gaming_supply_timing": "Gaming supply timing",
    "next_quarter_adjusted_eps_guidance": "Next-quarter adjusted EPS guidance midpoint",
    "next_quarter_adjusted_eps_guidance_low": "Next-quarter adjusted EPS guidance lower bound",
    "net_capital_expenditures": "Net capital expenditures",
    "revenue_guidance": "Revenue guidance midpoint",
    "guidance_band_pct": "Revenue guidance band",
    "prior_gaap_eps": "Prior-quarter diluted EPS · GAAP",
    "before_close": "Event-day regular close",
    "adjusted_eps_reference": "Adjusted EPS reference",
    "study_eps_reference": "Adjusted EPS reference for study",
    "preliminary_fy28_growth": "Preliminary FY2028 revenue growth outlook",
    "prior_fy28_growth": "FY2028 revenue growth outlook · Q2 call",
    "hyperscale_revenue_reported": "Hyperscale revenue as reported",
    "hyperscale_prior_recast": "Prior-quarter hyperscale revenue as recast",
    "growth_vs_hyperscale_capex": "Growth versus hyperscale capital spending (Q1 Q&A)",
    "hyperscale_revenue": "Hyperscale revenue (Q1 call)",
    "current_fy28_growth": "FY2028 revenue growth outlook · Q3 call",
    "revenue": "Reported revenue",
    "gaap_eps": "Reported diluted EPS · GAAP",
    "adjusted_eps": "Reported diluted EPS · adjusted",
    "gross_margin_q3": "Reported Q3 gross margin · GAAP",
    "gross_margin_q4_low": "Q4 gross margin guidance · lower bound",
    "revenue_guidance_q4": "Q4 revenue guidance · midpoint",
    "revenue_guidance_q4_band": "Q4 revenue guidance · tolerance",
    "gross_margin_q4_high": "Q4 gross margin guidance · upper bound",
    "q4_extra_weeks": "Q4 fiscal calendar",
    "after_close": "Next-session regular close",
    "benchmark_before_close": "Benchmark · event-day close",
    "benchmark_after_close": "Benchmark · next-session close",
}
PREPARED_REMARKS = {
    "amd_data_center_gpu_outlook_floor", "amd_data_center_gpu_prior_outlook", "amd_data_center_growth",
    "amd_mi308_q4_china_revenue", "amd_anthropic_helios_deployment", "nvda_china_compute_outlook",
    "hyperscale_revenue", "next_quarter_adjusted_eps_guidance", "preliminary_fy28_growth",
}


def call_evidence_nav(observations):
    groups = {"Prepared remarks": [], "Questions and answers": [], "Prior call": [], "Other call evidence": []}
    for key, label in OBSERVATIONS.items():
        row = observations.get(key, {})
        if not (receipt := row.get("source_receipt")):
            continue
        if row["source"] == "prior_call":
            group = "Prior call"
        elif row["source"] == "call_qa" or key == "current_fy28_growth":
            group = "Questions and answers"
        elif key in PREPARED_REMARKS:
            group = "Prepared remarks"
        else:
            group = "Other call evidence"
        groups[group].append(f'<li><a href="#obs-{key}">{escape(label)}</a> · page {int(receipt["page"])}</li>')
    if not any(groups.values()):
        return ""
    sections = "".join(f'<h3>{name}</h3><ul>{"".join(items)}</ul>' for name, items in groups.items() if items)
    return (f'<section class="call-evidence" aria-labelledby="call-evidence-title">'
            f'<h2 id="call-evidence-title">Call evidence by section</h2>{sections}</section>')


def build_replay_site(case_path, outdir, history=None):
    raw = Path(case_path).read_bytes()
    return write_replay_site(phases(raw), outdir, history, case_input=raw)


def write_replay_site(results, outdir, history=None, *, case_input=None, history_links=None):
    if case_input is not None:
        digest = sha256(case_input).hexdigest()
        if any(result["input_sha256"] != digest for result in results):
            raise ValueError("Replay input differs from the recorded stage hashes")
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    scenarios, alternatives, prior = None, [], []
    before = results[0]["observations"]
    has_reference = "study_eps_reference" in before or "adjusted_eps_reference" in before
    if history is not None and has_reference:
        prior = [replay(path) for path in history]
        scenarios = scenario_preview_with_thresholds(results[0], prior)
        alternatives = scenarios["threshold_alternatives"]
        (outdir / "pre-release-scenarios.json").write_text(
            json.dumps(scenarios, indent=2) + "\n", encoding="utf-8", newline="\n",
        )
    timeline = PHASES[:len(results)]
    if len(results) == len(PHASES) and "after_close" not in results[2]["observations"]:
        timeline = (*PHASES[:2], PHASES[3], PHASES[2])
    if (results[-1].get("market_window") or {}).get("timing") == "before_open":
        timeline = tuple((page, "Release session closed" if page == "market.html" else label)
                         for page, label in timeline)
    for phase, ((filename, _), data) in enumerate(zip(timeline, results, strict=True)):
        panel = ""
        if phase == 0 and scenarios is not None:
            panel = render_scenarios(scenarios, alternatives)
            panel += render_scenario_history(scenarios, prior, history_links or {})
        if filename == "market.html" and scenarios is not None:
            panel = render_scenario_outcome(data, (scenarios, *alternatives))
        if phase == 0 and not has_reference:
            panel = '<p>No pre-release EPS reference has been verified on a comparable basis for this event.</p>'
        html = render_phase(data, phase, timeline, panel, input_available=case_input is not None)
        (outdir / filename).write_text(html, encoding="utf-8", newline="\n")
    if case_input is not None:
        (outdir / "input.json").write_bytes(case_input)
    (outdir / "replay.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n")
    return outdir / PHASES[0][0]


def render_scenario_history(preview, prior, links):
    own, peers = preview["training_inputs"], preview["pooled_training_inputs"]
    if not own and not peers:
        return ""
    records = {result["input_sha256"]: result for result in prior}
    groups = []
    for label, hashes in (("Issuer history", own), ("Comparable issuers", peers)):
        if not hashes:
            continue
        rows = []
        for digest in hashes:
            row, _ = event(records[digest])
            name = escape(f'{row["ticker"]} {row["quarter"]}')
            if path := links.get(digest):
                name = f'<a href="{escape(path)}">{name}</a>'
            known = row["known"].isoformat()
            eps = row["actual_eps"] - row["reference_eps"]
            stock = row["stock_return"]
            stock_text = f"{stock:+.2f}%" if stock is not None else "unavailable"
            rows.append(f'<li>{name} · EPS surprise {eps:+.2f} USD/share<br>'
                        f'Stock {stock_text} · relative {row["return"]:+.2f} pp<br>'
                        f'Outcome known by <time datetime="{known}">{known}</time></li>')
        groups.append(f'<h3>{label} ({len(hashes)})</h3><ul>{"".join(rows)}</ul>')
    return ('<details class="research"><summary>Historical events used for this preview</summary>'
            '<p>These completed events were observable before this release cutoff.</p>'
            + "".join(groups) + '</details>')


def render_scenario_outcome(data, previews):
    observed, _ = event(data)
    if observed is None:
        return ""

    def result_cell(value, bounds, count, unit):
        if value is None:
            return "Observed return unavailable"
        if bounds is None:
            return f"Range unavailable ({count} comparable events)"
        low, high = map(Decimal, bounds)
        status = "Inside" if low <= value <= high else "Outside"
        return f"{low:+.2f} to {high:+.2f} {unit}<br>{status} · {count} prior events"

    rows = []
    for preview in previews:
        threshold = surprise_threshold(preview["surprise_threshold_pct"])
        bucket = scenario_bucket(observed["actual_eps"], observed["reference_eps"], threshold)
        if threshold is None:
            label = "Any beat" if bucket == "beat" else "At or below the EPS reference"
        else:
            relation = "At least" if bucket == "at_least_threshold" else "Below"
            label = f"{relation} +{threshold}% EPS surprise"
        sample = preview["scenarios"][bucket]
        stock = result_cell(observed["stock_return"], sample["stock_range_pct"], sample["stock_n"], "%")
        relative = result_cell(observed["return"], sample["range_pp"], sample["n"], "pp")
        rows.append(f'<tr><th scope="row">{escape(label)}</th><td>{stock}</td><td>{relative}</td></tr>')
    stock_return = observed["stock_return"]
    stock_label = f"Observed {stock_return:+.2f}%" if stock_return is not None else "Observed return unavailable"
    relative_label = f'Observed {observed["return"]:+.2f} pp'
    return ('<section class="research"><h2>Observed return versus the pre-release ranges</h2>'
            '<p>These ranges use only comparable events whose outcomes were already known before this release. '
            'Reported EPS selects the row for each threshold.</p>'
            '<table><caption>Historical intervals for the realized EPS outcome</caption><thead>'
            f'<tr><th scope="col">EPS outcome</th><th scope="col">Stock return range<br>{stock_label}</th>'
            f'<th scope="col">Range versus {escape(previews[0]["benchmark"])}<br>{relative_label}</th></tr>'
            f'</thead><tbody>{"".join(rows)}</tbody></table>'
            '<p><a href="index.html">Open the pre-release scenarios</a></p></section>')


def unavailable_range(count, minimum):
    if count < minimum:
        return f'Insufficient comparable events<br><span>{count} of {minimum} required</span>'
    return 'Insufficient distinct peer issuers'


def scenario_table(samples, minimum):
    rows = []
    for name, sample in samples:
        interval = sample["range_pp"]
        count = sample["n"]
        stock_count = sample.get("stock_n", 0)
        span = f"{float(interval[0]):+.2f} to {float(interval[1]):+.2f} pp" if interval else unavailable_range(count, minimum)
        stock = sample.get("stock_range_pct")
        stock_span = f"{float(stock[0]):+.2f}% to {float(stock[1]):+.2f}%" if stock else unavailable_range(stock_count, minimum)
        if stock_count:
            directions = sample["stock_directions"]
            counts = " / ".join(f"{label} {directions[key]}" for key, label in (
                ("up", "Up"), ("flat", "Flat"), ("down", "Down"),
            ))
            stock_span += f'<br><span class="muted">{counts}</span>'
        if stock_count != count:
            stock_span += f'<br><span>{stock_count} with stock returns</span>'
        rows.append(f'<tr><th scope="row">{escape(name)}</th><td>{count}</td><td>{span}</td><td>{stock_span}</td></tr>')
    return ('<table><thead><tr><th scope="col">Scenario or reference</th><th scope="col">Relative events</th>'
            '<th scope="col">Relative range</th><th scope="col">Stock range</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')


def render_scenarios(data, alternatives=(), *, abstention=None):
    if data is None:
        return ""
    pooled = data["pooled_baseline"]
    minimum = data["minimum_comparables"]
    reference = data["eps_reference"]
    label = escape(reference.get("label", "Pre-release EPS reference"))
    samples = (
        ("Reported EPS above reference", data["scenarios"]["beat"]),
        ("Reported EPS at or below reference", data["scenarios"]["meet_or_miss"]),
        ("Company history", data["baseline"]),
        ("Peer history", pooled),
    )
    any_range = any(sample.get("range_pp") is not None or sample.get("stock_range_pct") is not None for _, sample in samples)
    table = scenario_table(samples, minimum)
    if not any_range:
        message = (f'{data["baseline"]["n"]} earlier issuer events met the rules. Each range needs at least {minimum}. '
                   'The historical inputs and exclusions are listed below.')
        notice = (abstention(message) if abstention else
                  f'<div class="nd-card"><h3>Insufficient comparable events</h3><p>{message}</p></div>')
        table = notice + f'<details><summary>Compare sample counts</summary>{table}</details>'
    thresholds = []
    for alternative in alternatives:
        threshold = alternative["surprise_threshold_pct"]
        table_at_threshold = scenario_table((
            (f"At least +{threshold}%", alternative["scenarios"]["at_least_threshold"]),
            (f"Below +{threshold}%", alternative["scenarios"]["below_threshold"]),
        ), alternative["minimum_comparables"])
        thresholds.append(
            f'<details><summary>EPS surprise of at least +{escape(threshold)}%</summary>{table_at_threshold}</details>'
        )
    threshold_panel = ('<h3>Other surprise thresholds</h3>' + "".join(thresholds)) if thresholds else ""
    if threshold_panel and not any_range:
        threshold_panel = '<details><summary>Sample counts by surprise threshold</summary>' + threshold_panel + '</details>'
    if Decimal(reference["value"]) <= 0:
        threshold_panel = "<p>Percentage thresholds require a positive EPS reference.</p>"
    elif any(item["reasons"] == ["nonpositive_eps_reference_for_percentage_threshold"]
             for alternative in alternatives for item in alternative["excluded_input_cases"]):
        threshold_panel += "<p>Percentage thresholds omit earlier events with zero or negative EPS references.</p>"
    issuer_count = len(pooled["issuers"])
    if issuer_count:
        issuer_label = "issuer" if issuer_count == 1 else "issuers"
        names = ", ".join(map(escape, pooled["issuers"]))
        peer_scope = f"Peer history includes {issuer_count} {issuer_label} ({names})."
    else:
        peer_scope = "No peer issuers met the comparison rules."
    benchmark = escape(data["benchmark"])
    excluded = ""
    for reason, message in (
        ("missing_pre_release_eps_reference", "Missing pre-release EPS reference"),
        ("unavailable_adjusted_eps_comparison", "Adjusted EPS comparison unavailable"),
        ("unavailable_relative_return", "Relative return unavailable"),
        ("missing_comparability_metadata", "Missing benchmark or comparability details"),
    ):
        labels = ", ".join(escape(f'{item["ticker"]} {item["quarter"]}')
                           for item in data["excluded_input_cases"] if reason in item["reasons"])
        if labels:
            excluded += f"<p>Excluded · {message}: {labels}.</p>"
    counts = data["excluded_candidate_counts"]
    reasons = (
        ("different_benchmark", "Different benchmark"),
        ("different_eps_adjustment_policy", "Different EPS adjustment policy"),
        ("different_comparability_metadata", "Different EPS basis, estimate method, market window or price basis"),
        ("outcome_unknown_at_cutoff", "Outcome unavailable at the cutoff"),
    )
    items = [f"<li>{label}: {counts[key]}</li>" for key, label in reasons if counts.get(key)]
    if items:
        excluded += f"<h3>Excluded historical events</h3><ul>{''.join(items)}</ul>"
    return (f'<section class="research"><h2>Pre-release scenarios</h2>'
            f'<p>{label} · {comparison_value(reference, "USD/share")} USD per share</p>'
            f'<p>Middle 50% of historical stock returns and returns relative to {benchmark}. '
            f'Each range requires at least {data["minimum_comparables"]} comparable events. '
            'Direction counts describe observed stock moves.</p>'
            f'{table}{threshold_panel}'
            f'<p>{peer_scope} A peer range requires at least {data["minimum_peer_issuers"]} distinct issuers.</p>'
            f'{excluded}<p><a href="pre-release-scenarios.json">Scenario inputs and counts (JSON)</a></p></section>')


PHASE_STYLE = """
:root {color-scheme:dark;background:#161310;color:#f8eee1;font:16px/1.55 system-ui,sans-serif}
body {margin:0;background:radial-gradient(ellipse at top,#37291c,transparent 58%)}
main {width:min(65rem,calc(100% - 2rem));margin:auto;padding:2rem 0 4rem}
a {color:#71331d;text-underline-offset:.2em} a:focus-visible,summary:focus-visible {outline:3px solid #98562c;outline-offset:4px}
tr:target {background:#f4e4cc;scroll-margin-block:1rem}
#observations {scroll-margin-block:1rem}
#observations:focus-visible {outline:3px solid #98562c;outline-offset:4px}
.brand {font-weight:700;letter-spacing:.11em;color:#f1c984}
h1 {font:normal clamp(2.7rem,8vw,6rem)/1 Georgia,serif;margin:.5em 0 .16em}
.subtitle {color:#e1ceba;margin:0 0 1.5rem}
nav {display:flex;flex-wrap:wrap;gap:.65rem;margin-bottom:1.5rem}
nav a,.next {display:inline-block;border-radius:.45rem;border:1px solid #a17f5c;padding:.5rem .8rem}
nav a {color:#fae6cb} nav [aria-current] {background:#f1c984;color:#261b12}
nav a:focus-visible {outline-color:#ffd68c}
article {color:#251e18;background:#f8efe2;border-radius:.7rem;padding:clamp(1rem,4vw,2.4rem)}
h2 {font:normal 2rem Georgia,serif;margin:0 0 .7rem}
dl {display:flex;flex-wrap:wrap;gap:.75rem;margin:1.3rem 0 2rem}
dl div {flex:1 1 12rem;border:1px solid #d5bc9e;padding:.85rem;border-radius:.4rem}
dd {font:normal 1.65rem Georgia,serif;margin:.35rem 0 0;font-variant-numeric:tabular-nums}
dd a {font:normal .9rem/1.5 system-ui,sans-serif}
table {width:100%;border-collapse:collapse;table-layout:fixed;overflow-wrap:anywhere}
caption {text-align:left;font:bold 1.14rem system-ui;margin-bottom:.75rem}
th,td {text-align:left;border-bottom:1px solid #d5bc9e;padding:.58rem .35rem;vertical-align:top}
td span {white-space:normal;color:#604f41}
.research {margin-top:2rem} .research li {margin:.75rem 0} .note-sources {margin:.3rem 0;font-size:.9rem}
.call-evidence {margin:1.5rem 0} .call-evidence h3 {margin-bottom:.25rem} .call-evidence ul {margin-top:0;padding-left:1.4rem}
footer {margin-top:1rem;color:#5d4c3c}
code {overflow-wrap:anywhere}
@media(max-width:460px) {
  table {font-size:.87rem} nav a {font-size:.9rem}
  #observations th:nth-child(1) {width:28%}
  #observations th:nth-child(2) {width:22%}
}
"""


def render_phase_article(data, phase, timeline, scenario_panel="", *, input_available=False,
                         collapsible=False, formatted_cutoff=None, notes_markup=""):
    ticker = escape(data["ticker"])
    _, raw_title = timeline[phase]
    title = escape(raw_title)
    cutoff_label = escape(data["as_of"] if formatted_cutoff is None else formatted_cutoff)
    evidence_open = '<details data-evidence><summary>Evidence and sources</summary>' if collapsible else ""
    evidence_close = '</details>' if collapsible else ""
    metrics = data["metrics"]
    observations = data["observations"]
    window = data.get("market_window")
    market_labels = {}
    if window and window["timing"] == "before_open":
        market_labels = {
            "before_close": "Prior-session regular close",
            "after_close": "Release-session regular close",
            "benchmark_before_close": "Benchmark · prior-session close",
            "benchmark_after_close": "Benchmark · release-session close",
        }
    cards = []
    if span := metrics.get("management_revenue_range_usd_bn"):
        low, high = map(Decimal, span)
        guidance = (f"${low:,.2f}B to ${high:,.2f}B<br>"
                    '<a href="#obs-revenue_guidance">Prior midpoint</a> · <a href="#obs-guidance_band_pct">Prior band</a>')
        if (revenue := observations.get("revenue")) and revenue["unit"] == "USD billions":
            reported = Decimal(revenue["value"])
            if reported > high:
                position = f"${reported - high:,.2f}B above the upper bound"
            elif reported < low:
                position = f"${low - reported:,.2f}B below the lower bound"
            else:
                position = "Within the guidance range"
            guidance += f'<br><a href="#obs-revenue">Reported revenue</a> · {position}'
        cards.append(("Management revenue guidance", guidance))
    if change := metrics.get("revenue_vs_guidance_midpoint_pct"):
        cards.append(("Reported revenue vs. guidance midpoint",
                      f'{float(change):+.2f}%<br><a href="#obs-revenue">Reported revenue</a>'
                      ' · <a href="#obs-revenue_guidance">Prior guidance</a>'))
    for metric, observation, fallback in (
        ("adjusted_eps_vs_estimate_pct", "adjusted_eps_reference", "reference"),
        ("adjusted_eps_vs_study_reference_pct", "study_eps_reference", "study reference"),
    ):
        if observation not in observations or "adjusted_eps" not in observations:
            continue
        reference = observations[observation]
        reference_label = escape(reference.get("label", fallback))
        difference = Decimal(observations["adjusted_eps"]["value"]) - Decimal(reference["value"])
        absolute = f"{difference:+.2f} USD/share"
        if change := metrics.get(metric):
            display = f"{float(change):+.2f}%<br>{absolute}"
        elif Decimal(reference["value"]) <= 0:
            display = absolute
        else:
            continue
        cards.append((f"Adjusted EPS vs. {reference_label}",
                      f'{display}<br><a href="#obs-adjusted_eps">Reported EPS</a>'
                      f' · <a href="#obs-{observation}">{reference_label}</a>'))
    if change := metrics.get("close_to_close_return_pct"):
        cards.append(("Observed regular-session return",
                      f'{float(change):+.2f}%<br><a href="#obs-before_close">Start close</a>'
                      ' · <a href="#obs-after_close">End close</a>'))
    if difference := metrics.get("return_vs_benchmark_pp"):
        benchmark = escape(data["benchmark"] or "Benchmark")
        cards.append((f"{benchmark} return",
                      f'{float(metrics["benchmark_return_pct"]):+.2f}%<br>'
                      '<a href="#obs-benchmark_before_close">Index start close</a>'
                      ' · <a href="#obs-benchmark_after_close">Index end close</a>'))
        cards.append((f"{ticker} vs. {benchmark}",
                      f'{float(difference):+.2f} pp<br><a href="#return-method">Return calculation</a>'))
    if change := metrics.get("fy28_guidance_delta_pp"):
        cards.append(("FY2028 growth outlook revision",
                      f'{float(change):+.0f} pp<br><a href="#obs-prior_fy28_growth">Q2 call evidence</a>'
                      ' · <a href="#obs-current_fy28_growth">Q3 call evidence</a>'))
    gpu_outlook = observations.get("amd_data_center_gpu_outlook_floor")
    prior_gpu_outlook = observations.get("amd_data_center_gpu_prior_outlook")
    if gpu_outlook and prior_gpu_outlook and gpu_outlook["unit"] == prior_gpu_outlook["unit"] == "USD billions":
        prior = Decimal(prior_gpu_outlook["value"])
        floor = Decimal(gpu_outlook["value"])
        cards.append(("AMD FY2024 data center GPU outlook",
                      f'Threshold {floor - prior:+.2f} billion USD<br>'
                      f'<a href="#obs-amd_data_center_gpu_prior_outlook">July outlook cited in October · ${prior:.1f}B</a><br>'
                      f'<a href="#obs-amd_data_center_gpu_outlook_floor">October outlook · above ${floor:.1f}B</a>'))
    summary = "".join(f'<div><dt>{label}</dt><dd>{value}</dd></div>' for label, value in cards)
    research_notes = data.get("research_notes", [])
    cited_keys = (key for note in research_notes for key in note["evidence"])
    evidence_keys = dict.fromkeys((*OBSERVATIONS, *cited_keys))

    def observation_label(key):
        return escape(market_labels.get(key, observations[key].get(
            "label", OBSERVATIONS.get(key, key.replace("_", " ").capitalize()),
        )))

    rows = []
    for key in evidence_keys:
        if key not in observations:
            continue
        row = observations[key]
        label = observation_label(key)
        locator = escape(row["locator"])
        href = row["url"]
        if fragment := SEC_TEXT_FRAGMENTS.get(href, {}).get(key):
            href += f"#:~:text={quote(fragment, safe='')}"
        url = urlsplit(href)
        source = f'<a href="{escape(href)}">{locator}</a>' if url.scheme == "https" and url.hostname else locator
        if key == "study_eps_reference" and row["url"] == NVDA_Q3_NEWSQUAWK:
            source += f'<br><small>{NVDA_Q3_ESTIMATE_BASIS}</small>'
        receipt = row.get("source_receipt")
        if receipt:
            timing_detail = ""
            if timing := row.get("source_timing"):
                opened_at = escape(row["available"][:10])
                call_date = escape(timing["call_at"][:10])
                official = urlsplit(timing["call_source"])
                link = (f'<a href="{escape(timing["call_source"])}">Official call date</a>'
                        if official.scheme == "https" and official.hostname else "Call date")
                timing_detail = (f'<p>{link}: {call_date}. PDF first verified {opened_at}. '
                                 'The replay uses the first verified date.</p>')
            source += (f'<details><summary>Page {escape(str(receipt["page"]))} extraction receipt</summary>'
                       f'<p>PDF SHA-256 <code>{escape(receipt["pdf_sha256"])}</code></p>'
                       f'<p>Page text SHA-256 <code>{escape(receipt["page_text_sha256"])}</code></p>'
                       f'<p>Extractor {escape(receipt["extractor"])}</p>{timing_detail}</details>')
        rows.append(f'<tr id="obs-{escape(key)}" tabindex="-1"><th scope="row">{label}</th><td>{observation_value(row)} '
                    f'<span>{escape(row["unit"])}</span></td><td>{source}</td></tr>')
    notes = []
    for note in research_notes:
        refs = ", ".join(f'<a href="#obs-{quote(key, safe="")}">{observation_label(key)}</a>'
                         for key in note["evidence"])
        notes.append(f'<li><strong>{escape(note["kind"])}</strong> {escape(note["text"])}'
                     f'<p class="note-sources">{refs}</p></li>')
    commentary = f'<section class="research"><h2>Analyst notes</h2><ul>{"".join(notes)}</ul></section>' if notes else ""
    call_contents = call_evidence_nav(observations) if title == "Call review" else ""
    if title == "Next session closed" and not any(label == "Call review" for _, label in timeline):
        call_contents = '<p>Publisher call evidence is unavailable in this replay.</p>'
    after = f'<a class="next" href="{timeline[phase + 1][0]}">{timeline[phase + 1][1]} &rarr;</a>' if phase + 1 < len(timeline) else ""
    window_note = ""
    if window and "close_to_close_return_pct" in metrics:
        start, end = escape(window["before_close"]), escape(window["after_close"])
        basis = "Raw closes" if window["quote_basis"] == "raw-close" else "Split-adjusted closes"
        split = escape(str(window["split_factor"]))
        window_note = (f'<p>Regular-session window <time datetime="{start}">{start}</time> to '
                       f'<time datetime="{end}">{end}</time>. {basis}. Equity split factor: {split}.</p>')
        if "return_vs_benchmark_pp" in metrics:
            method_open, method_close = (
                ('<details id="return-method"><summary>Show the math</summary>', '</details>')
                if collapsible else ('<section id="return-method" aria-labelledby="return-method-title">'
                                     '<h2 id="return-method-title">Return calculation</h2>', '</section>')
            )
            window_note += (
                method_open
                +
                '<p>For each series, divide the end close by the start close, then subtract 1 and multiply by 100. '
                'If the stock prices are raw, multiply the end close by the equity split factor first. '
                'The relative move subtracts the index return from the stock return in percentage points.</p>'
                + method_close
            )
    bundle = ""
    if phase + 1 == len(timeline):
        bundle = '<p><a href="replay.json" download>Download all stages (JSON)</a>'
        if input_available:
            bundle += ' · <a href="input.json" download>Download the pinned case input (JSON)</a>'
        bundle += '</p>'
    return f"""<article><h2>{title}</h2><p>Available through <time datetime="{escape(data["as_of"])}">{cutoff_label}</time></p>
<p><a href="#observations">Jump to observations and sources</a></p>
<dl>{summary}</dl>
{scenario_panel}
{call_contents}
{notes_markup or commentary}
{evidence_open}<table id="observations" tabindex="-1"><caption>Available observations and sources</caption><thead>
<tr><th scope="col">Observation</th><th scope="col">Value</th><th scope="col">Source location</th></tr>
</thead><tbody>{"".join(rows)}</tbody></table>{evidence_close}
<footer>{window_note}<p>The market window includes other news that reached investors between the two closes.</p>
{bundle}
<details><summary>Replay input SHA-256</summary><code>{escape(data["input_sha256"])}</code></details>
<p>{after}</p></footer></article>"""


def render_phase(data, phase, timeline, scenario_panel="", *, input_available=False):
    ticker, quarter = escape(data["ticker"]), escape(data["quarter"])
    title = escape(timeline[phase][1])
    nav = "".join(
        f'<a href="{escape(page)}"{" aria-current=step" if phase == i else ""}>{escape(label)}</a>'
        for i, (page, label) in enumerate(timeline)
    )
    article = render_phase_article(data, phase, timeline, scenario_panel, input_available=input_available)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{ticker} {quarter} · {title} · Night Desk</title>{FAVICON}
<style>{PHASE_STYLE}</style></head><body><main>
<header><div class="brand">NIGHT DESK</div><h1>{ticker} · {quarter}</h1>
<p class="subtitle">Historical earnings replay · CIK {escape(data["cik"])}</p></header>
<nav aria-label="Replay timeline">{nav}</nav>
{article}</main></body></html>"""


def observation_value(row):
    prefix = "More than " if row.get("value_relation") == "greater_than" else ""
    return prefix + escape(row["value"])


def comparison_value(row, unit):
    if row is None or row["unit"] != unit:
        return "Unavailable"
    value = observation_value(row)
    url = urlsplit(row["url"])
    if url.scheme == "https" and url.hostname:
        return f'<a href="{escape(row["url"])}">{value}</a>'
    return value


def surprise_scatter(points, *, benchmark=None):
    if not points:
        return ""

    def limits(values):
        return min(-5, 5 * math.floor(min(values) / 5)), max(5, 5 * math.ceil(max(values) / 5))

    lane = any(point[0] is None for point in points)
    offset = 8 if lane else 0
    full_low, full_high = limits([point[0] for point in points if point[0] is not None] or [0])
    x_low, x_high = max(-15, full_low), min(50, full_high)
    y_low, y_high = limits([point[1] for point in points])
    x_zero = offset + (100 - offset) * -x_low / (x_high - x_low)
    y_zero = 100 * y_high / (y_high - y_low)
    kind = "relative" if benchmark else "stock"
    label_prefix = f"Return vs. {escape(benchmark)}" if benchmark else "Stock return"
    unit = " pp" if benchmark else "%"
    markers = []
    for surprise, move, name, href, attributes in points:
        x = 3 if surprise is None else offset + (100 - offset) * (min(x_high, max(x_low, surprise)) - x_low) / (x_high - x_low)
        y = 100 * (y_high - move) / (y_high - y_low)
        eps_label = "EPS surprise percentage unavailable" if surprise is None else f"EPS surprise {surprise:+.2f}%"
        label = f"{name}, {eps_label}, {label_prefix.lower()} {move:+.2f}{unit}"
        featured = ' data-featured' if name.startswith("NVDA") and "Q3 FY2027" in name else ""
        outside = ' data-outside-axis' if surprise is not None and not x_low <= surprise <= x_high else ""
        marker_direction = "up" if move > 0 else "down" if move < 0 else "flat"
        eps_value = "" if surprise is None else format(surprise, ".12g")
        markers.append(f'<a data-eps-value="{eps_value}" class="plot-point" data-eps-point data-chart-direction="{marker_direction}"{featured}{outside} {attributes} href="{href}" '
                       f'aria-label="{label}" title="{label}" style="--x:{x:.4f}%;--y:{y:.4f}%"></a>')
    hidden = " hidden" if benchmark else ""
    lane_label = '<span class="eps-missing-lane" aria-hidden="true">no %</span>' if lane else ""
    return f'''<figure class="surprise-chart" data-return-chart="{kind}" data-compact-low="{x_low}" data-compact-high="{x_high}"
 data-full-low="{full_low}" data-full-high="{full_high}" data-lane="{offset}" aria-label="EPS surprise and {label_prefix.lower()} chart"{hidden}>
<figcaption>{label_prefix} by EPS surprise</figcaption>
<div class="plot-label">{label_prefix} ({unit.strip()})</div>
<div class="plot" style="--zero-x:{x_zero:.4f}%;--zero-y:{y_zero:.4f}%">{lane_label}
<span class="plot-y-high" aria-hidden="true">{y_high:+d}{unit}</span><span class="plot-y-low" aria-hidden="true">{y_low:+d}{unit}</span>
<span class="plot-x-low" aria-hidden="true">{x_low:+d}%</span><span class="plot-x-high" aria-hidden="true">{x_high:+d}%</span>
{"".join(markers)}</div>
<div class="plot-label plot-x-label">EPS surprise (%)</div>
<p>Dashed lines mark zero. The “no %” lane shows events with an observed return and no percentage surprise. Edge markers identify events beyond the displayed EPS scale.
Choose a point to add or remove it from the comparison. The comparison links to replay evidence.</p>
<p class="eps-chart-coverage" hidden></p>
<p class="eps-point-detail" hidden></p>
<button type="button" data-jump-comparison hidden>View selected comparison</button>
<details data-axis-exceptions hidden><summary>Events outside the EPS scale or without a percentage</summary>
<ul></ul></details>
<p class="eps-plot-empty" hidden>No matching events can be plotted.</p></figure>'''


def eps_direction_table(counts):
    rows = []
    for outcome, label in (("beat", "Above reference"), ("met", "Met reference"), ("miss", "Below reference")):
        cells = "".join(f'<td data-outcome="{outcome}" data-direction="{move}">'
                        f'<span>{counts[outcome, move]}</span><button type="button" hidden></button></td>'
                        for move in ("up", "flat", "down", "unavailable"))
        rows.append(f'<tr><th scope="row">{label}</th>{cells}</tr>')
    return f'''<details class="direction-counts"><summary>Count stock moves by EPS outcome</summary>
<table id="eps-directions"><caption>Observed stock moves in the selected cases</caption>
<thead><tr><th scope="col">EPS outcome</th><th scope="col" data-direction-heading="up">Up</th>
<th scope="col" data-direction-heading="flat">Flat</th><th scope="col" data-direction-heading="down">Down</th>
<th scope="col">Unavailable</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
<p>Counts include events with zero or negative EPS references. They describe this historical sample.</p></details>'''


def write_replay_comparison(bundles, destination, *, review_overview=None, festive=False):
    """Compare verified replay bundles without changing their event-specific timelines."""
    import os

    destination = Path(destination).resolve()
    rows, eps_rows, hyperscale_rows = [], [], []
    observed_stock_cases = percentage_eps_cases = 0
    eps_points = []
    relative_points = []
    directions = Counter()
    issuers, years, references = set(), set(), set()
    fiscal_quarters = set()
    benchmark = None
    for bundle in bundles:
        bundle = Path(bundle).resolve()
        stages = json.loads(bundle.read_text(encoding="utf-8"))
        data = stages[-1]
        release_date = stages[1]["as_of"][:10]
        ticker, year = data["ticker"], release_date[:4]
        issuers.add(ticker)
        years.add(year)
        quarter = data["quarter"]
        fiscal_quarters.add(quarter)
        filters = (f'data-issuer="{escape(ticker)}" data-year="{escape(year)}" '
                   f'data-quarter="{escape(quarter)}"')
        metrics = data["metrics"]
        observed_stock_cases += int(metrics.get("close_to_close_return_pct") is not None)
        current_benchmark = data["benchmark"]
        if not current_benchmark or (benchmark is not None and benchmark != current_benchmark):
            raise ValueError("All replays must use the same benchmark")
        benchmark = current_benchmark
        values = []
        for key in ("revenue_vs_guidance_midpoint_pct", "close_to_close_return_pct", "return_vs_benchmark_pp"):
            value = metrics.get(key)
            values.append(f"{float(value):+.2f}" if value is not None else "Unavailable")
        link = Path(os.path.relpath(bundle.with_name("index.html"), destination.parent)).as_posix()
        release_link = escape(Path(link).with_name("release.html").as_posix())
        market_link = escape(Path(link).with_name("market.html").as_posix())
        date = escape(release_date)
        rows.append(
            f'<tr {filters}><th scope="row"><a href="{escape(link)}">'
            f'{escape(ticker)} · {escape(data["quarter"])}</a><br><time datetime="{date}">{date}</time>'
            f'<br><a href="{release_link}">Results</a> · <a href="{market_link}">Market</a></th>'
            + "".join(f"<td>{value}</td>" for value in values) + "</tr>"
        )
        observations = data.get("observations", {})
        name = escape(f'{data["ticker"]} {data["quarter"]}')
        reference_key = "study_eps_reference" if observations.get("study_eps_reference") else "adjusted_eps_reference"
        reference = observations.get(reference_key)
        eps_key = ("adjusted_eps_vs_study_reference_pct" if "study_eps_reference" in observations
                   else "adjusted_eps_vs_estimate_pct")
        reported_eps = observations.get("adjusted_eps")
        if reference and reported_eps and reference["unit"] == reported_eps["unit"] == "USD/share":
            reference_label = reference.get("label", "Pre-release EPS reference")
            references.add(reference_label)
            label = escape(reference_label)
            reference_filter = f'data-reference="{label}"'
            reference_url = urlsplit(reference["url"])
            reference_link = (f'<a href="{escape(reference["url"])}">{label}</a>'
                              if reference_url.scheme == "https" and reference_url.hostname else label)
            if reference["url"] == NVDA_Q3_NEWSQUAWK:
                reference_link += f'<br><small>{NVDA_Q3_ESTIMATE_BASIS}</small>'
            estimate = comparison_value(reference, "USD/share")
            actual = comparison_value(reported_eps, "USD/share")
            share_basis = reported_eps.get("share_basis")
            basis_note = f"<br>{escape(share_basis)}" if share_basis else ""
            reference_value = Decimal(reference["value"])
            difference = Decimal(reported_eps["value"]) - reference_value
            direction = "Beat" if difference > 0 else "Miss" if difference < 0 else "Met"
            surprise = f'{direction}<br>{difference:+.2f} USD/share'
            eps_percent = None
            if eps_key in metrics:
                surprise += f'<br>{Decimal(metrics[eps_key]):+.2f}%'
                eps_percent = difference / reference_value * 100
                percentage_eps_cases += 1
            highest_threshold = max((threshold for threshold in SURPRISE_THRESHOLDS
                                     if reference_value > 0 and difference * 100 >= reference_value * threshold),
                                    default=0)
            threshold_filter = f'data-surprise-threshold="{highest_threshold}"'
            price_move = values[1]
            reaction = "unavailable"
            raw_return = metrics.get("stock_return_unrounded_pct", metrics.get("close_to_close_return_pct"))
            raw_relative = metrics.get("return_vs_benchmark_unrounded_pp", metrics.get("return_vs_benchmark_pp"))
            relative_move_filter = "unavailable"
            if raw_relative is not None:
                relative_value = Decimal(raw_relative)
                relative_move_filter = ("outperformed" if relative_value > 0 else
                                        "underperformed" if relative_value < 0 else "matched")
            relative_filter = f'data-relative-move="{relative_move_filter}"'
            if price_move != "Unavailable":
                raw_return = Decimal(raw_return)
                reaction = "up" if raw_return > 0 else "down" if raw_return < 0 else "flat"
                price_move = f'<a aria-label="{name} market evidence, {price_move}%" href="{market_link}">{price_move}%</a>'
                point_filters = (f'data-eps="{direction.lower()}" data-move="{reaction}" '
                                 f'{relative_filter} {reference_filter} {threshold_filter} {filters} '
                                 f'data-compare-id="{escape(data["input_sha256"])}"')
                x = float(eps_percent) if eps_percent is not None else None
                eps_points.append((x, float(raw_return), name, market_link, point_filters))
                if raw_relative is not None:
                    relative_points.append((x, float(raw_relative), name, market_link, point_filters))
            window = data.get("market_window") or {}
            closes = {
                "stock_before_close": observations.get("before_close", {}),
                "stock_after_close": observations.get("after_close", {}),
                "benchmark_before_close": observations.get("benchmark_before_close", {}),
                "benchmark_after_close": observations.get("benchmark_after_close", {}),
            }
            market_sources = {
                f"{name}_{suffix}": observation.get(field)
                for name, observation in closes.items()
                for suffix, field in (("value", "value"), ("unit", "unit"),
                                      ("source_url", "url"), ("source_locator", "locator"))
            }
            index_before = closes["benchmark_before_close"].get("value")
            index_after = closes["benchmark_after_close"].get("value")
            index_return = ((Decimal(index_after) / Decimal(index_before) - 1) * 100
                            if index_before is not None and Decimal(index_before) > 0 and index_after is not None else None)
            export = escape(json.dumps({
                "ticker": ticker, "quarter": data["quarter"], "release_available_at": stages[1]["as_of"],
                "reference_eps_usd_per_share": reference["value"], "reported_eps_usd_per_share": reported_eps["value"],
                "eps_surprise_usd_per_share": str(difference), "eps_surprise_pct": str(eps_percent) if eps_percent is not None else None,
                "stock_return_pct": str(raw_return) if raw_return is not None else None,
                "benchmark_relative_pp": raw_relative, "benchmark": benchmark,
                "reference_label": reference_label, "eps_share_basis": share_basis,
                "estimate_method": (data.get("study_cohort") or {}).get("estimate_method"),
                "reference_source": reference["url"], "reported_source": reported_eps["url"],
                "market_replay_path": Path(link).with_name("market.html").as_posix(), "replay_sha256": data["input_sha256"],
                "case_replay_path": link, "reference_available_at": reference["available"],
                "reference_eps_basis": reference.get("basis"), "reported_eps_basis": reported_eps.get("basis"),
                "market_window_start": window.get("before_close"), "market_window_end": window.get("after_close"),
                "market_release_timing": window.get("timing"), "equity_quote_basis": window.get("quote_basis"),
                "equity_split_factor": window.get("split_factor"),
                "benchmark_return_pct": str(index_return) if index_return is not None else None,
                **market_sources,
            }))
            relative_move = f'{Decimal(raw_relative):+.2f} pp' if raw_relative is not None else "Unavailable"
            eps_rows.append(f'<tr data-eps="{direction.lower()}" data-move="{reaction}" {relative_filter} {reference_filter} {threshold_filter} {filters} '
                            f'data-reference-evidence="{escape(link)}#obs-{reference_key}" '
                            f'data-release-evidence="{release_link}#obs-adjusted_eps" data-export="{export}">'
                            f'<th scope="row"><a href="{escape(link)}">{name}</a></th>'
                            f'<td>{estimate}<br>{reference_link}</td>'
                            f'<td>{actual}{basis_note}</td><td>{surprise}</td>'
                            f'<td>{price_move}<br><span class="relative-return">Vs. index {relative_move}</span></td></tr>')
            directions[direction.lower(), reaction] += 1
        if reported := observations.get("hyperscale_revenue_reported"):
            cells = [
                f'<td>{comparison_value(row, "USD billions")}</td>'
                for row in (reported, observations.get("hyperscale_prior_recast"))
            ]
            hyperscale_rows.append(f'<tr {filters}><th scope="row">{name}</th>{"".join(cells)}</tr>')
    eps = ""
    charts_markup = ""
    if eps_rows:
        reference_options = "".join(f"<option>{escape(label)}</option>" for label in sorted(references))
        threshold_options = "".join(f'<option value="{value}">+{value}% or more</option>'
                                    for value in SURPRISE_THRESHOLDS)
        chart_picker = ""
        if relative_points:
            chart_picker = (f'<label>Chart return <select name="chart"><option value="stock">Stock return</option>'
                            f'<option value="relative">Vs. {escape(benchmark)}</option></select></label>')
        issuer_counts = {issuer: sum(f'data-issuer="{issuer}"' in point[4] for point in eps_points)
                         for issuer in sorted(issuers)}
        pills = "".join(f'<button type="button" data-issuer-choice="{escape(issuer)}">{escape(issuer or "All")}'
                        f'{f" <small>{issuer_counts[issuer]}</small>" if issuer else ""}</button>'
                        for issuer in ("", *issuer_counts))
        chart_pills = ('<button type="button" data-chart-choice="stock">Stock</button>'
                       '<button type="button" data-chart-choice="relative">Vs Nasdaq</button>') if relative_points else ""
        charts_markup = f"""<div class="nd-plot-header"><h2 id="eps-beats-stock-down" tabindex="-1">EPS surprise vs. next-close return</h2>
<div aria-label="Filter by issuer" role="group">{pills}</div>
<div aria-label="Return basis" role="group">{chart_pills}</div></div>
{surprise_scatter(eps_points)}
{surprise_scatter(relative_points, benchmark=benchmark)}"""
        eps = f"""<form id="eps-filters" hidden>
<label>EPS outcome <select name="eps"><option value="">All EPS outcomes</option>
<option value="beat">Beat</option><option value="met">Met</option><option value="miss">Miss</option></select></label>
<label id="eps-surprise-threshold">Minimum EPS surprise <select name="minimumSurprise"><option value="">Any size</option>
{threshold_options}</select></label>
<label>Stock move <select name="move"><option value="">All stock moves</option>
<option value="up">Up</option><option value="flat">Flat</option><option value="down">Down</option>
<option value="unavailable">Unavailable</option></select></label>
<label>Relative move <select name="relative"><option value="">All relative moves</option>
<option value="outperformed">Outperformed</option><option value="matched">Matched benchmark</option>
<option value="underperformed">Underperformed</option><option value="unavailable">Unavailable</option></select></label>
<label>EPS reference <select name="reference"><option value="">All EPS references</option>
{reference_options}</select></label>
{chart_picker}
<label>EPS chart scale <select name="scale"><option value="compact">Compact scale</option><option value="full">Full EPS scale</option></select></label>
<button id="reset-eps" type="button">Reset filters</button>
<button id="export-eps" type="button">Export matching EPS events (CSV)</button>
<span id="eps-export-status" role="status" aria-atomic="true"></span>
<p role="status" id="eps-matches"></p>
<p id="eps-observed-returns" hidden></p></form>
{eps_direction_table(directions)}
<section id="eps-side-by-side" hidden>
<h2 tabindex="-1">Compare two events</h2>
<p>Choose from the EPS events matching your filters.</p>
<label>First event <select data-compare-choice></select></label>
<label>Second event <select data-compare-choice></select></label>
<button type="button" data-clear-comparison>Clear selection</button>
<a data-comparison-link hidden>Link to this comparison</a>
<button type="button" data-copy-comparison hidden>Copy comparison link</button>
<p role="status" data-copy-comparison-status></p>
<div class="nd-table"><table hidden>
<caption>Selected earnings events</caption>
<thead><tr><th scope="col">Metric</th><th scope="col" data-compare-heading></th>
<th scope="col" data-compare-heading></th></tr></thead>
<tbody></tbody></table></div>
<p role="status" data-compare-status></p>
</section>
<table id="eps-comparison">
<caption>Adjusted diluted EPS in USD per share and returns over the event window. Relative returns compare with {escape(benchmark)}.</caption>
<thead><tr><th scope="col">Event</th><th scope="col">Pre-release estimate</th>
<th scope="col">Reported EPS</th><th scope="col">EPS surprise</th>
<th scope="col">Market reaction</th></tr></thead>
<tbody>{"".join(eps_rows)}</tbody></table>
<p>Percentage surprise requires a positive reference. The filter uses the unrounded surprise.
Each row identifies its EPS reference source.</p>"""
    filters_script = r"""<script>
const caseFilters = document.getElementById("case-filters");
const epsFilters = document.getElementById("eps-filters");
const rows = document.querySelectorAll("tr[data-issuer], [data-eps-point]");
const directionTable = document.getElementById("eps-directions");
const directionCells = directionTable?.querySelectorAll("td[data-outcome]") ?? [];
const directionHeadings = directionTable?.querySelectorAll("[data-direction-heading]") ?? [];
const relativeDirections = {outperformed: "up", matched: "flat", underperformed: "down", unavailable: "unavailable"};
const relativeFilters = {up: "outperformed", flat: "matched", down: "underperformed", unavailable: "unavailable"};
const relativeHeadings = {up: "Outperformed", flat: "Matched", down: "Underperformed"};
const stockHeadings = {up: "Up", flat: "Flat", down: "Down"};
const epsOutcomes = {beat: "EPS above reference", met: "EPS met reference", miss: "EPS below reference"};
const charts = document.querySelectorAll("[data-return-chart]");
const exportButton = document.getElementById("export-eps");
const exportStatus = document.getElementById("eps-export-status");
const observedReturns = document.getElementById("eps-observed-returns");
const activePoints = new Map();
const filterFields = document.querySelectorAll("#case-filters select, #eps-filters select");
const filterDefaults = new Map(Array.from(filterFields, field => [field.name, field.value]));
const filterPrefix = "#filters?";
function restoreFilters() {
    const hash = location.hash;
    const presets = {
        "#eps-beats-stock-down": "eps=beat&move=down",
        "#eps-surprise-threshold": "minimumSurprise=10",
    };
    const query = hash.startsWith(filterPrefix) ? hash.slice(filterPrefix.length) : (presets[hash] ?? "");
    const saved = new URLSearchParams(query);
    for (const field of filterFields) {
        const value = saved.get(field.name);
        field.value = Array.from(field.options).some(option => option.value === value)
            ? value : filterDefaults.get(field.name);
    }
}
function saveFilters() {
    const saved = new URLSearchParams();
    for (const field of filterFields) {
        if (field.value !== filterDefaults.get(field.name)) saved.set(field.name, field.value);
    }
    for (const [index, choice] of comparisonChoices.entries()) {
        if (choice.value) saved.set("event" + (index + 1), choice.value);
    }
    const hash = saved.size ? filterPrefix + saved.toString() : "";
    if (hash !== location.hash) history.replaceState(null, "", location.href.split("#")[0] + hash);
    const comparisonLink = comparison?.querySelector("[data-comparison-link]");
    if (comparisonLink) comparisonLink.href = location.href;
}
function csvCell(value, column) {
    let text = String(value ?? "");
    const numeric = /(?:_usd_per_share|_pct|_pp|_close_value)$/.test(column) && Number.isFinite(Number(text));
    if (!numeric && /^\s*[=+@-]/.test(text)) text = "'" + text;
    return `"${text.replaceAll('"', '""')}"`;
}
function exportMatchingEvents() {
    const events = Array.from(document.querySelectorAll("tr[data-export]:not([hidden])"),
                              row => JSON.parse(row.dataset.export));
    if (!events.length) return;
    const columns = Object.keys(events[0]);
    const lines = [columns.join(","), ...events.map(event => columns.map(column => csvCell(event[column], column)).join(","))];
    const file = new Blob([lines.join("\r\n") + "\r\n"], {type: "text/csv;charset=utf-8"});
    const url = URL.createObjectURL(file);
    const link = document.createElement("a");
    link.href = url;
    link.download = "night-desk-earnings-comparison.csv";
    link.click();
    exportStatus.textContent = `CSV prepared with ${events.length} matching EPS ${events.length === 1 ? "event" : "events"}.`;
    setTimeout(() => URL.revokeObjectURL(url), 1000);
}
exportButton?.addEventListener("click", exportMatchingEvents);
function describePoint(event) {
    const point = event.target.closest("[data-eps-point]");
    if (!point) return;
    const chart = point.closest("[data-return-chart]");
    activePoints.set(chart, point);
    const pointDetail = chart.querySelector(".eps-point-detail");
    pointDetail.textContent = point.getAttribute("aria-label");
    pointDetail.hidden = false;
}
for (const chart of charts) {
    chart.addEventListener("focusin", describePoint);
    chart.addEventListener("pointerover", describePoint);
}
function match(value, expected) {
    return value === "" || value === expected;
}
function describeObservedReturns(returns, relative) {
    const label = relative ? "Benchmark-relative return" : "Stock return";
    const unit = relative ? " pp" : "%";
    returns.sort((a, b) => a - b);
    const length = returns.length;
    const middle = Math.floor(length / 2);
    const median = length % 2 ? returns[middle] : (returns[middle - 1] + returns[middle]) / 2;
    const format = new Intl.NumberFormat("en-US", {signDisplay: "exceptZero", minimumFractionDigits: 2, maximumFractionDigits: 2});
    const shown = value => format.format(value) + unit;
    return `${label} observed in ${length} ${length === 1 ? "event" : "events"}. `
        + `Low ${shown(returns[0])} · Median ${shown(median)} · High ${shown(returns[length - 1])}.`;
}
function describeIssuerReturns(issuers, relative) {
    const direction = relative ? "underperformed" : "fell";
    const groups = [...issuers].sort(([left], [right]) => left.localeCompare(right));
    return ` By issuer (${direction}/observed): `
        + groups.map(([issuer, counts]) => `${issuer} ${counts.negative}/${counts.observed}`).join(" · ") + ".";
}
const comparison = document.getElementById("eps-side-by-side");
const comparisonChoices = [...(comparison?.querySelectorAll("[data-compare-choice]") ?? [])];
const comparisonPoints = document.querySelectorAll("[data-compare-id]");
const eventRecords = new Map(Array.from(document.querySelectorAll("#eps-comparison tr[data-export]"), row => {
    const data = JSON.parse(row.dataset.export);
    data.reference_evidence = row.dataset.referenceEvidence;
    data.release_evidence = row.dataset.releaseEvidence;
    return [data.replay_sha256, {row, data}];
}));
function eventLabel(data) {
    return `${data.ticker} ${data.quarter} · ${data.release_available_at.slice(0, 10)}`;
}
function drawComparison() {
    const table = comparison.querySelector("table");
    const status = comparison.querySelector("[data-compare-status]");
    const records = comparisonChoices.map(choice => eventRecords.get(choice.value)?.data);
    table.hidden = records.some(record => !record) || records[0] === records[1];
    const available = comparisonChoices[0].options.length - 1;
    if (available === 0) status.textContent = "No EPS events match these filters.";
    else if (available === 1) status.textContent = "Only one EPS event matches. Widen the filters to compare two.";
    else if (records[0] && records[0] === records[1]) status.textContent = "Choose two different events.";
    else if (!table.hidden) status.textContent = `Comparing ${eventLabel(records[0])} and ${eventLabel(records[1])}.`;
    else {
        const selectedEvent = records.find(Boolean);
        status.textContent = selectedEvent
            ? `${eventLabel(selectedEvent)} selected. Choose one more event to compare.`
            : "Select two events to compare.";
    }
    for (const link of document.querySelectorAll("[data-jump-comparison]")) link.hidden = table.hidden;
    comparison.querySelector("[data-clear-comparison]").disabled = !comparisonChoices.some(choice => choice.value);
    comparison.querySelector("[data-comparison-link]").hidden = table.hidden;
    comparison.querySelector("[data-copy-comparison]").hidden = table.hidden || !navigator.clipboard?.writeText;
    comparison.querySelector("[data-copy-comparison-status]").textContent = "";
    const selected = new Set(comparisonChoices.map(choice => choice.value).filter(Boolean));
    for (const point of comparisonPoints) {
        point.toggleAttribute("data-compared", selected.has(point.dataset.compareId));
        point.setAttribute("role", "button");
        point.setAttribute("aria-pressed", String(selected.has(point.dataset.compareId)));
    }
    const body = table.tBodies[0];
    body.replaceChildren();
    if (table.hidden) return;
    const headers = table.querySelectorAll("[data-compare-heading]");
    records.forEach((record, index) => {
        const link = document.createElement("a");
        link.href = record.case_replay_path;
        link.textContent = eventLabel(record);
        headers[index].replaceChildren(link);
    });
    const number = new Intl.NumberFormat("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2});
    const metric = (value, unit) => value === null || value === undefined ? "Unavailable" : number.format(value) + unit;
    const fields = [
        ["EPS reference", data => data.reference_label, "Reference evidence", data => data.reference_evidence],
        ["Reference EPS basis", data => data.reference_eps_basis || data.eps_share_basis || "Unspecified"],
        ["Reported EPS basis", data => data.reported_eps_basis || data.eps_share_basis || "Unspecified"],
        ["Reference EPS", data => metric(data.reference_eps_usd_per_share, " USD/share")],
        ["Reported EPS", data => metric(data.reported_eps_usd_per_share, " USD/share"), "Release evidence",
            data => data.release_evidence],
        ["EPS surprise in dollars", data => metric(data.eps_surprise_usd_per_share, " USD/share")],
        ["EPS surprise", data => metric(data.eps_surprise_pct, "%")],
        ["Next-close stock return", data => metric(data.stock_return_pct, "%"), "Market evidence",
            data => data.stock_return_pct != null ? data.market_replay_path : null],
        ["Return relative to benchmark", data => metric(data.benchmark_relative_pp, " pp") + " · " + data.benchmark],
    ];
    for (const [label, getValue, evidenceLabel, evidencePath] of fields) {
        const row = body.insertRow();
        const heading = document.createElement("th");
        heading.scope = "row";
        heading.textContent = label;
        row.append(heading);
        for (const record of records) {
            const cell = row.insertCell();
            cell.textContent = getValue(record);
            const href = evidencePath?.(record);
            if (href) {
                const link = document.createElement("a");
                link.href = href;
                link.textContent = evidenceLabel;
                link.setAttribute("aria-label", `${evidenceLabel} for ${eventLabel(record)}`);
                cell.append(document.createElement("br"), link);
            }
        }
    }
}
function updateComparisonChoices() {
    if (!comparison) return;
    for (const choice of comparisonChoices) {
        const selected = choice.value;
        choice.replaceChildren(new Option("Select an event", ""));
        for (const [id, {row, data}] of eventRecords) {
            if (!row.hidden) choice.append(new Option(eventLabel(data), id));
        }
        if ([...choice.options].some(option => option.value === selected)) choice.value = selected;
        choice.disabled = choice.options.length === 1;
    }
    comparison.hidden = false;
    drawComparison();
}
function syncComparison() {
    drawComparison();
    saveFilters();
}
function restoreComparison() {
    const hash = location.hash;
    const params = new URLSearchParams(hash.startsWith(filterPrefix) ? hash.slice(filterPrefix.length) : "");
    for (const [index, choice] of comparisonChoices.entries()) {
        const id = params.get("event" + (index + 1));
        choice.value = [...choice.options].some(option => option.value === id) ? id : "";
    }
    drawComparison();
    const link = comparison?.querySelector("[data-comparison-link]");
    if (link) link.href = location.href;
}
for (const choice of comparisonChoices) choice.addEventListener("change", syncComparison);
comparison?.querySelector("[data-copy-comparison]").addEventListener("click", async () => {
    const link = comparison.querySelector("[data-comparison-link]");
    const status = comparison.querySelector("[data-copy-comparison-status]");
    const url = link.href;
    try {
        await navigator.clipboard.writeText(url);
        if (!link.hidden && link.href === url) status.textContent = "Comparison link copied.";
    } catch {
        if (!link.hidden && link.href === url) status.textContent = "Clipboard unavailable. Use Link to this comparison.";
    }
});
for (const button of document.querySelectorAll("[data-jump-comparison]")) {
    button.addEventListener("click", () => comparison?.querySelector("h2").focus());
}

for (const point of comparisonPoints) {
    point.addEventListener("click", event => {
        if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
        event.preventDefault();
        const id = point.dataset.compareId;
        const chosen = comparisonChoices.find(choice => choice.value === id);
        if (chosen) chosen.value = "";
        else (comparisonChoices.find(choice => !choice.value) ?? comparisonChoices[1]).value = id;
        syncComparison();
        const detail = point.closest("figure").querySelector(".eps-point-detail");
        describePoint(event);
        detail.textContent += chosen ? " · Removed from comparison." : " · Added to comparison.";
    });
    point.addEventListener("keydown", event => {
        if (event.key === " ") {
            event.preventDefault();
            point.click();
        }
    });
}
comparison?.querySelector("[data-clear-comparison]").addEventListener("click", () => {
    for (const choice of comparisonChoices) choice.value = "";
    syncComparison();
    comparisonChoices[0].focus();
});
function updateFilteredSummary(counts, epsEvents, relative) {
    const summary = document.querySelector("[data-filtered-summary]");
    if (!summary) return;
    const count = (outcome, direction) => counts.get(`${outcome}:${direction}`) ?? 0;
    const directions = ["up", "flat", "down", "unavailable"];
    const beats = directions.reduce((sum, direction) => sum + count("beat", direction), 0);
    const others = directions.reduce((sum, direction) => sum + count("met", direction) + count("miss", direction), 0);
    const down = relative ? "underperformed" : "fell";
    const up = relative ? "outperformed" : "rose";
    const captions = [
        [`Beat, then ${down}`, count("beat", "down"), `Of ${beats} EPS beats in this selection`],
        [`Beat, then ${up}`, count("beat", "up"), `Of ${beats} EPS beats in this selection`],
        ["Met or missed", others, `${count("met", "down") + count("miss", "down")} ${down}`],
    ];
    for (const [index, tile] of Array.from(summary.children).entries()) {
        const [label, value, detail] = captions[index];
        tile.querySelector(".nd-label").textContent = label;
        tile.querySelector("strong").textContent = value;
        tile.querySelector("small").textContent = detail;
    }
    const missing = ["beat", "met", "miss"].reduce((sum, outcome) => sum + count(outcome, "unavailable"), 0);
    const metric = relative ? "return relative to Nasdaq" : "stock return";
    document.querySelector("[data-summary-scope]").textContent =
        `${epsEvents} matching EPS events · ${epsEvents - missing} with observed ${metric}`;
}
function updateChartScale(chart, useFullScale) {
    const plot = chart.querySelector(".plot");
    const low = Number(useFullScale ? chart.dataset.fullLow : chart.dataset.compactLow);
    const high = Number(useFullScale ? chart.dataset.fullHigh : chart.dataset.compactHigh);
    const lane = Number(chart.dataset.lane);
    const coordinate = value => lane + (100 - lane) * (value - low) / (high - low);
    plot.style.setProperty("--zero-x", coordinate(0) + "%");
    const label = value => (value > 0 ? "+" : "") + value + "%";
    plot.querySelector(".plot-x-low").textContent = label(low);
    plot.querySelector(".plot-x-high").textContent = label(high);
    const exceptions = chart.querySelector("[data-axis-exceptions]");
    const list = exceptions.querySelector("ul");
    list.replaceChildren();
    for (const point of plot.querySelectorAll("[data-eps-value]")) {
        const unavailable = point.dataset.epsValue === "";
        const value = Number(point.dataset.epsValue);
        const outside = !unavailable && (value < low || value > high);
        point.style.setProperty("--x", (unavailable ? 3 : coordinate(Math.min(high, Math.max(low, value)))) + "%");
        point.toggleAttribute("data-outside-axis", outside);
        if (!point.hidden && (outside || unavailable)) {
            const item = document.createElement("li");
            const link = document.createElement("a");
            link.href = point.href;
            link.textContent = point.getAttribute("aria-label");
            item.append(link);
            list.append(item);
        }
    }
    exceptions.hidden = list.childElementCount === 0;
}
function showMatches() {
    const {issuer, year, quarter} = caseFilters.elements;
    const eps = epsFilters?.elements.eps.value ?? "";
    const threshold = Number(epsFilters?.elements.minimumSurprise.value ?? "");
    const move = epsFilters?.elements.move.value ?? "";
    const relative = epsFilters?.elements.relative.value ?? "";
    const reference = epsFilters?.elements.reference.value ?? "";
    const returnMetric = epsFilters?.elements.chart?.value ?? "stock";
    const countsRelative = returnMetric === "relative";
    let events = 0;
    let epsEvents = 0;
    const directionCounts = new Map();
    const returns = [];
    const issuerReturns = new Map();
    for (const row of rows) {
        const isEps = "eps" in row.dataset;
        row.hidden = !match(issuer.value, row.dataset.issuer) || !match(year.value, row.dataset.year)
            || !match(quarter.value, row.dataset.quarter)
            || (isEps && (!match(eps, row.dataset.eps) || Number(row.dataset.surpriseThreshold) < threshold
                || !match(move, row.dataset.move)
                || !match(relative, row.dataset.relativeMove) || !match(reference, row.dataset.reference)));
        if (!row.hidden && row.closest("#event-comparison")) events += 1;
        if (!row.hidden && row.closest("#eps-comparison")) {
            epsEvents += 1;
            if (threshold > 0) {
                const record = JSON.parse(row.dataset.export);
                const value = countsRelative ? record.benchmark_relative_pp : record.stock_return_pct;
                if (value !== null && Number.isFinite(Number(value))) {
                    const observed = Number(value);
                    returns.push(observed);
                    const issuer = row.dataset.issuer;
                    const counts = issuerReturns.get(issuer) ?? {observed: 0, negative: 0};
                    counts.observed += 1;
                    counts.negative += Number(observed < 0);
                    issuerReturns.set(issuer, counts);
                }
            }
            const direction = countsRelative ? relativeDirections[row.dataset.relativeMove] : row.dataset.move;
            const key = `${row.dataset.eps}:${direction}`;
            directionCounts.set(key, (directionCounts.get(key) ?? 0) + 1);
        }
    }
    document.getElementById("case-matches").textContent = events ? `${events} matching events` : "No matching events.";
    if (epsFilters) {
        document.getElementById("eps-matches").textContent =
            epsEvents ? `${epsEvents} matching EPS event${epsEvents === 1 ? "" : "s"}` : "No matching EPS events.";
        exportStatus.textContent = "";
    }
    if (observedReturns) {
        observedReturns.hidden = threshold === 0 || !returns.length;
        if (!observedReturns.hidden) {
            observedReturns.textContent = describeObservedReturns(returns, countsRelative)
                + describeIssuerReturns(issuerReturns, countsRelative);
        }
    }
    updateFilteredSummary(directionCounts, epsEvents, countsRelative);
    if (exportButton) exportButton.disabled = epsEvents === 0;
    updateComparisonChoices();
    for (const chart of charts) {
        chart.hidden = chart.dataset.returnChart !== returnMetric;
        updateChartScale(chart, epsFilters?.elements.scale.value === "full");
        const points = chart.querySelectorAll("[data-eps-point]:not([hidden])");
        const noPercentage = chart.querySelectorAll('[data-eps-value=""]:not([hidden])').length;
        const noReturn = epsEvents - points.length;
        const coverage = chart.querySelector(".eps-chart-coverage");
        coverage.hidden = epsEvents === 0;
        coverage.textContent = [
            `${points.length} of ${epsEvents} matching EPS events plotted`,
            ...(noPercentage ? [`${noPercentage} in the “no %” lane`] : []),
            ...(noReturn ? [`${noReturn} without the selected return measure`] : []),
        ].join(" · ");
        chart.querySelector(".eps-plot-empty").hidden = points.length > 0;
        if (activePoints.get(chart)?.hidden) chart.querySelector(".eps-point-detail").hidden = true;
    }
    if (directionTable) {
        const metric = countsRelative ? "benchmark-relative" : "stock";
        directionTable.caption.textContent = `Observed ${metric} moves in the selected cases`;
        directionTable.parentElement.querySelector("summary").textContent = `Count ${metric} moves by EPS outcome`;
        const headings = countsRelative ? relativeHeadings : stockHeadings;
        for (const heading of directionHeadings) heading.textContent = headings[heading.dataset.directionHeading];
    }
    for (const cell of directionCells) {
        const {outcome, direction} = cell.dataset;
        const count = directionCounts.get(`${outcome}:${direction}`) ?? 0;
        const heading = (countsRelative ? relativeHeadings : stockHeadings)[direction] ?? "Return unavailable";
        const button = cell.querySelector("button");
        const text = cell.querySelector("span");
        text.textContent = count;
        text.hidden = count > 0;
        button.hidden = count === 0;
        button.textContent = count;
        button.setAttribute("aria-label", `Show ${count} matching events, ${epsOutcomes[outcome]}, ${heading}`);
    }
}
directionTable?.addEventListener("click", event => {
    const cell = event.target.closest("button")?.closest("td[data-outcome]");
    if (!cell) return;
    const {eps, move, relative, chart} = epsFilters.elements;
    eps.value = cell.dataset.outcome;
    if (chart?.value === "relative") {
        relative.value = relativeFilters[cell.dataset.direction];
    } else {
        move.value = cell.dataset.direction;
    }
    showMatches();
    saveFilters();
    const caption = document.querySelector("#eps-comparison caption");
    caption.tabIndex = -1;
    caption.focus();
});
for (const form of [caseFilters, epsFilters]) {
    if (!form) continue;
    form.addEventListener("change", () => { showMatches(); saveFilters(); });
    form.hidden = false;
}
addEventListener("hashchange", () => { restoreFilters(); showMatches(); restoreComparison(); });
function syncPills() {
    for (const button of document.querySelectorAll("[data-issuer-choice], [data-chart-choice]")) {
        const selected = button.hasAttribute("data-issuer-choice")
            ? caseFilters.elements.issuer.value === button.dataset.issuerChoice
            : epsFilters.elements.chart.value === button.dataset.chartChoice;
        button.setAttribute("aria-pressed", String(selected));
    }
}
for (const button of document.querySelectorAll("[data-issuer-choice], [data-chart-choice]")) {
    button.addEventListener("click", () => {
        const control = button.hasAttribute("data-issuer-choice") ? caseFilters.elements.issuer : epsFilters.elements.chart;
        control.value = button.dataset.issuerChoice ?? button.dataset.chartChoice;
        control.dispatchEvent(new Event("change", {bubbles: true}));
    });
}
for (const form of [caseFilters, epsFilters]) form?.addEventListener("change", syncPills);
document.getElementById("reset-eps")?.addEventListener("click", () => {
    for (const field of filterFields) field.value = filterDefaults.get(field.name);
    for (const choice of comparisonChoices) choice.value = "";
    showMatches();
    saveFilters();
    syncPills();
});
addEventListener("hashchange", syncPills);
restoreFilters();
showMatches();
restoreComparison();
syncPills();
</script>"""
    issuer_options = "".join(f'<option>{escape(issuer)}</option>' for issuer in sorted(issuers))
    year_options = "".join(f'<option>{escape(year)}</option>' for year in sorted(years, reverse=True))
    quarter_options = "".join(f'<option>{escape(quarter)}</option>'
                             for quarter in sorted(fiscal_quarters, key=lambda quarter: (quarter[-4:], quarter[:2]),
                                                   reverse=True))
    hyperscale = ""
    if hyperscale_rows:
        body = "".join(hyperscale_rows)
        hyperscale = f"""<h2>Hyperscale revenue</h2><table>
<caption>USD billions, as disclosed in each quarter</caption>
<thead><tr><th scope="col">Disclosure</th><th scope="col">Current quarter</th>
<th scope="col">Prior quarter recast</th></tr></thead><tbody>{body}</tbody></table>
<p>A recast changes how earlier revenue is classified. Use the recast when comparing across a classification change.</p>"""
    introduction = '</head><body><main><small>NIGHT DESK</small><h1>Compare earnings replays</h1>'
    footer = ""
    all_events_open = all_events_close = ""
    if review_overview is not None:
        from .review_theme import DISPLAY_SCRIPT, STYLE, festive_decoration, sidebar

        festive_class = ' class="nd-festive"' if festive else ""
        introduction = (f'<style>{STYLE}</style></head><body class="nd-review"><div{festive_class}>'
                        + festive_decoration(festive) + sidebar("compare.html")
                        + f'<main id="nd-main" tabindex="-1">{review_overview}')
        footer = "</div>" + DISPLAY_SCRIPT
        all_events_open = '<details class="nd-card nd-table-fold"><summary>All events as a table</summary>'
        all_events_close = "</details>"
    archive_scope = (
        '<details class="nd-card" id="compare-coverage"><summary>How many events are covered?</summary>'
        '<dl><dt>Archived replays</dt>'
        f'<dd data-archive-count="replays">{len(rows)}</dd>'
        '<dt>Observed stock return</dt>'
        f'<dd data-archive-count="stock">{observed_stock_cases}</dd>'
        '<dt>Comparable EPS in USD/share</dt>'
        f'<dd data-archive-count="eps">{len(eps_rows)}</dd>'
        '<dt>Percentage EPS surprise</dt>'
        f'<dd data-archive-count="percentage">{percentage_eps_cases}</dd></dl>'
        '<p>Stock returns require verified closing prices for the event window. Comparable EPS requires reported EPS '
        'and a verified pre-release reference with matching units. Percentage surprise also requires a positive '
        'reference. Compare uses a separate lane for charted events without that percentage.</p>'
        '<p>These counts cover the full archive. Filtered EPS and return counts are shown with the selection.</p>'
        '</details>'
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Earnings comparison · Night Desk</title>{FAVICON}
<style>
:root {{background:#161310;color:#f8eee1;font:16px/1.5 system-ui,sans-serif}}
main {{width:min(62rem,calc(100% - 2rem));margin:3rem auto}}
h1 {{font:normal clamp(2.3rem,6vw,4rem) Georgia,serif;margin:.5em 0}}
small {{color:#f1c984;letter-spacing:.12em;font-weight:700}}
section {{background:#f8efe2;color:#251e18;padding:clamp(.7rem,4vw,2rem);border-radius:.7rem}}
table {{width:100%;table-layout:fixed;border-collapse:collapse;overflow-wrap:anywhere}}
th,td {{text-align:left;border-bottom:1px solid #d5bc9e;padding:.65rem .35rem;vertical-align:top}}
a {{color:#71331d;text-underline-offset:.2em}} a:focus-visible {{outline:3px solid #98562c;outline-offset:3px}}
form label {{display:inline-flex;flex-wrap:wrap;align-items:center;gap:.35rem;margin:0 .5rem .35rem 0;max-width:100%}}
form select,form button {{max-width:100%}}
select,button {{font:inherit;color:inherit;background:#fffaf3;border:1px solid #916d47;border-radius:.25rem;padding:.25rem}}
select:focus-visible,button:focus-visible {{outline:3px solid #98562c;outline-offset:3px}}
button:disabled {{opacity:.6}}
.surprise-chart {{margin:1rem 0 1.6rem}}
.direction-counts {{margin:.7rem 0 1rem}}
.direction-counts caption {{text-align:left;margin-top:.6rem}}
summary:focus-visible {{outline:3px solid #98562c;outline-offset:3px}}
.surprise-chart figcaption {{font-weight:700;margin-bottom:.5rem}}
.plot-label {{font-size:.85rem}}
.plot-x-label {{text-align:center;margin-top:1.5rem}}
.plot {{position:relative;height:clamp(13rem,38vw,20rem);margin:.4rem 1.7rem 0 2.4rem;border:1px solid #aa8e6e;background:#fcf5ea}}
.plot::before,.plot::after {{content:"";position:absolute;pointer-events:none}}
.plot::before {{left:var(--zero-x);height:100%;border-left:1px dashed #705b4e}}
.plot::after {{top:var(--zero-y);width:100%;border-top:1px dashed #705b4e}}
.plot-y-high,.plot-y-low,.plot-x-low,.plot-x-high {{position:absolute;font-size:.75rem;white-space:nowrap}}
.plot-y-high,.plot-y-low {{right:calc(100% + .3rem)}} .plot-y-high {{top:0}} .plot-y-low {{bottom:0}}
.plot-x-low,.plot-x-high {{top:calc(100% + .2rem)}} .plot-x-low {{left:0}} .plot-x-high {{right:0}}
.plot-point {{position:absolute;z-index:1;left:var(--x);top:var(--y);transform:translate(-50%,-50%);width:.9rem;height:.9rem;border-radius:50%;background:#673620;border:2px solid #fcf5ea;box-shadow:0 0 0 1px #673620}}
.plot-point[data-chart-direction="up"] {{background:#24624b;box-shadow:0 0 0 1px #24624b}}
.eps-missing-lane {{position:absolute;left:0;top:0;bottom:0;width:6%;background:#a9988115;border-right:1px dashed #a9988160;text-align:center;font: .65rem monospace;white-space:nowrap}}
.plot-point:focus-visible,.plot-point:hover {{z-index:2}}
@media(max-width:450px) {{table {{font-size:.83rem}}}}
</style>{introduction}
{archive_scope}
<section class="nd-chart-panel">{charts_markup}</section>
<section class="nd-chart-data"><h2>Explore the event data</h2><form id="case-filters" hidden>
<label>Issuer <select name="issuer"><option value="">All issuers</option>{issuer_options}</select></label>
<label>Release year <select name="year"><option value="">All years</option>{year_options}</select></label>
<label>Fiscal quarter <select name="quarter"><option value="">All fiscal quarters</option>{quarter_options}</select></label>
<p role="status" id="case-matches"></p></form>
{all_events_open}<table id="event-comparison"><thead><tr><th scope="col">Event</th><th scope="col">Revenue vs. guidance midpoint (%)</th>
<th scope="col">Window return (%)</th><th scope="col">Vs. {escape(benchmark or "")} (pp)</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table>{all_events_close}
<p>Each market page shows the two regular closes used for that event. The window can include additional news.</p>
{eps}
{hyperscale}
</section></main>{filters_script}{footer}</body></html>""", encoding="utf-8", newline="\n")
    return destination
