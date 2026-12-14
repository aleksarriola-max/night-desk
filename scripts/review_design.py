"""Build the public dashboard from the verified review inputs."""
import json
from decimal import Decimal
from hashlib import sha256
from html import escape
from pathlib import Path
from shutil import copyfile

from nightdesk.return_study import scenario_bucket
from nightdesk.public_observations import replay_observations
from nightdesk.micron_forks import RECEIPT_FILE, RECOVERY_FILE, SEAL_FILE, verify_fork_receipt
from scripts.review_ask import write_ask_page
from scripts.review_nightly import nightly_status, scheduled_publication_proof
from scripts.review_micron import EXPLORER_SCRIPT, micron_lab, micron_outcome
from scripts.review_archil_experiment import (
    experiment, incremental_sweep, incremental_sweep_repeat, micron_fork_comparison, micron_recovery,
    first_reader_receipt_source, reader_visibility_repeat, receipt_run, scheduled_night_evidence,
)
from scripts.review_workspaces import CALENDAR, calendar_events, load_calendar, write_workspaces
from scripts.review_compare import write_comparison_review
from scripts.review_components import card, hero, range_track
from scripts.review_timeline import write_timeline
from scripts.review_tonight import write_tonight
from scripts.review_cover import STYLE as COVER_STYLE, SCRIPT as COVER_SCRIPT, cover_markup
from nightdesk.review_theme import STYLE as THEME_STYLE, display_time, document
from scripts import review_polish as P


def read(root, name, default):
    path = root / name
    return json.loads(path.read_bytes()) if path.is_file() else default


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
    envelope = '<div class="nd-envelope" aria-hidden="true"><i>ND</i></div>'
    report = night.get("report", {})
    latest = P.load_night(root)
    nightly_state = read(root, "nightly-state.json", {})
    nightly = nightly_status(nightly_state)
    observations_feed = replay_observations(root)
    (root / "replay-observations.json").write_text(json.dumps(observations_feed, indent=2) + "\n", encoding="utf-8", newline="\n")
    candidate = root / "earnings-calendar.json"
    calendar_feed = load_calendar(candidate if candidate.is_file() else CALENDAR)
    events = calendar_events(calendar_feed)
    illustration = Path(__file__).resolve().parents[1] / "docs/img/hero.png"
    write_tonight(root, report=report, latest=latest, nightly=nightly, nightly_state=nightly_state,
                  calendar_feed=calendar_feed, observations_feed=observations_feed, replay=replay if nvidia_featured else (),
                  cases=cases, eligible_cases=study["eligible_cases"], seal_count=len(seal_paths),
                  has_seal=bool(seal), seal_summary=seal_summary, days=days, countdown=countdown,
                  festive=festive, has_cover=illustration.is_file())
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
                     + envelope + '</div>' + (micron_outcome(root, SEAL_FILE) if seal else '') + (micron_lab(micron_receipt, seal) if micron_receipt else '') + '<div class="nd-seal-chart">'
                     + card("Seal 1 · Historical next-close return", "If Micron beats its own guidance", seal_range)
                     + '</div>' + (P.seal_steps() if seal else '') + (P.humanize_times(sealed) if sealed else '<p>No pre-release seals are included in this bundle.</p>'))
    (root / "sealed.html").write_text(document("Sealed before release", sealed_screen, "sealed.html", festive=festive, script=countdown + EXPLORER_SCRIPT), encoding="utf-8", newline="\n")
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
    write_workspaces(root, report, calendar_feed=calendar_feed, micron_reference=ref if seal else None,
                     micron_deadline=scheduled if seal else None, festive=festive,
                     nightly=nightly, observations_feed=observations_feed, nightly_state=nightly_state, night=latest)
    repeat_path = Path(__file__).resolve().parents[1] / "docs/evidence/brief-reader-visibility-repeat.json"
    visibility_repeat = ""
    if repeat_path.is_file():
        from scripts.replay_bundle import verify_reader_visibility

        document_bytes = repeat_path.read_bytes()
        repeat = json.loads(document_bytes)
        verify_reader_visibility(repeat)
        if repeat.get("temporary_disk_deleted") is not True:
            raise ValueError("Reader repetition requires verified temporary disk removal")
        visibility_repeat = reader_visibility_repeat(repeat, receipt_run(document_bytes), visibility)
        copyfile(repeat_path, root / repeat_path.name)
    incremental = read(root, "archil-incremental-replay.json", {})
    micron_forks = micron_fork_comparison(micron_receipt) if micron_receipt else ""
    recovery_path = micron_path.with_name(RECOVERY_FILE)
    if recovery_path.is_file() and seal:
        recovery_document = recovery_path.read_bytes()
        recovery_receipt = json.loads(recovery_document)
        verify_fork_receipt(recovery_receipt, (root / SEAL_FILE).read_bytes())
        micron_forks += micron_recovery(recovery_receipt, receipt_run(recovery_document))
        copyfile(recovery_path, root / RECOVERY_FILE)
    sweep_path = micron_path.with_name("archil-incremental-sweep.json")
    sweep = ""
    sweep_repeat = ""
    if sweep_path.is_file():
        from scripts.replay_bundle import verify_incremental_sweep

        sweep_document = sweep_path.read_bytes()
        sweep_receipt = json.loads(sweep_document)
        verify_incremental_sweep(sweep_receipt)
        if sweep_receipt["backend"] != "archil":
            raise ValueError("Proof requires an Archil workload sweep")
        sweep = incremental_sweep(sweep_receipt, receipt_run(sweep_document))
        copyfile(sweep_path, root / sweep_path.name)
        repeat_path = sweep_path.with_name("archil-incremental-sweep-repeat.json")
        if repeat_path.is_file():
            repeat_bytes = repeat_path.read_bytes()
            sweep_repeat = incremental_sweep_repeat(json.loads(repeat_bytes), receipt_run(repeat_bytes))
            copyfile(repeat_path, root / repeat_path.name)
    checkpoints_link = (
        '<p><a href="research.html#research-checkpoints">Research checkpoints</a></p>'
        if 'id="research-checkpoints"' in (root / "research.html").read_text(encoding="utf-8") else ""
    )
    questions = []
    scheduled_evidence = ""
    scheduled_path = sweep_path.with_name("scheduled-night-archil.json")
    if scheduled_path.is_file():
        schedule_document = scheduled_path.read_bytes()
        scheduled_evidence = scheduled_night_evidence(json.loads(schedule_document), receipt_run(schedule_document))
        copyfile(scheduled_path, root / scheduled_path.name)
        questions.append(("#scheduled-night-evidence", "What did a scheduled night shift do?"))
    questions.append(("#production-brief-recovery", "What did readers see during the production failure?"))
    scheduled_publication = ""
    if receipt := nightly_state.get("scheduled_publication"):
        questions.append(("#scheduled-publication-proof", "Did the scheduled turn publish on its own?"))
        scheduled_publication = scheduled_publication_proof(receipt)
    if visibility.get("status") == "passed":
        questions.append(("#reader-visibility", "Did the reader see a broken brief?"))
    if visibility_repeat:
        questions.append(("#reader-visibility-repeat", "What happened on a second run?"))
    if incremental.get("backend") == "archil":
        questions.append(("#incremental-replay", "How much work was reused?"))
    if sweep_repeat:
        questions.append(("#incremental-workload-repeat", "Did the incremental results reproduce?"))
    if micron_receipt:
        questions.append(("#micron-checkpoint-forks", "Can two scenarios stay isolated?"))
    questions.append(("#verification-receipts", "Can I reproduce a claim?"))
    proof_index = ('<nav class="nd-card nd-proof-index" aria-label="Proof questions"><ul>' + "".join(
        f'<li><a href="{link}">{label}<span aria-hidden="true">↓</span></a></li>' for link, label in questions
    ) + '</ul></nav>')
    first_receipt_url = first_reader_receipt_source((root / "brief-reader-visibility.json").read_bytes()) if visibility else ""
    archil_experiments = experiment(recovery, benchmark, checkpoint, visibility, incremental,
                                    first_receipt_url=first_receipt_url, has_repeat=bool(visibility_repeat))
    production_recovery = (
        '<section class="nd-card" id="production-brief-recovery" aria-labelledby="production-recovery-title" tabindex="-1">'
        '<div class="nd-label">DEC 14, 2026 · GITHUB PAGES PRODUCTION</div>'
        '<h2 id="production-recovery-title">The December 12 brief stayed available during the failure</h2>'
        '<p>Archil checked 20 of 20 companies and recorded three verified changes. The first Pages '
        'deployment could not find the uploaded package in its artifact listing. Morning Brief '
        'continued to offer the archived December 12 edition while the new edition was recovered.</p>'
        '<dl>'
        '<dt>2:58 PM ET · deployment failed</dt><dd>The public site still served the December 12 brief.</dd>'
        '<dt>3:07:47 PM ET · new edition verified on Pages</dt>'
        '<dd>The recovered December 14 brief, as of 2:57 PM ET, matched the staged files. '
        'The first verified response came 7.40 seconds after the recovery deployment was requested.</dd>'
        '<dt>3:08:24 PM ET · confirmed in Chrome</dt>'
        '<dd>Morning Brief showed the complete December 14 edition after refreshing without cached content.</dd>'
        '</dl>'
        '<p><a class="nd-stamp" href="https://github.com/aleksarriola-max/night-desk/actions/runs/49380754186">'
        'Open the recovery receipt on GitHub</a> '
        '<a href="https://github.com/aleksarriola-max/night-desk/actions/runs/49378686477">'
        'Inspect the original failed deployment</a></p>'
        '</section>'
    )
    proof_body = (proof_intro + proof_index + scheduled_publication + production_recovery + scheduled_evidence + micron_forks + archil_experiments + visibility_repeat + sweep + sweep_repeat + diagram + P.without_with() + '<div class="nd-grid nd-two">'
                  + card("Durable workspace", P.treat("cookies", 56) + " What the disk keeps",
                         '<ul><li>Earlier filings for paragraph-level diffs</li><li>Dated research snapshots</li>'
                         '<li>Pre-release seals and their archived inputs</li></ul>')
                  + card("The tamper test", "Change one character and the claim is dropped.",
                         '<p>The verifier checks the archived bytes before accepting the claim.</p>'
                         '<dl><dt>Byte integrity</dt><dd>The receipt ties the evidence to a SHA-256.</dd>'
                         '<dt>Calculation</dt><dd>Replay checks derive values again from the pinned inputs.</dd>'
                         '<dt>Source quality</dt><dd>Open the original citation to inspect its timing, basis and scope.</dd></dl>'
                         '<a class="nd-stamp" href="bundle-manifest.json">Bundle hashes</a>')
                  + '</div>' + proof + checkpoints_link)
    (root / "proof.html").write_text(document("Proof on Archil", proof_body, "proof.html", festive=festive), encoding="utf-8", newline="\n")
    if illustration.is_file():
        copyfile(illustration, root / "night-desk-hero.png")
        optimized_cover = illustration.with_suffix(".webp")
        if optimized_cover.is_file():
            copyfile(optimized_cover, root / "night-desk-hero.webp")
        cover = cover_markup(report, latest, nightly_run=nightly_state.get("latest_run"),
                             featured_replay=nvidia_featured, has_recovery_demo=visibility.get("status") == "passed",
                             has_webp=optimized_cover.is_file())
        page = document("Night Desk", cover, "", festive=festive, script=COVER_SCRIPT)
        (root / "hero.html").write_text(page.replace("</style>", COVER_STYLE + "</style>", 1), encoding="utf-8", newline="\n")
    listing = []
    with_current_call = with_qa = 0
    for case in reversed(cases):
        path = Path(case["replay"])
        data = read(root, case["replay"], [])[-1]
        link = "earnings.html#before" if path.parent == Path(".") and nvidia_featured else path.with_name("index.html").as_posix()
        sources = read(root, case["input"], {}).get("sources", {})
        with_current_call += "current_call" in sources
        with_qa += "call_qa" in sources
        coverage = []
        if "current_call" in sources:
            coverage.append("Current call or prepared remarks")
        if "call_qa" in sources:
            coverage.append("Q&amp;A")
        coverage_note = " · ".join(coverage) or "No call or Q&amp;A source in replay inputs"
        listing.append(
            f'<li><a href="{escape(link)}">{escape(data["ticker"])} · {escape(data["quarter"])}</a>'
            f' <small>· {coverage_note}</small></li>'
        )
    catalog = (hero("Research · " + f"{len(cases)} replays", "Earnings <em>replays</em>",
                    '<p>Every quarter replayed as of its cutoff: what was known, what was published, how the stock closed.</p>'
                    '<p><a href="compare.html#compare-coverage">See archive coverage and EPS eligibility</a></p>')
               + '<section class="nd-card"><h2>Call source coverage</h2>'
               + f'<p>{with_current_call} of {len(cases)} replay inputs cite the current call or prepared remarks. '
               + f'{with_qa} cite Q&amp;A. See each case below for its coverage.</p></section>'
               + P.replay_strips(root, cases, study, featured_replay=nvidia_featured)
               + f'<details class="nd-card"><summary>All replays as a list</summary><ul>{"".join(listing)}</ul></details>')
    (root / "replays.html").write_text(document("Earnings replays", catalog, "replays.html", festive=festive), encoding="utf-8", newline="\n")
    write_ask_page(root, calendar_feed=calendar_feed, nightly_state=nightly_state,
                   micron_receipt=micron_receipt, festive=festive, featured_replay=nvidia_featured,
                   observations_feed=observations_feed, replay=replay if nvidia_featured else (),
                   micron_seal=SEAL_FILE if seal else None)
    if nvidia_featured:
        write_timeline(root, replay, cases=cases, training=training, festive=festive)
    else:
        content = ('<section class="nd-card" id="before"><h1>Earnings replay</h1>'
                   '<p>The curated NVIDIA case is unavailable in this bundle.</p>'
                   '<a href="replays.html">Browse the available replays</a></section>')
        (root / "earnings.html").write_text(document("Earnings replay", content, "replays.html", festive=festive),
                                            encoding="utf-8", newline="\n")
    write_comparison_review(root, cases, study, festive=festive)
    (root / "agent.html").write_text(document("Ask your agent", P.agent_page(latest), "agent.html", festive=festive), encoding="utf-8", newline="\n")

    # Keep each page's style order while sharing the common bytes across routes.
    theme_bytes = THEME_STYLE.encode("utf-8")
    theme_name = f"theme-{sha256(theme_bytes).hexdigest()[:16]}.css"
    (root / theme_name).write_bytes(theme_bytes)
    theme_link = f'</style><link rel="stylesheet" href="{theme_name}"><style>'
    for path in root.glob("*.html"):
        html = path.read_text(encoding="utf-8")
        if THEME_STYLE in html:
            path.write_text(html.replace(THEME_STYLE, theme_link, 1).replace("<style></style>", ""),
                            encoding="utf-8", newline="\n")
