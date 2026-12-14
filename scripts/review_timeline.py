"""Featured earnings replay, including the point-in-time practice flow."""

import json
from decimal import Decimal
from pathlib import PurePosixPath
from html import escape

from nightdesk.replay_site import (
    PHASE_STYLE,
    render_phase_article,
    render_scenario_history,
    render_scenario_outcome,
    render_scenarios,
)
from nightdesk.review_theme import display_time, document
from scripts import review_polish as P
from scripts.review_components import hero, range_track, tile


def write_timeline(root, replay, *, cases, training, festive):
    stages = (("before", "index.html", "Before the release"), ("release", "release.html", "Results published"),
              ("close", "market.html", "Next session closed"), ("call", "call.html", "Call review"))
    tabs, panels, maths = [], [], []
    timeline = tuple((filename, label) for _, filename, label in stages)
    preview_path = root / "pre-release-scenarios.json"
    scenario_preview = json.loads(preview_path.read_bytes()) if preview_path.is_file() else None
    scenario_panels = {}
    if scenario_preview:
        alternatives = scenario_preview["threshold_alternatives"]
        links = {case["input_sha256"]: str(PurePosixPath(case["replay"]).with_name("market.html"))
                 for case in cases}
        scenario_panels["before"] = (
            render_scenarios(scenario_preview, alternatives, abstention=P.abstention_card)
            + render_scenario_history(scenario_preview, training.values(), links)
        )
        scenario_panels["close"] = render_scenario_outcome(replay[2], (scenario_preview, *alternatives))
    for index, ((key, filename, label), stage) in enumerate(zip(stages, replay, strict=True)):
        when = escape(stage["as_of"])
        article = render_phase_article(
            stage, index, timeline, scenario_panels.get(key, ""), collapsible=True,
            input_available=(root / "input.json").is_file(),
            formatted_cutoff=display_time(stage["as_of"]),
            notes_markup=P.analyst_notes(stage) if key == "call" else "",
        )
        article = P.humanize_times(article)
        if key in ("close", "call"):
            call_comparison = P.call_compare(stage) if key == "call" else ""
            article = replay_highlight(stage, call_comparison=call_comparison) + article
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
        changed, known, pending = {
            "before": ("This is the baseline for the replay.",
                       "The prior outlook and pre-release EPS reference were available.",
                       "The reported EPS, revenue, next close and call review were still ahead."),
            "release": (preview + " were reported.",
                        "The release and prior outlook can now be compared on their original bases.",
                        "The next regular close and subsequent call review were still ahead."),
            "close": (preview + " at the first regular close after the release.",
                      "The stock and benchmark closing prices allow a like-for-like return calculation.",
                      "The archived call review was still ahead. The closing prices alone cannot explain the move."),
            "call": ("The archived call review adds management’s updated growth outlook.",
                     "The prior and current comments can be compared alongside the release and market evidence.",
                     "The replay ends at this cutoff without establishing what caused the stock move."),
        }[key]
        article = (f'<section class="nd-card nd-stage-context"><h2 tabindex="-1" data-stage-heading>{escape(label)}</h2>'
                   f'<p><strong>What changed?</strong> {escape(changed)}</p>'
                   f'<p><strong>What was known?</strong> {escape(known)}</p>'
                   f'<p><strong>What remains unknown?</strong> {escape(pending)}</p></section>' + article)
        tabs.append(f'<a href="{filename}" data-stage="{key}"><span class="nd-stop" aria-hidden="true"></span>'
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
        'The browser preloads this archived case. Practice here does not certify a blind test.</p>'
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
             + (' <button type="button" class="nd-outline" data-drawer-template="nd-math" data-replay-math hidden data-drawer-title="Show the math">Show the math</button>' if maths else '')
             + ' <a class="nd-outline" href="earnings.html?practice=1#before" data-hide-in-practice hidden>Practice this replay</a></div>')
    content = (hero("Featured replay · NVIDIA", "Q3 FY2027, <em>replayed.</em>", links) + practice + timeline
               + f'{anchors}<div class="nd-replay-view" id="nd-stage">{panels[0][1]}</div>{templates}'
               + '<p><a class="nd-stamp" href="proof.html">Proof on Archil</a></p>' + "".join(maths))
    script = """<script>
const stage=document.getElementById('nd-stage'), tabs=[...document.querySelectorAll('[data-stage]')];
const stageFiles={ 'index.html':'before','release.html':'release','market.html':'close','call.html':'call' };
const practice=new URL(location.href).searchParams.get('practice')==='1';
for(const tab of tabs)tab.href='#'+tab.dataset.stage;
if(!practice)document.querySelector('a[href^="earnings.html?practice=1"]').hidden=false;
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
let revealNotice='';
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
    revealNotice=practiceStatus.textContent;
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
    practiceStatus.textContent=[revealNotice,selectedIndex===tabs.length-1?'Final stage revealed.':''].filter(Boolean).join(' ');
    revealNotice='';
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
    stage_style = PHASE_STYLE + (
        " [hidden]{display:none!important} #nd-hypothesis{display:block;width:100%;box-sizing:border-box;margin:.5rem 0}"
    )
    page = document("NVIDIA earnings replay", content, "replays.html", festive=festive,
                    script=script + P.DRAWER, leading_style=stage_style)
    (root / "earnings.html").write_text(page, encoding="utf-8", newline="\n")


def replay_highlight(stage, *, call_comparison=""):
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
            + call_comparison + '<div class="nd-grid">'
            + tile("Revenue vs. guidance", f"${revenue:.1f}B", f"Guidance ${lower:.2f}B to ${upper:.2f}B"
                   + range_track(lower, upper, revenue, f"Guidance {lower:.2f} to {upper:.2f} billion dollars, actual {revenue:.1f} billion dollars"))
            + tile("Adjusted EPS", f"${eps:.2f}", f"Newsquawk reference ${expected:.2f}" + range_track(expected, expected + (eps-expected)/2, eps, f"Reference {expected:.2f}; actual {eps:.2f}"))
            + tile("Next regular close", f"{stock:+.2f}%", f"{relative:+.2f} pp versus the Nasdaq Composite")
            + '</div>')
