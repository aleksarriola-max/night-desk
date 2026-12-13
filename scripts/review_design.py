"""Build the public dashboard from the verified review inputs."""
import json
from datetime import date
from decimal import Decimal
from html import escape
from pathlib import Path
from shutil import copyfile
from statistics import median

from nightdesk.return_study import scenario_bucket
from scripts.review_archil_experiment import experiment, micron_fork_comparison
from scripts.review_workspaces import write_workspaces
from scripts.review_cover import STYLE as COVER_STYLE, SCRIPT as COVER_SCRIPT, cover_markup
from nightdesk.review_theme import STYLE, display_time, document, festive_decoration, sidebar
from scripts import review_polish as P


def read(root, name, default):
    path = root / name
    return json.loads(path.read_bytes()) if path.is_file() else default


def card(label, title, body):
    return f'<article class="nd-card"><div class="nd-label">{label}</div><h2>{title}</h2>{body}</article>'


def tile(label, value, details):
    return (f'<div class="nd-card"><div class="nd-label">{label}</div><strong class="nd-value">{value}</strong>'
            f'<small>{details}</small></div>')


def hero(label, title, following=""):
    return f'<header class="nd-hero"><div><div class="nd-label">{label}</div><h1>{title}</h1></div>{following}</header>'


def range_track(low, high, marker, label):
    start, end = min(low, marker), max(high, marker)
    span = end - start
    if span <= 0:
        return ""
    percent = lambda value: 6 + 88 * float((value - start) / span)
    left, right, dot = percent(low), percent(high), percent(marker)
    return (f'<span class="nd-range" role="img" aria-label="{escape(label)}"><i style="left:{left:.1f}%;'
            f'width:{right-left:.1f}%"></i><b style="left:{dot:.1f}%"></b></span>')


def sealed_strip(scenario, training, low, high, median):
    dots = []
    threshold = scenario.get("surprise_threshold_pct")
    threshold = Decimal(threshold) if threshold is not None else None
    for digest in scenario["training_inputs"]:
        if digest not in training:
            continue
        event = training[digest]
        facts = event["observations"]
        reference = facts.get("study_eps_reference") or facts["adjusted_eps_reference"]
        if scenario_bucket(Decimal(facts["adjusted_eps"]["value"]), Decimal(reference["value"]), threshold) != "beat":
            continue
        value = event["metrics"].get("stock_return_unrounded_pct", event["metrics"].get("close_to_close_return_pct"))
        if value is not None:
            dots.append((event["quarter"], Decimal(value)))
    if len(dots) != scenario["scenarios"]["beat"]["stock_n"]:
        return range_track(low, high, median, "Middle half and median of historical returns")
    edge = max(Decimal(5), max(abs(value) for _, value in dots), abs(low), abs(high)) * Decimal("1.05")
    def place(value):
        return 50 + 48 * float(value / edge)
    marks = "".join(
        f'<b class="{"up" if value > 0 else "down"}" style="left:{place(value):.2f}%;top:{index % 3 * 8 - 5}px" '
        f'title="{escape(quarter)}: {value:+.2f}%"></b>'
        for index, (quarter, value) in enumerate(dots)
    )
    return (f'<div class="nd-range nd-dot-range" role="img" aria-label="{len(dots)} historical returns. '
            f'Median {median:+.2f}%. Expand Historical inputs for individual returns.">'
            f'<i style="left:{place(low):.2f}%;width:{place(high)-place(low):.2f}%"></i>'
            f'<span style="left:{place(median):.2f}%"></span>{marks}</div>')


def write_dashboard(root, study, sealed, proof, *, training, festive=False):
    cases = read(root, "replay-cases.json", [])
    replay = read(root, "replay.json", [])
    if not cases or len(replay) != 4 or replay[0].get("ticker") != "NVDA":
        return
    current = replay[-1]
    close = next(stage for stage in replay if "close_to_close_return_pct" in stage["metrics"])
    observations = current["observations"]
    seal_paths = sorted(root.glob("*-pre-release-seal.json"))
    seal = next((read(root, path.name, {}) for path in seal_paths if path.name == "micron-any-beat-pre-release-seal.json"), {})
    night = read(root, "sec-night-shift-receipt.json", {})
    recovery = read(root, "publication-recovery-receipt.json", {})
    days = ""
    seal_range = ""
    seal_summary = "<p>Open the verified scenarios and their receipts.</p>"
    if seal:
        scheduled = seal["packet"]["scheduled_release"]["at"]
        scenario = seal["packet"]["scenario"]
        beat = scenario["scenarios"]["beat"]
        lo, hi = map(Decimal, beat["stock_range_pct"])
        ref = scenario["eps_reference"]["value"]
        seal_summary = (f'<p>Micron’s adjusted EPS reference is <strong>${escape(ref)}</strong> per share. '
                        f'After {beat["stock_n"]} earlier beats, the middle half of next-close returns ran '
                        f'from <strong>{lo:+.2f}% to {hi:+.2f}%</strong>.</p>')
        median = Decimal(beat["stock_median_pct"])
        seal_range = (sealed_strip(scenario, training, lo, hi, median)
                      + f'<p class="nd-muted">{lo:+.2f}% · median {median:+.2f}% · {hi:+.2f}%</p>')
        days = (f'<div data-countdown="{escape(scheduled)}" class="nd-countdown" role="group" '
                'aria-label="Time until the seal deadline">'
                + "".join(f'<span><b data-unit="{unit}">—</b><small>{unit}</small></span>'
                          for unit in ("days", "hours", "min")) + '</div>'
                f'<p class="nd-muted"><time datetime="{escape(scheduled)}">{display_time(scheduled)}</time> · seal deadline</p>')
    countdown = """<script>
for(const node of document.querySelectorAll('[data-countdown]')){
  function tick(){
    const minutes=Math.max(0,Math.ceil((Date.parse(node.dataset.countdown)-Date.now())/60000));
    const values={days:Math.floor(minutes/1440),hours:Math.floor(minutes/60)%24,min:minutes%60};
    for(const field of node.querySelectorAll('[data-unit]')){
      const unit=field.dataset.unit;
      field.textContent=String(values[unit]).padStart(unit==='days'?1:2,'0');
    }
    if(!minutes)node.setAttribute('aria-label','Seal deadline passed');
  }
  tick();setInterval(tick,15000);
}
</script>"""
    old_review = """<script>
const oldSections={'#pre-release-captures':'sealed.html#pre-release-captures','#verification-receipts':'proof.html#verification-receipts','#research-checkpoints':'research.html#research-checkpoints','#scenario-evaluation':'research.html#scenario-evaluation'};
if(oldSections[location.hash])location.replace(oldSections[location.hash]);
</script>"""
    envelope = '<div class="nd-envelope" aria-hidden="true"><i>ND</i></div>'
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
    report = night.get("report", {})
    latest = P.load_night(root)
    write_workspaces(root, report, micron_reference=ref if seal else None, festive=festive, night=latest)
    report_state = "Verified night shift" if report else "Historical review bundle"
    report_date = date.fromisoformat(report["cutoff"]) if report else None
    report_label = (f'<time datetime="{report_date.isoformat()}">{report_date:%a %b} {report_date.day}</time>'
                    if report_date else "Earnings archive")
    coverage = (
        tile("Coverage", report.get("verified_exhibits", len(cases)), "verified SEC exhibits" if report else "earnings replays")
        + tile("Changed", report.get("changes", study["eligible_cases"]), "filing changes" if report else "comparable events")
        + tile("Verifier", report.get("verified_claims", len(seal_paths)), "verified claims" if report else "archived seals")
        + '<div class="nd-card nd-status-key"><div class="nd-label">Run states</div>'
          '<div><b>Complete</b> · sources confirmed</div><div><b>Partial</b> · coverage gap named</div>'
          '<div><b>Quiet</b> · no verified changes</div></div>'
    )
    brief = ('<div class="nd-shift-row"><strong>NVDA</strong><span>SEC filing evidence</span>'
             f'<strong>{report["changes"]} verified change</strong>'
             '<a class="nd-stamp" href="sec-night-shift-receipt.json">Run receipt</a></div>' if report
             else '<p>Open the public proof page to inspect the verified night shift.</p>')
    status = (P.night_pill(latest) if latest else
              f'<a class="nd-status" href="proof.html"><span aria-hidden="true">●</span> {report_state}'
              f'<small>{report_label} · Archil</small></a>')
    if latest:
        coverage = P.night_tiles(latest)
    dashboard = (hero("Night Desk · Overnight research", "Tonight<em>.</em>", status)
                 + f'<section class="nd-grid nd-coverage" aria-label="Review coverage">{coverage}</section>'
                 + '<div class="nd-grid nd-two nd-featured">'
                 + card("Sealed before release", "Micron’s range is already <em>sealed.</em>", envelope + seal_summary
                        + '<div class="nd-seal-action">' + days
                        + '<a class="nd-button" href="sealed.html">Open the seal</a></div>')
                 + card("Latest replay · NVDA Q3 FY2027", news, mini
                        + '<a class="nd-outline" href="earnings.html#call">Replay it</a> '
                          f'<a href="compare.html">Compare all {study["eligible_cases"]} events</a>')
                 + '</div>'
                 + (P.night_section(latest).replace('</h2>', '</h2><a href="morning-brief.html">Open Morning brief</a>', 1)
                    if latest else '<section id="morning-brief" class="nd-card nd-brief"><header>'
                    '<h2>What changed overnight</h2><a href="morning-brief.html">Open Morning brief</a></header>'
                    + brief + '</section>')
                 + '<section id="earnings-week"><h2>Earnings week</h2>'
                 + '<a class="nd-advent" href="earnings-week.html"><b>14–18</b><span>December · Earnings week</span></a>'
                 + '</section>')
    illustration = Path(__file__).resolve().parents[1] / "docs/img/hero.png"
    if illustration.is_file():
        copyfile(illustration, root / "night-desk-hero.png")
        page = document("Night Desk", cover_markup(report, latest), "", festive=festive, script=COVER_SCRIPT)
        (root / "hero.html").write_text(page.replace("</style>", COVER_STYLE + "</style>", 1), encoding="utf-8")
        dashboard += '<p><a href="hero.html">About Night Desk</a></p>'
    (root / "review.html").write_text(document("Tonight", dashboard, "review.html", festive=festive, script=countdown + old_review + P.DRAWER), encoding="utf-8")
    sealed_screen = ('<div class="nd-sealed-intro">'
                     + hero("MU · Q1 FY2027 · After the close", "Sealed <em>before</em> Micron reports.",
                            seal_summary + days)
                     + envelope + '</div><div class="nd-seal-chart">'
                     + card("Seal 1 · Historical next-close return", "If Micron beats its own guidance", seal_range)
                     + '</div>' + P.seal_steps() + (P.humanize_times(sealed) if sealed else '<p>No pre-release seals are included in this bundle.</p>'))
    (root / "sealed.html").write_text(document("Sealed before release", sealed_screen, "sealed.html", festive=festive, script=countdown), encoding="utf-8")
    proof_intro = hero("Trust · Proof on Archil", "The machine forgets.<br><em>The disk doesn’t.</em>",
                       "<p>Fresh executions recover archived state and recheck the evidence on the same disk.</p>")
    diagram = ""
    if recovery:
        verified = "Confirmed from Archil" if recovery["confirmed_from_archil"] else "Confirmation pending"
        repeated = "No new publish" if not recovery["repeat_published"] else "Published again"
        diagram = ('<section class="nd-card nd-proof"><div class="nd-label">Two runs, one disk · CI verification</div>'
                   '<div class="nd-proof-flow"><div class="nd-process"><div><small>RUN 1 · recovery</small>'
                   f'<strong>{recovery["recovered_claims"]} recovered claims</strong></div>'
                   f'<div><small>RUN 2 · repeat</small><strong>{repeated}</strong></div></div>'
                   '<div class="nd-disk"><span>/mnt/archil</span></div>'
                   f'<div class="nd-verified"><small>ARCHIVED STATE</small><strong>{verified}</strong>'
                   '<a class="nd-stamp" href="publication-recovery-receipt.json">Open recovery receipt</a>'
                   '</div></div></section>')
    benchmark = read(root, "archil-replay-benchmark.json", {})
    checkpoint_path = Path(__file__).resolve().parents[1] / "docs/evidence/archil-checkpoint-forks.json"
    checkpoint = {}
    if checkpoint_path.is_file():
        checkpoint = json.loads(checkpoint_path.read_bytes())
        copyfile(checkpoint_path, root / checkpoint_path.name)
    visibility = read(root, "brief-reader-visibility.json", {})
    incremental = read(root, "archil-incremental-replay.json", {})
    micron_path = Path(__file__).resolve().parents[1] / "docs/evidence/micron-scenario-forks.json"
    micron_forks = ""
    if micron_path.is_file() and seal:
        micron_forks = micron_fork_comparison(json.loads(micron_path.read_bytes()))
        copyfile(micron_path, root / micron_path.name)
    proof_body = (proof_intro + micron_forks + experiment(recovery, benchmark, checkpoint, visibility, incremental) + diagram + P.without_with() + '<div class="nd-grid nd-two">'
                  + card("Durable workspace", P.treat("cookies", 56) + " What the disk keeps",
                         '<ul><li>Earlier filings for paragraph-level diffs</li><li>Dated research snapshots</li>'
                         '<li>Pre-release seals and their archived inputs</li></ul>')
                  + card("The tamper test", "Change one character and the claim is dropped.",
                         '<p>The verifier checks the archived bytes before accepting the claim.</p>'
                         '<a class="nd-stamp" href="bundle-manifest.json">Bundle hashes</a>')
                  + '</div>' + proof + '<p><a href="research.html#research-checkpoints">Research checkpoints</a></p>')
    (root / "proof.html").write_text(document("Proof on Archil", proof_body, "proof.html", festive=festive), encoding="utf-8")
    listing = []
    for case in reversed(cases):
        path = Path(case["replay"])
        data = read(root, case["replay"], [])[-1]
        link = "earnings.html#before" if path.parent == Path(".") else path.with_name("index.html").as_posix()
        listing.append(f'<li><a href="{escape(link)}">{escape(data["ticker"])} · {escape(data["quarter"])}</a></li>')
    catalog = (hero("Research · " + f"{len(cases)} replays", "Earnings <em>replays</em>",
                    "<p>Every quarter replayed as of its cutoff: what was known, what was published, how the stock closed.</p>")
               + P.replay_strips(root, cases, study)
               + f'<details class="nd-card"><summary>All replays as a list</summary><ul>{"".join(listing)}</ul></details>')
    (root / "replays.html").write_text(document("Earnings replays", catalog, "replays.html", festive=festive), encoding="utf-8")
    write_timeline(root, replay, festive=festive)
    restyle_comparison(root, study, festive=festive)
    (root / "agent.html").write_text(document("Ask your agent", P.agent_page(latest), "agent.html", festive=festive), encoding="utf-8")


def write_timeline(root, replay, *, festive):
    stages = (("before", "index.html", "Before the release"), ("release", "release.html", "Results published"),
              ("close", "market.html", "Next session closed"), ("call", "call.html", "Call review"))
    tabs, panels, maths = [], [], []
    original_style = ""
    for (key, filename, label), stage in zip(stages, replay, strict=True):
        page = (root / filename).read_text(encoding="utf-8")
        original_style = page.split("<style>", 1)[1].split("</style>", 1)[0]
        article = page[page.index("<article><h2>"):page.rindex("</article>") + len("</article>")]
        when = escape(stage["as_of"])
        article = article.replace(f'>{when}</time>', f'>{display_time(stage["as_of"])}</time>', 1)
        article = article.replace('<table id="observations"', '<details data-evidence><summary>Evidence and sources</summary><table id="observations"', 1)
        article = article.replace('</tbody></table>\n<footer>', '</tbody></table></details>\n<footer>', 1)
        if '<section id="return-method"' in article:
            article = article.replace('<section id="return-method" aria-labelledby="return-method-title"><h2 id="return-method-title">Return calculation</h2>',
                                      '<details id="return-method"><summary>Show the math</summary>', 1)
            article = article.replace('percentage points.</p></section>', 'percentage points.</p></details>', 1)
        article = P.humanize_times(P.abstention_card(article))
        if key in ("close", "call"):
            article = replay_highlight(stage) + article
        if key == "call":
            article = article.replace('<div class="nd-grid">', P.call_compare(stage) + '<div class="nd-grid">', 1)
            notes = P.analyst_notes(stage)
            if notes and '<section class="research">' in article:
                start = article.index('<section class="research">')
                end = article.index("</section>", start) + len("</section>")
                article = article[:start] + notes + article[end:]
        if key == "close":
            math = P.math_template(stage)
            if math:
                maths.append(math)
        facts = stage["observations"]
        stage_metrics = stage["metrics"]
        preview = {
            "before": lambda: f'Consensus EPS {facts["study_eps_reference"]["value"]}',
            "release": lambda: f'Revenue ${facts["revenue"]["value"]}B · EPS {facts["adjusted_eps"]["value"]}',
            "close": lambda: f'NVDA {Decimal(stage_metrics["close_to_close_return_pct"]):+.2f}%',
            "call": lambda: "Call evidence and analyst notes",
        }[key]()
        tabs.append(f'<a href="#{key}" data-stage="{key}"><span class="nd-stop" aria-hidden="true"></span>'
                    f'<small><time datetime="{when}">{display_time(stage["as_of"])}</time></small>'
                    f'{label}<span class="nd-stop-preview" hidden>{escape(preview)}</span></a>')
        panels.append((key, article))
    templates = "".join(f'<template id="nd-stage-{key}">{panel}</template>' for key, panel in panels)
    timeline = ('<section class="nd-card nd-time-machine"><div class="nd-label">Time machine · What Night Desk knew, and when</div>'
                f'<nav class="nd-stepper" aria-label="Replay stages">{"".join(tabs)}</nav></section>')
    anchors = "".join(f'<span id="{key}" hidden></span>' for key, _ in panels)
    links = ('<div class="nd-hero-actions"><a class="nd-button" href="input.json" download>Export case input</a> '
             '<a class="nd-outline" href="proof.html#verification-receipts">Verify the evidence</a>'
             + (' <button type="button" class="nd-outline" data-drawer-template="nd-math" data-drawer-title="Show the math">Show the math</button>' if maths else '')
             + '</div>')
    content = (hero("Featured replay · NVIDIA", "Q3 FY2027, <em>replayed.</em>", links) + timeline
               + f'{anchors}<div class="nd-replay-view" id="nd-stage">{panels[0][1]}</div>{templates}'
               + '<p><a class="nd-stamp" href="proof.html">Proof on Archil</a></p>' + "".join(maths))
    script = """<script>
const stage=document.getElementById('nd-stage'), tabs=[...document.querySelectorAll('[data-stage]')];
const stageFiles={ 'index.html':'before','release.html':'release','market.html':'close','call.html':'call' };
function showStage(){
  const key=location.hash.slice(1), active=tabs.find(tab=>tab.dataset.stage===key);
  if(!active&&key)return;
  const selected=active||tabs[0], content=document.getElementById('nd-stage-'+selected.dataset.stage);
  stage.replaceChildren(content.content.cloneNode(true));
  for(const link of stage.querySelectorAll('a.next'))if(stageFiles[link.getAttribute('href')])link.href='#'+stageFiles[link.getAttribute('href')];
  for(const [index, tab] of tabs.entries()){
    if(tab===selected)tab.setAttribute('aria-current','step');else tab.removeAttribute('aria-current');
    tab.querySelector('.nd-stop-preview').hidden=index>tabs.indexOf(selected);
  }
}
document.addEventListener('click',event=>{
  const link=event.target.closest('a');
  if(!link||!stage.contains(link)&&!link.closest('main'))return;
  const href=link.getAttribute('href')||'';
  if(href.startsWith('#obs-')||href==='#observations'){
    const drawer=stage.querySelector('[data-evidence]');if(drawer)drawer.open=true;
  }
  if(href==='#return-method'){
    const math=stage.querySelector('details#return-method');if(math)math.open=true;
  }
});
addEventListener('hashchange',showStage);showStage();
</script>"""
    page = document("NVIDIA earnings replay", content, "replays.html", festive=festive, script=script + P.DRAWER)
    (root / "earnings.html").write_text(page.replace("<style>", f"<style>{original_style}", 1), encoding="utf-8")


def replay_highlight(stage):
    obs = stage["observations"]
    metrics = stage["metrics"]
    revenue = Decimal(obs["revenue"]["value"])
    midpoint = Decimal(obs["revenue_guidance"]["value"])
    width = Decimal(obs["guidance_band_pct"]["value"]) / 100
    lower, upper = midpoint * (1 - width), midpoint * (1 + width)
    stock = Decimal(metrics["close_to_close_return_pct"])
    relative = Decimal(metrics["return_vs_benchmark_pp"])
    eps = Decimal(obs["adjusted_eps"]["value"])
    expected = Decimal(obs["study_eps_reference"]["value"])
    movement = "fell" if stock < 0 else "rose" if stock > 0 else "was flat"
    excess = revenue - upper
    language = f'{movement} {abs(stock):.2f}%' if stock else movement
    headline = (f'Revenue exceeded the top of guidance by <mark>${excess:.2f}B</mark>. '
                f'The stock <em>{language}</em> by the next regular close.')
    return ('<section class="nd-card nd-light nd-replay-headline"><div class="nd-label">Results and next close</div>'
            f'<h2>{headline}</h2><a class="nd-stamp" href="#obs-revenue">Reported revenue</a> '
            '<a class="nd-stamp" href="#obs-revenue_guidance">Prior outlook</a> '
            '<a class="nd-stamp" href="#obs-after_close">Market close</a></section>'
            '<div class="nd-grid">'
            + tile("Revenue vs. guidance", f"${revenue:.1f}B", f"Guidance ${lower:.2f}B to ${upper:.2f}B"
                   + range_track(lower, upper, revenue, f"Guidance {lower:.2f} to {upper:.2f} billion dollars, actual {revenue:.1f} billion dollars"))
            + tile("Adjusted EPS", f"${eps:.2f}", f"Newsquawk reference ${expected:.2f}" + range_track(expected, expected + (eps-expected)/2, eps, f"Reference {expected:.2f}; actual {eps:.2f}"))
            + tile("Next regular close", f"{stock:+.2f}%", f"{relative:+.2f} pp versus the Nasdaq Composite")
            + '</div>')


def restyle_comparison(root, study, *, festive):
    path = root / "compare.html"
    source = path.read_text(encoding="utf-8")
    head = "</head><body><main>"
    if head not in source:
        return
    folds = study.get("folds", [])
    beats = [fold for fold in folds if fold["realized_scenario"] == "beat" and fold["observed_stock_return_pct"] is not None]
    fell = [Decimal(fold["observed_stock_return_pct"]) for fold in beats if Decimal(fold["observed_stock_return_pct"]) < 0]
    rose = [Decimal(fold["observed_stock_return_pct"]) for fold in beats if Decimal(fold["observed_stock_return_pct"]) > 0]
    other = [fold for fold in folds if fold["realized_scenario"] == "meet_or_miss"]
    other_fell = sum(Decimal(fold["observed_stock_return_pct"]) < 0 for fold in other
                     if fold["observed_stock_return_pct"] is not None)
    issuers = ", ".join(sorted({fold["ticker"] for fold in folds}))
    down_label = f"Median decline among them {median(fell):+.2f}%" if fell else "No declines"
    up_label = f"Largest next-close gain {max(rose):+.2f}%" if rose else "No gains"
    overview = (hero(f"{study['eligible_cases']} earnings events · {issuers}", "A beat is not <em>a rally.</em>",
                     "<p>Each dot shows the EPS surprise against a pre-release reference and the return by the next regular close.</p>")
                + '<div class="nd-grid nd-event-stats">'
                + tile("Beat, then fell", f'{len(fell)} <small>of {len(beats)} beats</small>', down_label)
                + tile("Beat, then rose", f'{len(rose)} <small>of {len(beats)}</small>', up_label)
                + tile("Met or missed", f'{len(other)} <small>· {other_fell} fell</small>', "Eligible events")
                + '</div>')
    festive_class = ' class="nd-festive"' if festive else ""
    garland = festive_decoration(festive)
    wrapper = f'<style>{STYLE}</style></head><body class="nd-review"><div{festive_class}>{garland}'
    wrapper += sidebar("compare.html") + f'<main id="nd-main" tabindex="-1">{overview}'
    source = source.replace(head + '<small>NIGHT DESK</small><h1>Compare earnings replays</h1>', wrapper, 1)
    source = source.replace('<table id="event-comparison">', '<details class="nd-card nd-table-fold"><summary>All events as a table</summary><table id="event-comparison">', 1)
    if '<details class="nd-card nd-table-fold">' in source:
        start = source.index('<details class="nd-card nd-table-fold">')
        end = source.index('</table>', start) + len('</table>')
        source = source[:end] + '</details>' + source[end:]
    path.write_text(source.replace('</body>', '</div></body>', 1), encoding="utf-8")
