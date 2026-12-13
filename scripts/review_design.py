"""Build the public dashboard from the verified review inputs."""
import json
from datetime import date
from decimal import Decimal
from html import escape
from pathlib import Path
from shutil import copyfile
from statistics import median

from nightdesk.return_study import scenario_bucket
from nightdesk.public_observations import replay_observations
from nightdesk.micron_forks import RECEIPT_FILE, RECOVERY_FILE, SEAL_FILE, verify_fork_receipt
from scripts.review_ask import write_ask_page
from scripts.review_nightly import FRESHNESS_SCRIPT, nightly_status
from scripts.review_micron import EXPLORER_SCRIPT, micron_lab, micron_outcome
from scripts.review_archil_experiment import experiment, incremental_sweep, micron_fork_comparison, micron_recovery
from scripts.review_workspaces import SCRIPT as WATCH_SCRIPT, STYLE as WATCH_STYLE, CALENDAR, calendar_events, load_calendar, personal_desk, watch_controls, write_workspaces
from scripts.review_cover import STYLE as COVER_STYLE, SCRIPT as COVER_SCRIPT, cover_markup
from nightdesk.review_theme import DISPLAY_SCRIPT, STYLE, display_time, document, festive_decoration, sidebar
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
    nvidia_featured = bool(len(replay) == 4 and replay[0].get("ticker") == "NVDA"
                           and replay[0].get("quarter") == "Q3 FY2027")
    seal_paths = sorted(root.glob("*-pre-release-seal.json"))
    seal = next((read(root, path.name, {}) for path in seal_paths if path.name == "micron-any-beat-pre-release-seal.json"), {})
    night = read(root, "sec-night-shift-receipt.json", {})
    recovery = read(root, "publication-recovery-receipt.json", {})
    micron_released = any((root / SEAL_FILE.replace("-seal.json", suffix)).is_file()
                          for suffix in ("-release-receipt.json", "-market-receipt.json"))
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
    if micron_released:
        days = ""
    countdown = """<script>
for(const node of document.querySelectorAll('[data-countdown]')){
  const timer=setInterval(tick,15000);
  function tick(){
    const minutes=Math.max(0,Math.ceil((Date.parse(node.dataset.countdown)-Date.now())/60000));
    const values={days:Math.floor(minutes/1440),hours:Math.floor(minutes/60)%24,min:minutes%60};
    for(const field of node.querySelectorAll('[data-unit]')){
      const unit=field.dataset.unit;
      field.textContent=String(values[unit]).padStart(unit==='days'?1:2,'0');
    }
    if(!minutes){
      clearInterval(timer);
      node.setAttribute('aria-label','Seal deadline passed');
      node.textContent='Seal deadline passed';
    }
  }
  tick();
}
</script>"""
    old_review = """<script>
const oldSections={'#pre-release-captures':'sealed.html#pre-release-captures','#verification-receipts':'proof.html#verification-receipts','#research-checkpoints':'research.html#research-checkpoints','#scenario-evaluation':'research.html#scenario-evaluation'};
if(oldSections[location.hash])location.replace(oldSections[location.hash]);
</script>"""
    envelope = '<div class="nd-envelope" aria-hidden="true"><i>ND</i></div>'
    featured = card("Earnings archive", "Choose a replay", '<a href="replays.html">Browse verified replays</a>')
    if nvidia_featured:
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
                        f'<a href="compare.html">Compare all {study["eligible_cases"]} events</a>')
    report = night.get("report", {})
    latest = P.load_night(root)
    nightly_state = read(root, "nightly-state.json", {})
    nightly = nightly_status(nightly_state)
    observations_feed = replay_observations(root)
    (root / "replay-observations.json").write_text(json.dumps(observations_feed, indent=2) + "\n", encoding="utf-8")
    candidate = root / "earnings-calendar.json"
    calendar_feed = load_calendar(candidate if candidate.is_file() else CALENDAR)
    events = calendar_events(calendar_feed)
    write_workspaces(root, report, calendar_feed=calendar_feed, micron_reference=ref if seal else None, festive=festive,
                     nightly=nightly, observations_feed=observations_feed, nightly_state=nightly_state, night=latest)
    report_state = "Verified snapshot" if report else "Historical review bundle"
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
    brief = ('<div class="nd-shift-row"><strong>Batch total</strong><span>SEC filing evidence</span>'
             f'<strong>{report["changes"]} verified filing changes</strong>'
             '<a class="nd-stamp" href="sec-night-shift-receipt.json">Run receipt</a></div>' if report
             else '<p>Open the public proof page to inspect the verified night shift.</p>')
    status = (P.night_pill(latest) if latest and not nightly else
              f'<a class="nd-status" href="proof.html"><span aria-hidden="true">●</span> {report_state}'
              f'<small>{report_label} · Archil</small></a>')
    if latest and not nightly:
        coverage = P.night_tiles(latest)
    dashboard = (hero("Night Desk · Overnight research", "Tonight<em>.</em>", status)
                 + '<div class="nd-workspace" id="your-desk">' + personal_desk(events, heading="Your desk", nightly_state=nightly_state)
                 + watch_controls(filterable=False) + '</div>' + nightly
                 + '<p><a class="nd-outline" href="ask.html">Ask Night Desk</a></p>'
                 + f'<section class="nd-grid nd-coverage" aria-label="Review coverage">{coverage}</section>'
                 + '<div class="nd-grid nd-two nd-featured">'
                 + card("Sealed before release", "Micron’s range is already <em>sealed.</em>", envelope + seal_summary
                        + '<div class="nd-seal-action">' + days
                        + '<a class="nd-button" href="sealed.html">Open the seal</a></div>')
                 + featured
                 + '</div>'
                 + (P.night_section(latest).replace('</h2>', '</h2><a href="morning-brief.html">Open Morning brief</a>', 1)
                    if latest and not nightly else '<section id="morning-brief" class="nd-card nd-brief"><header>'
                    '<h2>What changed overnight</h2><a href="morning-brief.html">Open Morning brief</a></header>'
                    + brief + '</section>')
                 + '<section id="earnings-week"><h2>Earnings week</h2>'
                 + '<a class="nd-advent" href="earnings-week.html"><b>14–18</b><span>December · Earnings week</span></a>'
                 + '</section>')
    illustration = Path(__file__).resolve().parents[1] / "docs/img/hero.png"
    if illustration.is_file():
        copyfile(illustration, root / "night-desk-hero.png")
        page = document("Night Desk", cover_markup(report, latest, nightly_run=nightly_state.get("latest_run"), featured_replay=nvidia_featured), "", festive=festive, script=COVER_SCRIPT)
        (root / "hero.html").write_text(page.replace("</style>", COVER_STYLE + "</style>", 1), encoding="utf-8")
        dashboard += '<p><a href="hero.html">About Night Desk</a></p>'
    tonight = document("Tonight", dashboard, "review.html", festive=festive, script=countdown + old_review + WATCH_SCRIPT + P.DRAWER + FRESHNESS_SCRIPT)
    (root / "review.html").write_text(tonight.replace("</style>", WATCH_STYLE + "</style>", 1), encoding="utf-8")
    micron_path = Path(__file__).resolve().parents[1] / "docs/evidence" / RECEIPT_FILE
    micron_receipt = None
    if micron_path.is_file() and seal:
        micron_receipt = json.loads(micron_path.read_bytes())
        verify_fork_receipt(micron_receipt, (root / SEAL_FILE).read_bytes())
        copyfile(micron_path, root / RECEIPT_FILE)
    sealed_screen = ('<div class="nd-sealed-intro">'
                     + hero("MU · Q1 FY2027 · After the close",
                            "Micron’s <em>sealed</em> scenario." if micron_released else "Sealed <em>before</em> Micron reports.",
                            seal_summary + days)
                     + envelope + '</div>' + (micron_outcome(root, SEAL_FILE) if seal else '') + (micron_lab(micron_receipt) if micron_receipt else '') + '<div class="nd-seal-chart">'
                     + card("Seal 1 · Historical next-close return", "If Micron beats its own guidance", seal_range)
                     + '</div>' + P.seal_steps() + (P.humanize_times(sealed) if sealed else '<p>No pre-release seals are included in this bundle.</p>'))
    (root / "sealed.html").write_text(document("Sealed before release", sealed_screen, "sealed.html", festive=festive, script=countdown + EXPLORER_SCRIPT), encoding="utf-8")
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
    checkpoint_path = Path(__file__).resolve().parents[1] / "docs/evidence/archil-checkpoint-forks.json"
    checkpoint = {}
    if checkpoint_path.is_file():
        checkpoint = json.loads(checkpoint_path.read_bytes())
        copyfile(checkpoint_path, root / checkpoint_path.name)
    for name in ("brief-reader-visibility.json", "archil-incremental-replay.json", "archil-replay-benchmark.json"):
        archived = Path(__file__).resolve().parents[1] / "docs" / "evidence" / name
        if not (root / name).is_file() and archived.is_file():
            copyfile(archived, root / name)
    benchmark = read(root, "archil-replay-benchmark.json", {})
    visibility = read(root, "brief-reader-visibility.json", {})
    incremental = read(root, "archil-incremental-replay.json", {})
    micron_forks = micron_fork_comparison(micron_receipt) if micron_receipt else ""
    recovery_path = micron_path.with_name(RECOVERY_FILE)
    if recovery_path.is_file() and seal:
        recovery_receipt = json.loads(recovery_path.read_bytes())
        verify_fork_receipt(recovery_receipt, (root / SEAL_FILE).read_bytes())
        micron_forks += micron_recovery(recovery_receipt)
        copyfile(recovery_path, root / RECOVERY_FILE)
    sweep_path = micron_path.with_name("archil-incremental-sweep.json")
    sweep = ""
    if sweep_path.is_file():
        from scripts.replay_bundle import verify_incremental_sweep

        sweep_receipt = json.loads(sweep_path.read_bytes())
        verify_incremental_sweep(sweep_receipt)
        if sweep_receipt["backend"] != "archil":
            raise ValueError("Proof requires an Archil workload sweep")
        sweep = incremental_sweep(sweep_receipt)
        copyfile(sweep_path, root / sweep_path.name)
    checkpoints_link = (
        '<p><a href="research.html#research-checkpoints">Research checkpoints</a></p>'
        if 'id="research-checkpoints"' in (root / "research.html").read_text(encoding="utf-8") else ""
    )
    proof_body = (proof_intro + micron_forks + experiment(recovery, benchmark, checkpoint, visibility, incremental) + sweep + diagram + P.without_with() + '<div class="nd-grid nd-two">'
                  + card("Durable workspace", P.treat("cookies", 56) + " What the disk keeps",
                         '<ul><li>Earlier filings for paragraph-level diffs</li><li>Dated research snapshots</li>'
                         '<li>Pre-release seals and their archived inputs</li></ul>')
                  + card("The tamper test", "Change one character and the claim is dropped.",
                         '<p>The verifier checks the archived bytes before accepting the claim.</p>'
                         '<a class="nd-stamp" href="bundle-manifest.json">Bundle hashes</a>')
                  + '</div>' + proof + checkpoints_link)
    (root / "proof.html").write_text(document("Proof on Archil", proof_body, "proof.html", festive=festive), encoding="utf-8")
    listing = []
    for case in reversed(cases):
        path = Path(case["replay"])
        data = read(root, case["replay"], [])[-1]
        link = "earnings.html#before" if path.parent == Path(".") and nvidia_featured else path.with_name("index.html").as_posix()
        listing.append(f'<li><a href="{escape(link)}">{escape(data["ticker"])} · {escape(data["quarter"])}</a></li>')
    catalog = (hero("Research · " + f"{len(cases)} replays", "Earnings <em>replays</em>",
                    "<p>Every quarter replayed as of its cutoff: what was known, what was published, how the stock closed.</p>")
               + P.replay_strips(root, cases, study, featured_replay=nvidia_featured)
               + f'<details class="nd-card"><summary>All replays as a list</summary><ul>{"".join(listing)}</ul></details>')
    (root / "replays.html").write_text(document("Earnings replays", catalog, "replays.html", festive=festive), encoding="utf-8")
    write_ask_page(root, events=events, nightly_state=nightly_state,
                   micron_receipt=micron_receipt, festive=festive, featured_replay=nvidia_featured)
    if nvidia_featured:
        write_timeline(root, replay, festive=festive)
    else:
        content = ('<section class="nd-card" id="before"><h1>Earnings replay</h1>'
                   '<p>The curated NVIDIA case is unavailable in this bundle.</p>'
                   '<a href="replays.html">Browse the available replays</a></section>')
        (root / "earnings.html").write_text(document("Earnings replay", content, "replays.html", festive=festive),
                                            encoding="utf-8")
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
        known, pending = {
            "before": ("The prior outlook and pre-release EPS reference were available.",
                       "The reported EPS, revenue, next close and call review were still ahead."),
            "release": ("The issuer published EPS and revenue. Compare them with the prior outlook and reference.",
                        "The next regular close and subsequent call review were still ahead."),
            "close": ("The first regular closing prices after the release were available.",
                      "The archived call review was still ahead."),
            "call": ("The archived call review adds management comments to the release and market evidence.",
                     "The replay ends at this cutoff without establishing what caused the stock move."),
        }[key]
        article = (f'<section class="nd-card nd-stage-context"><h2 tabindex="-1" data-stage-heading>{label}</h2>'
                   f'<p><strong>Available at this cutoff.</strong> {known}</p>'
                   f'<p><strong>Limits at this cutoff.</strong> {pending}</p></section>' + article)
        tabs.append(f'<a href="#{key}" data-stage="{key}"><span class="nd-stop" aria-hidden="true"></span>'
                    f'<small><time datetime="{when}">{display_time(stage["as_of"])}</time></small>'
                    f'{label}<span class="nd-stop-preview" hidden>{escape(preview)}</span></a>')
        panels.append((key, article))
    templates = "".join(f'<template id="nd-stage-{key}">{panel}</template>' for key, panel in panels)
    timeline = ('<section class="nd-card nd-time-machine"><div class="nd-label">Time machine · What Night Desk knew, and when</div>'
                f'<nav class="nd-stepper" aria-label="Replay stages">{"".join(tabs)}</nav>'
                '<nav aria-label="Previous and next replay stages" data-stage-controls hidden>'
                '<a class="nd-outline" data-stage-previous>Previous stage</a> '
                '<a class="nd-outline" data-stage-next>Next stage</a></nav></section>')
    practice = (
        '<section id="nd-practice" class="nd-card" hidden><h2>Replay practice</h2>'
        '<p>Write a hypothesis using the evidence available at this stage. '
        'This archived case is preloaded for practice.</p>'
        '<label for="nd-hypothesis">Your hypothesis for this stage</label>'
        '<textarea id="nd-hypothesis" rows="3" maxlength="2000"></textarea>'
        '<p><button type="button" data-practice-save>Save hypothesis</button> '
        '<button type="button" data-practice-reveal>Reveal next stage</button> '
        '<a href="earnings.html#before">Exit practice</a></p>'
        '<p role="status" data-practice-status></p></section>'
    )
    anchors = "".join(f'<span id="{key}" hidden></span>' for key, _ in panels)
    links = ('<div class="nd-hero-actions"><a class="nd-button" href="input.json" data-hide-in-practice download>Export case input</a> '
             '<a class="nd-outline" href="proof.html#verification-receipts">Verify the evidence</a>'
             + (' <button type="button" class="nd-outline" data-drawer-template="nd-math" data-replay-math data-drawer-title="Show the math">Show the math</button>' if maths else '')
             + ' <a class="nd-outline" href="earnings.html?practice=1#before" data-hide-in-practice>Practice this replay</a></div>')
    content = (hero("Featured replay · NVIDIA", "Q3 FY2027, <em>replayed.</em>", links) + practice + timeline
               + f'{anchors}<div class="nd-replay-view" id="nd-stage">{panels[0][1]}</div>{templates}'
               + '<p><a class="nd-stamp" href="proof.html">Proof on Archil</a></p>' + "".join(maths))
    script = """<script>
const stage=document.getElementById('nd-stage'), tabs=[...document.querySelectorAll('[data-stage]')];
const stageFiles={ 'index.html':'before','release.html':'release','market.html':'close','call.html':'call' };
const practice=new URL(location.href).searchParams.get('practice')==='1';
const exercise=document.getElementById('nd-practice');
const hypothesis=exercise.querySelector('textarea');
const practiceStatus=exercise.querySelector('[data-practice-status]');
const reveal=exercise.querySelector('[data-practice-reveal]');
const controls=document.querySelector('[data-stage-controls]');
const previous=controls.querySelector('[data-stage-previous]');
const next=controls.querySelector('[data-stage-next]');
let focusStage=false;
function moveTo(index){
  const tab=tabs[index];
  if(!tab||tab.hidden)return;
  focusStage=true;
  location.hash=tab.dataset.stage;
}
controls.addEventListener('click', event=>{
  const link=event.target.closest('a');
  if(!link||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey)return;
  event.preventDefault();
  moveTo(selectedIndex+(link===previous?-1:1));
});
tabs[0].closest('nav').addEventListener('keydown',event=>{
  const activeIndex=tabs.indexOf(event.target);
  if(activeIndex<0)return;
  const offsets={ArrowLeft:-1,ArrowRight:1};
  if(!Object.hasOwn(offsets,event.key))return;
  const tab=tabs[activeIndex+offsets[event.key]];
  if(tab&&!tab.hidden){
    event.preventDefault();
    tab.focus();
  }
});
const practiceNotes=new Map();
let unlocked=0;
let selectedIndex=0;
function noteKey(){return 'night-desk.replay-practice.nvda-fy27q3.'+tabs[selectedIndex].dataset.stage;}
function loadNote(){
  const key=noteKey();
  try{return practiceNotes.get(key)??localStorage.getItem(key)??'';}
  catch{return practiceNotes.get(key)??'';}
}
function saveNote(){
  const key=noteKey();
  const note=hypothesis.value.trim();
  if(!note){practiceStatus.textContent='Enter a hypothesis before saving.';hypothesis.focus();return false;}
  practiceNotes.set(key,note);
  try{localStorage.setItem(key,note);practiceStatus.textContent='Hypothesis saved on this device.';}
  catch{practiceStatus.textContent='Hypothesis saved for this page only.';}
  return true;
}
if(practice){
  exercise.hidden=false;
  for(const link of document.querySelectorAll('[data-hide-in-practice]'))link.hidden=true;
  exercise.querySelector('[data-practice-save]').addEventListener('click',saveNote);
  reveal.addEventListener('click',()=>{
    if(!saveNote())return;
    unlocked=Math.max(unlocked, selectedIndex+1);
    location.hash=tabs[selectedIndex+1].dataset.stage;
    tabs[selectedIndex+1].hidden=false;
    tabs[selectedIndex+1].focus();
  });
}
function showStage(){
  const key=location.hash.slice(1), active=tabs.find(tab=>tab.dataset.stage===key);
  if(!active&&key&&!practice)return;
  let selected=active||tabs[0];
  if(practice&&tabs.indexOf(selected)>unlocked){
    selected=tabs[unlocked];
    history.replaceState(history.state,'','#'+selected.dataset.stage);
  }
  selectedIndex=tabs.indexOf(selected);
  const mathButton=document.querySelector('[data-replay-math]');
  if(mathButton)mathButton.hidden=practice&&selectedIndex<2;
  const content=document.getElementById('nd-stage-'+selected.dataset.stage);
  stage.replaceChildren(content.content.cloneNode(true));
  for(const link of stage.querySelectorAll('a.next'))if(stageFiles[link.getAttribute('href')])link.href='#'+stageFiles[link.getAttribute('href')];
  for(const [index, tab] of tabs.entries()){
    if(tab===selected)tab.setAttribute('aria-current','step');else tab.removeAttribute('aria-current');
    tab.hidden=practice&&index>unlocked;
    tab.querySelector('.nd-stop-preview').hidden=index>selectedIndex;
  }
  controls.hidden=false;
  for(const [link, index] of [[previous, selectedIndex-1],[next, selectedIndex+1]]){
    const target=tabs[index];
    link.hidden=!target||target.hidden;
    if(!link.hidden)link.href=target.hash;
  }
  if(focusStage){
    stage.querySelector('[data-stage-heading]').focus();
    focusStage=false;
  }
  if(practice){
    for(const link of stage.querySelectorAll('a.next')){
      const destination=tabs.findIndex(tab=>tab.hash===link.hash);
      if(destination>unlocked)link.hidden=true;
    }
    hypothesis.value=loadNote();
    reveal.hidden=selectedIndex===tabs.length-1;
    practiceStatus.textContent=selectedIndex===tabs.length-1?'Final stage revealed.':'';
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
    (root / "earnings.html").write_text(page.replace("<style>", f"<style>{original_style} [hidden]{{display:none!important}} #nd-hypothesis{{display:block;width:100%;box-sizing:border-box;margin:.5rem 0}}", 1), encoding="utf-8")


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
                + '<div class="nd-grid nd-event-stats" data-filtered-summary>'
                + tile("Beat, then fell", f'{len(fell)} <small>of {len(beats)} beats</small>', down_label)
                + tile("Beat, then rose", f'{len(rose)} <small>of {len(beats)}</small>', up_label)
                + tile("Met or missed", f'{len(other)} <small>· {other_fell} fell</small>', "Eligible events")
                + '</div><p class="nd-muted" data-summary-scope>Full archived study</p>')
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
    path.write_text(source.replace('</body>', '</div>' + DISPLAY_SCRIPT + '</body>', 1), encoding="utf-8")
