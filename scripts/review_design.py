"""Build the public dashboard from the verified review inputs."""
import json
from decimal import Decimal
from html import escape
from pathlib import Path
from shutil import copyfile

from nightdesk.review_theme import STYLE, display_time, document, sidebar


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


def write_dashboard(root, study, sealed, proof, *, festive=False):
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
    transcripts = read(root, "transcript-archive-receipt.json", {})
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
        seal_range = (range_track(lo, hi, median, f"Middle half of historical stock returns {lo:+.2f}% to {hi:+.2f}%, median {median:+.2f}%")
                      + f'<p class="nd-muted">{lo:+.2f}% · median {median:+.2f}% · {hi:+.2f}%</p>')
        days = (f'<p><time datetime="{escape(scheduled)}">{display_time(scheduled)}</time> · seal deadline</p>'
                f'<p data-countdown="{escape(scheduled)}" class="nd-label"></p>')
    countdown = """<script>
for(const node of document.querySelectorAll('[data-countdown]')){
  function tick(){const minutes=Math.max(0,Math.floor((Date.parse(node.dataset.countdown)-Date.now())/60000));
  node.textContent=minutes?`${Math.floor(minutes/1440)} days · ${Math.floor(minutes/60)%24} hours · ${minutes%60} min`:'Seal deadline passed';}
  tick();setInterval(tick,60000);
}
</script>"""
    old_review = """<script>
const oldSections={'#pre-release-captures':'sealed.html#pre-release-captures','#verification-receipts':'proof.html#verification-receipts','#research-checkpoints':'research.html#research-checkpoints','#scenario-evaluation':'research.html#scenario-evaluation'};
if(oldSections[location.hash])location.replace(oldSections[location.hash]);
</script>"""
    metrics = close["metrics"]
    pitch = (f'<p>Reported ${observations["revenue"]["value"]}B in revenue. The stock moved '
             f'<strong>{Decimal(metrics["close_to_close_return_pct"]):+.2f}%</strong> to the next regular close, '
             f'{Decimal(metrics["return_vs_benchmark_pp"]):+.2f} percentage points versus the Nasdaq Composite.</p>')
    report = night.get("report", {})
    report_state = "Verified isolated Archil run" if report else "Historical review bundle"
    highlights = tile("Replays", len(cases), "Earnings chronology") + tile("Market study", study["eligible_cases"], "Eligible events")
    highlights += tile("Pre-release seals", len(seal_paths), "Archived Micron scenarios")
    highlights += tile("Archived excerpts", transcripts.get("verified_receipts", "—"), "Verified in this bundle")
    brief = (f'<p>Isolated EDGAR run through <strong>{escape(report["cutoff"])}</strong>. '
             f'{report["verified_claims"]} verified claim and {report["verified_exhibits"]} verified exhibits. '
             '<a class="nd-stamp" href="sec-night-shift-receipt.json">Run receipt</a></p>' if report
             else '<p>The local build includes historical replays and the pinned scenarios. See the public proof page for run evidence.</p>')
    status_card = (
        '<div class="nd-card"><div class="nd-label">Coverage states</div><dl>'
        '<dt>Complete</dt><dd>All attempted sources confirmed.</dd>'
        '<dt>Partial</dt><dd>The brief names the source and company with incomplete evidence.</dd>'
        '<dt>Quiet</dt><dd>No verified changes to publish.</dd></dl></div>'
    )
    dashboard = (hero("Overnight earnings research", "Tonight<em>.</em>", f'<span class="nd-status">{report_state}</span>')
                 + f'<section class="nd-grid" aria-label="Review coverage">{highlights}</section><div class="nd-grid nd-two">'
                 + card("Sealed before release", "Micron’s range is already <em>sealed.</em>", seal_summary + days
                        + '<a class="nd-button" href="sealed.html">Open the seals</a>')
                 + card("Featured replay · NVDA", "Q3 FY2027, <em>replayed.</em>", pitch
                        + '<a class="nd-button" href="earnings.html#before">Replay it</a> '
                          '<a href="compare.html">Compare market reactions</a>')
                 + '</div><section id="morning-brief"><h2>Morning brief</h2><div class="nd-grid nd-two">'
                 + card("Verification", "The last run in this bundle", brief + '<p><a href="proof.html">Proof on Archil</a></p>')
                 + status_card + '</div></section><section id="earnings-week"><h2>Earnings week</h2>'
                 + card("Tracked event", "Micron · Q1 FY2027", days + '<a href="sealed.html">Open the event schedule</a>')
                 + '</section><p><a href="research.html">Open the full research and evaluation</a></p>')
    illustration = Path(__file__).resolve().parents[1] / "docs/img/hero.png"
    if illustration.is_file():
        copyfile(illustration, root / "night-desk-hero.png")
        intro = (hero("Overnight analyst · Archil disk", "Night <em>Desk</em>")
                 + '<img class="nd-hero-image" src="night-desk-hero.png" width="1440" height="900" '
                 'alt="Illustration of a computer doing overnight research beside a sleeping analyst and a holiday tree">'
                 '<p class="nd-muted">Design illustration. Open Tonight for the verified run evidence.</p>'
                 '<a class="nd-button" href="review.html">Open Tonight</a> '
                 '<a href="earnings.html#before">Replay an earnings night</a>')
        (root / "hero.html").write_text(document("Night Desk", intro, "", festive=festive), encoding="utf-8")
        dashboard += '<p><a href="hero.html">About Night Desk</a></p>'
    (root / "review.html").write_text(document("Tonight", dashboard, "review.html", festive=festive, script=countdown + old_review), encoding="utf-8")
    sealed_screen = (hero("Micron · Q1 FY2027", "Sealed <em>before</em> the release")
                     + f'<div class="nd-grid nd-two">{card("Archil clock receipt", "Before the announcement", seal_summary + seal_range + days)}'
                     + '<div class="nd-card"><div class="nd-envelope" aria-hidden="true"></div><h2>Hashed and archived</h2>'
                     '<p>Open a receipt to see when Archil observed it and to inspect the training inputs.</p></div></div>'
                     + (sealed or '<p>No pre-release seals are included in this bundle.</p>'))
    (root / "sealed.html").write_text(document("Sealed before release", sealed_screen, "sealed.html", festive=festive, script=countdown), encoding="utf-8")
    proof_intro = hero("Trust · Archil", "The disk <em>remembers.</em>",
                       "<p>Fresh executions recover the archived state and recheck the evidence on the same disk.</p>")
    recovery_note = ('<p>The retry confirmed the committed result from Archil. The next attempt did not republish it.</p>'
                     '<a class="nd-stamp" href="publication-recovery-receipt.json">Recovery and repeat receipt</a>') if recovery else '<p>Open the CI evidence for the archival and recovery checks.</p>'
    proof_body = (proof_intro + '<div class="nd-grid nd-two">'
                  + card("Two runs · one disk", "Interrupted publication and retry", recovery_note)
                  + card("Integrity check", "A changed source fails verification",
                         '<p>The verifier checks evidence against the archived bytes and drops claims with a mismatched source.</p>'
                         '<a class="nd-stamp" href="bundle-manifest.json">Bundle hashes</a>')
                  + '</div>' + proof + '<p><a href="research.html#research-checkpoints">Research checkpoints</a></p>')
    (root / "proof.html").write_text(document("Proof on Archil", proof_body, "proof.html", festive=festive), encoding="utf-8")
    listing = []
    for case in reversed(cases):
        path = Path(case["replay"])
        data = read(root, case["replay"], [])[-1]
        link = "earnings.html#before" if path.parent == Path(".") else path.with_name("index.html").as_posix()
        listing.append(f'<li><a href="{escape(link)}">{escape(data["ticker"])} · {escape(data["quarter"])}</a></li>')
    catalog = hero("Research", "Earnings <em>replays</em>") + f'<div class="nd-card"><ul>{"".join(listing)}</ul></div>'
    (root / "replays.html").write_text(document("Earnings replays", catalog, "replays.html", festive=festive), encoding="utf-8")
    write_timeline(root, replay, festive=festive)
    restyle_comparison(root, study, festive=festive)


def write_timeline(root, replay, *, festive):
    stages = (("before", "index.html", "Before the release"), ("release", "release.html", "Results published"),
              ("close", "market.html", "Next session closed"), ("call", "call.html", "Call review"))
    tabs, panels = [], []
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
        if key in ("close", "call"):
            article = replay_highlight(stage) + article
        tabs.append(f'<a href="#{key}" data-stage="{key}"><small><time datetime="{when}">{display_time(stage["as_of"])}</time></small>{label}</a>')
        panels.append((key, article))
    templates = "".join(f'<template id="nd-stage-{key}">{panel}</template>' for key, panel in panels)
    timeline = f'<nav class="nd-stepper" aria-label="Replay stages">{"".join(tabs)}</nav>'
    anchors = "".join(f'<span id="{key}" hidden></span>' for key, _ in panels)
    links = ('<p><a class="nd-stamp" href="input.json" download>Export case input</a> '
             '<a class="nd-stamp" href="proof.html#verification-receipts">Verify the evidence</a></p>')
    content = (hero("Featured replay · NVIDIA", "Q3 FY2027, <em>replayed.</em>", links) + timeline
               + f'{anchors}<div class="nd-replay-view" id="nd-stage">{panels[0][1]}</div>{templates}'
               + '<p><a class="nd-stamp" href="proof.html">Proof on Archil</a></p>')
    script = """<script>
const stage=document.getElementById('nd-stage'), tabs=[...document.querySelectorAll('[data-stage]')];
const stageFiles={ 'index.html':'before','release.html':'release','market.html':'close','call.html':'call' };
function showStage(){
  const key=location.hash.slice(1), active=tabs.find(tab=>tab.dataset.stage===key);
  if(!active&&key)return;
  const selected=active||tabs[0], content=document.getElementById('nd-stage-'+selected.dataset.stage);
  stage.replaceChildren(content.content.cloneNode(true));
  for(const link of stage.querySelectorAll('a.next'))if(stageFiles[link.getAttribute('href')])link.href='#'+stageFiles[link.getAttribute('href')];
  for(const tab of tabs){if(tab===selected)tab.setAttribute('aria-current','step');else tab.removeAttribute('aria-current');}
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
    page = document("NVIDIA earnings replay", content, "replays.html", festive=festive, script=script)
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
    headline = (f'Revenue exceeded the top of guidance by ${excess:.2f}B. '
                f'The stock {language} by the next regular close.')
    return ('<section class="nd-card nd-light"><div class="nd-label">Results and next close</div>'
            f'<h2>{headline}</h2><a class="nd-stamp" href="#obs-revenue">Reported revenue</a> '
            '<a class="nd-stamp" href="#obs-revenue_guidance">Prior outlook</a> '
            '<a class="nd-stamp" href="#obs-after_close">Market close</a></section>'
            '<div class="nd-grid">'
            + tile("Revenue vs. guidance", f"${revenue:.1f}B", f"Guidance ${lower:.2f}B to ${upper:.2f}B"
                   + range_track(lower, upper, revenue, f"Guidance {lower:.2f} to {upper:.2f} billion dollars, actual {revenue:.1f} billion dollars"))
            + tile("Adjusted EPS", f"${eps:.2f}", f"Newsquawk reference ${expected:.2f}")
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
    fell = sum(Decimal(fold["observed_stock_return_pct"]) < 0 for fold in beats)
    rose = sum(Decimal(fold["observed_stock_return_pct"]) > 0 for fold in beats)
    other = sum(fold["realized_scenario"] == "meet_or_miss" for fold in folds)
    overview = (hero("Earnings event study", "EPS surprise and <em>market reaction</em>")
                + '<div class="nd-grid">' + tile("Beat, then fell", fell, f"of {len(beats)} beats")
                + tile("Beat, then rose", rose, f"of {len(beats)} beats")
                + tile("Met or missed", other, "Eligible events") + '</div>')
    festive_class = ' class="nd-festive"' if festive else ""
    garland = '<div class="nd-garland" aria-hidden="true"></div>' if festive else ""
    wrapper = f'<style>{STYLE}</style></head><body class="nd-review"><div{festive_class}>{garland}'
    wrapper += sidebar("compare.html") + f'<main id="nd-main" tabindex="-1">{overview}'
    source = source.replace(head + '<small>NIGHT DESK</small><h1>Compare earnings replays</h1>', wrapper, 1)
    path.write_text(source.replace('</body>', '</div></body>', 1), encoding="utf-8")
