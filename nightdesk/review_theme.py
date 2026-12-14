"""Shared presentation for the static Night Desk review."""
from datetime import datetime
from html import escape
from urllib.parse import quote
from zoneinfo import ZoneInfo


_LAMP_ICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<rect width="32" height="32" rx="7" fill="#1e1918"/>'
    '<path d="M20 26H9m8 0-4-9 5-7" fill="none" stroke="#ecc06b" stroke-width="2.5" stroke-linecap="round"/>'
    '<path d="m14 7 8-3 4 10-10 3z" fill="#ffd88b"/>'
    '</svg>'
)
FAVICON = f'<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,{quote(_LAMP_ICON, safe="")}">'


STYLE = """
@import url('https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&display=swap');
:root{color-scheme:dark;--ink:#14110f;--card:#1e1918;--line:#382d28;--paper:#f6f0e4;
--gold:#f7dc9a;--coral:#f19a93;--sage:#9fd6ae;--muted:#b6a9a0;--display:'Instrument Serif',Georgia,serif;
background:var(--ink);color:var(--paper);font:16px/1.55 system-ui,sans-serif}
body.nd-review{margin:0;background:radial-gradient(ellipse at 69% -20%,#2c2017,transparent 57%),var(--ink)}
.nd-review main{width:auto;max-width:88rem;margin:0 0 0 15.5rem;padding:3.25rem clamp(1.5rem,3vw,3.5rem) 4rem;min-width:0;box-sizing:border-box;overflow-wrap:anywhere}
.nd-sidebar{box-sizing:border-box;position:fixed;inset:0 auto 0 0;overflow:auto;width:15.5rem;background:#110e0d;border-right:1px solid var(--line);padding:1.45rem 1rem;z-index:2}
.nd-review .nd-sidebar a{display:block;padding:.55rem .7rem;text-decoration:none;color:var(--muted);border-radius:.6rem;border:0}
.nd-sidebar a:hover,.nd-sidebar a[aria-current]{background:#2d2421;color:var(--paper)}
.nd-sidebar a[aria-current]{box-shadow:inset 2px 0 #e8b85a}
.nd-sidebar .nd-brand{color:var(--paper);font:1.9rem var(--display);padding-top:0}
.nd-label,.nd-sidebar h2{font:700 .72rem/1.5 ui-monospace,monospace;letter-spacing:.14em;text-transform:uppercase;color:var(--gold)}
.nd-sidebar h2{color:var(--muted);margin:1.65rem .75rem .3rem}
.nd-skip{position:fixed;top:0;left:1rem;transform:translateY(-120%);z-index:4;background:var(--paper);color:var(--ink);padding:.5rem}
.nd-skip:focus{transform:none}
.nd-review h1,.nd-review h2,.nd-review h3{font-family:var(--display);font-weight:400}
.nd-review h1{font-size:clamp(3.4rem,7vw,5.7rem);line-height:.98;margin:.16em 0 .25em;overflow-wrap:anywhere}
.nd-review h2{font-size:clamp(2rem,4vw,3rem);line-height:1.06}
.nd-review h3{font-size:1.75rem;line-height:1.15}
.nd-review .nd-sidebar h2{font:700 .72rem/1.5 ui-monospace,monospace;letter-spacing:.14em}
.nd-review main:has(.nd-stepper) h1{font-size:clamp(2.8rem,5vw,4.7rem)}
.nd-review em{color:var(--gold)}.nd-review a{color:var(--gold)}
.nd-review a:focus-visible,.nd-review button:focus-visible,.nd-review summary:focus-visible,.nd-review select:focus-visible{outline:3px solid var(--gold);outline-offset:3px}
.nd-review .nd-sidebar a{color:var(--muted)}.nd-review .nd-sidebar .nd-brand,.nd-review .nd-sidebar a[aria-current]{color:var(--paper)}
.nd-hero{display:flex;align-items:flex-end;justify-content:space-between;gap:2rem;margin-bottom:1.65rem}.nd-hero p{max-width:32rem;margin:0;color:var(--muted)}
.nd-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,13rem),1fr));gap:1rem;margin:1.25rem 0}
.nd-grid.nd-two{grid-template-columns:repeat(auto-fit,minmax(min(100%,24rem),1fr))}
.nd-review #micron-explorer:not([hidden]){display:grid;gap:.7rem;margin-top:1.25rem;padding-top:1.15rem;border-top:1px solid var(--line)}
.nd-review #micron-explorer :is(h3,p){margin:0}
.nd-review #micron-explorer label{font-weight:650}
.nd-review #micron-eps{box-sizing:border-box;min-height:2.75rem;width:min(100%,14rem);padding:.5rem .75rem;border:1px solid #846d5e;border-radius:.5rem;background:#161210;color:var(--paper);font:inherit}
.nd-review #micron-eps:focus-visible{outline:3px solid var(--gold);outline-offset:3px}
.nd-review #micron-eps[aria-invalid=true]{border-color:#efa49a}
.nd-review [data-share-fallback] input{box-sizing:border-box;display:block;min-height:2.75rem;width:100%;max-width:32rem;padding:.5rem .75rem;border:1px solid #846d5e;border-radius:.5rem;background:#161210;color:var(--paper);font:inherit}
.nd-micron-actions{display:flex;flex-wrap:wrap;gap:.5rem}
.nd-review .nd-micron-actions button{min-height:2.75rem;padding:.45rem .75rem;border:1px solid #846d5e;border-radius:.5rem;font:inherit}
.nd-review .nd-micron-actions button[aria-pressed=true]{background:var(--gold);color:#181410;border-color:var(--gold)}
.nd-review #micron-explorer-result{display:block;background:#211a17;border-left:3px solid var(--gold);padding:.75rem .9rem;border-radius:.35rem}
@media(max-width:32rem){.nd-micron-actions button{flex:1 1 100%;text-align:left}}
.nd-fork-diagram{display:block;color:var(--gold);margin-block:.75rem .25rem}
@media(max-width:64rem){.nd-fork-diagram{display:none}}
.nd-card,.nd-review .sealed-scenarios article{padding:1.35rem;background:var(--card);border:1px solid var(--line);border-radius:1rem;min-width:0}
.nd-review .sealed-scenarios{list-style:none;padding:0}.nd-review .sealed-scenarios li+li{margin-top:1rem}
.nd-card h2,.nd-card h3{margin:.3rem 0 .65rem}.nd-card p{margin:.55rem 0}.nd-card .nd-value{font:2.55rem/1 var(--display);color:var(--paper);display:block;margin:.35rem 0}
.nd-muted,.nd-card small{color:var(--muted)}.nd-status{color:var(--sage);border:1px solid #355347;background:#17241c;border-radius:.65rem;padding:.6rem .8rem}
.nd-review .nd-button{background:#b54743;color:#fff5ec;font-weight:650;display:inline-block;padding:.56rem .9rem;border-radius:.65rem;text-decoration:none;margin:.25rem .3rem .25rem 0}
.nd-review .nd-stamp{border:1px dashed #cf827b;color:var(--coral);display:inline-block;padding:.2rem .6rem;border-radius:2rem;font:600 .78rem/1.5 ui-monospace,monospace;text-decoration:none}
.nd-review .nd-light{background:var(--paper);color:#241a16}.nd-light h2{margin:.25rem 0}.nd-review .nd-light .nd-stamp,.nd-light .nd-label{color:#963936}
.nd-review .nd-card pre{overflow:auto}.nd-review .nd-card td,.nd-review .nd-card th{border-color:var(--line)}
.nd-review time,.nd-review code{font-variant-numeric:tabular-nums}.nd-review time{white-space:normal}
#micron-checkpoint-forks .nd-fork-table table{min-width:38rem;table-layout:auto;overflow-wrap:normal}
#reader-visibility .nd-reader-table table{min-width:36rem;table-layout:auto;overflow-wrap:normal}
.nd-proof .nd-workload-table table{min-width:54rem;table-layout:auto;overflow-wrap:normal}
.nd-review .nd-proof-scroll-hint{display:none}
@media(max-width:1050px){.nd-review .nd-proof-scroll-hint{display:block}}
.nd-review .nd-table{overflow-x:auto;max-width:100%;margin:.7rem 0}.nd-review a[aria-current=step]{background:#e8b85a;color:#201711}
.nd-review .nd-stepper{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.55rem}.nd-stepper a{border:1px solid var(--line);padding:.7rem;border-radius:.65rem;text-decoration:none;overflow-wrap:anywhere}
.nd-review .nd-stepper a[aria-current=step]{color:#201711}.nd-stepper small{display:block;line-height:1.3;font-size:.8rem}
.nd-replay-view article{background:var(--card);color:var(--paper);border:1px solid var(--line);min-width:0}.nd-replay-view td span,.nd-replay-view footer{color:var(--muted)}
.nd-replay-view tr:target{background:#403025}.nd-replay-view .note-sources a{color:var(--coral);border-bottom:1px dashed #cf827b;text-decoration:none}
.nd-review select,.nd-review button{background:#211a17;color:var(--paper);border-color:#6b5347}.nd-review .nd-proof-dot{color:var(--sage)}
.nd-review section{background:transparent;color:var(--paper)}
.nd-review section:has(#case-filters){background:var(--card);border:1px solid var(--line)}
.nd-review th,.nd-review td{border-color:var(--line)}
.nd-review .plot{background:#191412;border-color:#664d3c}.nd-review .plot-point{border-color:#191412}
.nd-review .plot-point[data-issuer=NVDA]{background:#9fd6ae;box-shadow:0 0 0 1px #9fd6ae}
.nd-review .plot-point[data-issuer=AMD]{background:#e59a94;box-shadow:0 0 0 1px #e59a94}
.nd-review .plot-point[data-issuer=AVGO]{background:#a8bbd9;box-shadow:0 0 0 1px #a8bbd9}
.nd-review .plot-point[data-issuer=MU]{background:#f7dc9a;box-shadow:0 0 0 1px #f7dc9a}
.nd-review .plot .plot-point[data-compared]{outline:3px solid var(--paper);outline-offset:4px;z-index:2}
.nd-review .plot-point[data-issuer=NVDA][data-year="2026"][data-quarter="Q3"]{outline:2px solid var(--paper);outline-offset:2px}
.nd-review .nd-hero-image{display:block;width:100%;height:auto;border-radius:1rem;border:1px solid var(--line);margin:1rem 0}
.nd-review .nd-card label,.nd-review .controls label{color:var(--paper)}
.nd-range{display:block;position:relative;height:.5rem;margin:1.1rem 0;border-radius:1rem;background:#352821}
.nd-range i{position:absolute;height:100%;background:#bc954b;border-radius:1rem}.nd-range b{position:absolute;top:-.18rem;width:.86rem;height:.86rem;border:2px solid var(--sage);background:#233d2d;border-radius:50%;box-sizing:border-box}
.nd-envelope{align-self:center;margin:1rem auto;width:10rem;aspect-ratio:1.55;background:linear-gradient(35deg,transparent 49%,#d8c9ae 50%,transparent 51%),linear-gradient(-35deg,transparent 49%,#d8c9ae 50%,transparent 51%),#f0e6d2;border:1px solid #d8c9ae;border-radius:.45rem;position:relative;transform:rotate(-7deg)}
.nd-envelope::after{content:'ND';position:absolute;left:42%;top:32%;border-radius:50%;background:#bb4c48;color:#fff5ec;display:grid;place-items:center;width:2.1rem;height:2.1rem;font:1rem var(--display)}
.nd-review .nd-festive .nd-garland{height:31px;position:fixed;top:0;left:15.5rem;right:0;pointer-events:none;
background:radial-gradient(4px 5px at 28px 20px,#e8b85a 85%,transparent 100%) 0 0/144px 31px repeat-x,
radial-gradient(4px 5px at 63px 27px,#9fd6ae 85%,transparent 100%) 0 0/144px 31px repeat-x,
radial-gradient(4px 5px at 100px 27px,#f19a93 85%,transparent 100%) 0 0/144px 31px repeat-x,
radial-gradient(4px 5px at 133px 17px,#f7dc9a 85%,transparent 100%) 0 0/144px 31px repeat-x}
.nd-review .nd-festive .nd-garland::before{content:"";position:absolute;inset:0;background:radial-gradient(ellipse 72px 23px at center top,transparent 96%,#52624d 98%,transparent 100%) 0 0/144px 28px repeat-x}
@media(max-width:760px){.nd-sidebar{position:relative;width:auto;border-right:0;border-bottom:1px solid var(--line);padding:.6rem .8rem}.nd-sidebar h2{display:none}.nd-sidebar nav{display:flex;flex-wrap:wrap;gap:.1rem;margin:0}.nd-review .nd-sidebar a{padding:.35rem .45rem;font-size:.86rem}.nd-sidebar .nd-brand{font-size:1.5rem}.nd-review main{margin:0;padding:1.2rem .9rem 3rem}.nd-hero{display:block}.nd-review .nd-stepper{grid-template-columns:1fr 1fr}.nd-review .nd-festive .nd-garland{display:none}}
@media(prefers-reduced-motion:no-preference){.nd-festive .nd-garland{animation:nd-glow 1.1s ease-in-out alternate 2}@keyframes nd-glow{from{opacity:.55}to{opacity:1}}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}}
.nd-review main{padding-top:3.4rem}
.nd-review .nd-sidebar .nd-brand::before{content:'✦';color:#e8b85a;margin-right:.55rem;font-size:1.05rem}
.nd-hero h1{font-size:clamp(3.5rem,5.5vw,5.2rem)}
.nd-hero p{line-height:1.55}
.nd-review .nd-status{display:grid;grid-template-columns:auto 1fr;column-gap:.55rem;text-decoration:none;color:var(--sage);min-width:min(23rem,100%);box-sizing:border-box}
.nd-review .nd-status[data-coverage="partial"]{color:var(--gold)}
.nd-review .nd-status[data-coverage="unavailable"]{color:var(--muted)}
.nd-status span{grid-row:span 2}.nd-status small{font-family:ui-monospace,monospace;color:var(--muted)}
.nd-review .nd-coverage{grid-template-columns:repeat(4,minmax(0,1fr))}
.nd-coverage .nd-card{min-height:5.8rem}.nd-status-key b{color:var(--sage)}.nd-status-key div:nth-child(3) b{color:var(--gold)}
.nd-status-key div:not(.nd-label){font-size:.85rem;color:var(--muted);margin-top:.2rem}
.nd-featured .nd-card{padding:1.5rem 1.65rem;position:relative;min-height:14rem}
.nd-featured .nd-card:first-child{background:linear-gradient(145deg,#2b201c,var(--card) 70%)}
.nd-featured h2{font-size:clamp(2rem,3vw,2.55rem);max-width:22ch;line-height:1.02}
.nd-featured .nd-card:first-child h2,.nd-featured .nd-card:first-child>p{max-width:64%}
.nd-featured .nd-envelope{position:absolute;top:2.8rem;right:1.5rem;width:22%;margin:0}
.nd-review .nd-featured a.nd-envelope{min-height:44px;color:#4b3518;text-decoration:none}
.nd-review .nd-featured a.nd-envelope:is(:hover,:focus-visible){outline:2px solid var(--gold);outline-offset:4px}

.nd-envelope{background:linear-gradient(90deg,transparent 46%,#ca5551 46% 54%,transparent 54%),linear-gradient(0deg,transparent 44%,#ca5551 44% 56%,transparent 56%),linear-gradient(35deg,transparent 49%,#d8c9ae 50%,transparent 51%),linear-gradient(-35deg,transparent 49%,#d8c9ae 50%,transparent 51%),#f0e6d2;display:grid;place-items:center;border-color:#e3d6bb;box-shadow:1px 14px 24px #0005;color:#4b3518}
.nd-envelope::after{content:none}
.nd-envelope i{display:grid;place-items:center;width:24%;aspect-ratio:1;border-radius:49%;background:#d4a34e;box-shadow:inset 0 0 0 3px #b17e3290;font:clamp(.65rem,1.8vw,1.45rem) var(--display)}
.nd-countdown,.nd-seal-action{display:flex;flex-wrap:wrap;gap:.45rem;align-items:center}
.nd-countdown span{display:grid;place-items:center;min-width:3.05rem;padding:.4rem .2rem;border:1px solid var(--line);border-radius:.65rem;background:#171210}
.nd-countdown b{font:1.75rem/1 var(--display);color:var(--gold)}
.nd-countdown small{font:700 .6rem ui-monospace,monospace;text-transform:uppercase;margin-top:.27rem}
.nd-seal-action>.nd-muted{flex-basis:100%;font-size:.8rem;order:2}
.nd-outline{display:inline-block;padding:.55rem .85rem;margin-right:.5rem;border:1px solid var(--line);border-radius:.7rem;text-decoration:none}
.nd-review .nd-outline{color:var(--paper)}
.nd-mini-time{display:grid;grid-template-columns:repeat(4,1fr);list-style:none;padding:0;margin:1.15rem 0;position:relative;text-align:center}
.nd-mini-time::before{content:'';position:absolute;left:12.5%;right:12.5%;top:.5rem;height:2px;background:linear-gradient(90deg,#779bc4,#e8b85a,#f7dc9a)}
.nd-mini-time a{position:relative;display:grid;justify-items:center;text-decoration:none;font:700 .7rem ui-monospace,monospace;gap:.38rem}
.nd-mini-time a::before{content:'';height:.65rem;width:.65rem;border:2px solid var(--gold);border-radius:100%;background:var(--card)}
.nd-mini-time li:first-child a::before{border-color:#779bc4}
.nd-mini-time small{font:normal .77rem system-ui,sans-serif}
.nd-brief header,.nd-shift-row{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.65rem}
.nd-shift-row{padding:.8rem 0;border-top:1px solid var(--line)}
.nd-review .nd-advent{display:inline-grid;justify-items:center;background:#2c201a;border:1px solid #735534;border-radius:.6rem;padding:.7rem 1.2rem;text-decoration:none}
.nd-advent b{font:2.2rem var(--display)}
.nd-sealed-intro{display:grid;grid-template-columns:1.12fr 1fr;align-items:center;gap:2rem;margin-bottom:1.4rem}
.nd-sealed-intro .nd-hero{display:block;margin:0}.nd-sealed-intro .nd-hero>p{margin:1rem 0}
.nd-sealed-intro .nd-envelope{width:min(90%,23rem);margin:2rem auto}
.nd-sealed-intro .nd-countdown span{min-width:6rem;padding:.75rem .25rem}
.nd-sealed-intro .nd-countdown b{font-size:2.5rem}
.nd-seal-chart .nd-range{margin:2rem 1rem 1rem}
.nd-dot-range{height:3px}.nd-dot-range i{height:1.35rem;top:-.62rem;opacity:.4}.nd-dot-range b{transform:translateX(-50%);background:#a24441;border-color:#211914}.nd-dot-range b.up{background:#74a784}.nd-dot-range>span{position:absolute;top:-1rem;height:2rem;border-left:2px solid var(--gold)}
.nd-time-machine{margin:1.5rem 0 1.2rem}
.nd-review .nd-time-machine .nd-stepper{position:relative;text-align:center;margin-top:1.1rem;gap:0}
.nd-time-machine .nd-stepper::before{content:'';position:absolute;left:12.5%;right:12.5%;height:3px;top:1rem;background:linear-gradient(90deg,#789bc2,#e8b85a,#f7dc9a)}
.nd-review .nd-time-machine .nd-stepper a{border:0;padding:0 .45rem .2rem;display:grid;justify-items:center;align-content:start;gap:.45rem;background:transparent;color:var(--paper);font:1.45rem/1.08 var(--display);position:relative}
.nd-stepper .nd-stop{width:1.7rem;height:1.7rem;border-radius:50%;background:#171311;border:3px solid #e8b85a;box-shadow:0 0 0 4px var(--card)}
.nd-stepper a:first-child .nd-stop{border-color:#779bc4}
.nd-stepper a[aria-current] .nd-stop{background:var(--gold);border-color:var(--gold);box-shadow:0 0 0 5px #382d22,0 0 20px #f7dc9a44}
.nd-stepper a time{font:700 .73rem ui-monospace,monospace;color:var(--gold)}
.nd-review .nd-light h2{font-size:clamp(2.2rem,4vw,3.1rem);max-width:34ch;margin:.65rem 0 1rem}
.nd-light mark{background:linear-gradient(transparent 62%,#f2d481 62%);color:inherit}
.nd-light em{color:#a14440}
.nd-proof-index ul{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,18rem),1fr));gap:.35rem 1rem;margin:0;padding:0;list-style:none}
.nd-proof-index a{display:flex;align-items:center;justify-content:space-between;gap:.75rem;min-height:2.75rem;padding:.45rem .65rem;border-radius:.45rem}
.nd-proof-index a:hover,.nd-proof-index a:focus-visible{background:#30241d}
.nd-proof-index a span{flex:none;color:var(--gold)}
.nd-proof[id],.nd-review #verification-receipts,.nd-review #micron-lab,.nd-review #eps-side-by-side h2{scroll-margin-top:8rem}
.nd-proof-flow{display:grid;grid-template-columns:1fr .8fr 1.25fr;gap:2.5rem;align-items:center;margin:2rem 1rem}
.nd-process{display:grid;gap:1.05rem}.nd-process>div,.nd-verified{padding:1rem;border:1px solid #55443a;border-radius:.8rem;background:#171310}
.nd-process small,.nd-verified small{display:block;color:var(--gold);font:700 .72rem ui-monospace,monospace}
.nd-process strong,.nd-verified strong{display:block;font:1.65rem var(--display);margin:.3rem 0}
.nd-disk{height:6.4rem;display:grid;place-items:center;background:linear-gradient(#40342b,#2c241f);border-radius:50% / 22%;position:relative;font:.85rem ui-monospace,monospace}
.nd-disk::before{content:'';position:absolute;inset:0 0 auto;height:40%;border-radius:50%;background:#58483b}.nd-disk span{z-index:1}
.nd-disk::after{content:'';position:absolute;top:50%;left:-2.5rem;right:-2.5rem;border-top:2px dashed #e8b85a;z-index:-1}.nd-disk{isolation:isolate}
.nd-verified{background:#18221c;border-color:#375241}.nd-verified small{color:var(--sage)}
.nd-review main:has(.nd-landing){max-width:none;margin:0;padding:0}.nd-review body:has(.nd-landing) .nd-sidebar,body:has(.nd-landing) .nd-sidebar,body:has(.nd-landing) .nd-garland{display:none}
.nd-landing{max-width:100rem;margin:0 auto;position:relative}.nd-landing img{width:100%;height:auto;display:block}
.nd-landing nav{position:absolute;left:6.6%;right:10%;bottom:4.7%;display:flex;gap:1.35rem;align-items:center}
.nd-review .nd-landing nav a{font-weight:650;color:#fff6e8;background:#231912;border-radius:2rem;padding:.6em 1.35em;font-size:clamp(.75rem,1.15vw,1.17rem)}
.nd-review .nd-landing nav a:first-child{background:#bd4c48;text-decoration:none}
.nd-landing-back{display:block;text-align:center;padding:.75rem}
.nd-review .plot{background:linear-gradient(to bottom,#1e1918 50%,#2b1d1b 50%);border-color:#59453c}
.nd-review .plot-point:hover,.nd-review .plot-point:focus-visible{outline:2px solid var(--paper);outline-offset:3px}

.nd-review{--display:'Instrument Serif','Times New Roman',serif}
.nd-review .nd-sidebar nav{display:block;margin:0;padding:0;background:none}
.nd-review .nd-sidebar h2{display:block;text-align:left;margin:1.3rem .75rem .2rem}
.nd-review .nd-sidebar a{display:block;float:none;width:auto;box-sizing:border-box;margin:0}
.nd-review .nd-sidebar .nd-brand{font-size:1.65rem}
.nd-review .nd-hero h1{font-size:clamp(3.1rem,4.35vw,4.3rem)}
.nd-review .nd-hero>p{flex:0 1 27rem}
.nd-review .nd-coverage{margin-top:1.25rem}
.nd-review .nd-brief h2,.nd-review .nd-seal-chart h2{font-size:2.25rem}
.nd-featured h2{font-size:clamp(1.9rem,2.6vw,2.3rem)}
.nd-envelope i{white-space:nowrap;overflow-wrap:normal;font-size:clamp(.55rem,1.5vw,1.35rem)}
.nd-featured .nd-envelope i{font-size:.83rem}
.nd-review .nd-card.nd-time-machine,.nd-review .nd-card.nd-proof,.nd-review .nd-card.nd-brief{background:var(--card)}
.nd-phase-chart{margin:1.25rem 0;padding:1rem;background:var(--ink);border:1px solid var(--line);border-radius:.65rem}
.nd-phase-chart figcaption{font-weight:700}.nd-phase-chart p{margin:.25rem 0;color:var(--muted)}
.nd-phase-chart :is(ol,ul){list-style:none;padding:0}
.nd-phase-key{display:flex;flex-wrap:wrap;gap:.35rem 1rem}
.nd-phase-key li{display:flex;gap:.35rem;align-items:center}.nd-phase-key span{display:inline-block;width:.75rem;height:.75rem;border-radius:.2rem}
.nd-phase-bars li{display:grid;grid-template-columns:minmax(9rem,1fr) minmax(0,3fr) auto;gap:.6rem;align-items:center;margin:.65rem 0}
.nd-phase-bars strong{font-variant-numeric:tabular-nums;white-space:nowrap}
.nd-phase-track{display:flex;height:.85rem;background:var(--line);border-radius:.35rem;overflow:hidden}
.nd-phase-detect{background:var(--gold)}.nd-phase-replay{background:var(--sage)}.nd-phase-verify{background:var(--coral)}
@media(max-width:500px){.nd-phase-bars li{grid-template-columns:minmax(0,1fr) auto}.nd-phase-track{grid-column:1/-1;grid-row:2}}

.nd-review .nd-chart-panel{background:var(--card);border:1px solid var(--line);border-radius:1rem;padding:1.1rem 1.45rem}
.nd-chart-panel .nd-plot-header{display:flex;flex-wrap:wrap;align-items:center;gap:.65rem;justify-content:space-between}
.nd-review .nd-plot-header h2{font:700 .75rem/1.5 ui-monospace,monospace;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);margin:0}
.nd-plot-header [role=group]{display:flex;flex-wrap:wrap;gap:.35rem}
.nd-plot-header button{border:1px solid var(--line);border-radius:2rem;padding:.45rem .75rem;cursor:pointer;font:700 .8rem ui-monospace,monospace}
.nd-plot-header button small{color:var(--muted);font:inherit}
.nd-plot-header button[aria-pressed=true]{background:var(--paper);color:var(--ink)}
.nd-review .surprise-chart{margin:1.5rem 0 .7rem}
.nd-review .surprise-chart figcaption{display:none}
.nd-review .plot{margin-top:1.1rem;height:clamp(16rem,33vw,29rem);background:linear-gradient(to bottom,transparent var(--zero-y),#57312636 var(--zero-y)),repeating-linear-gradient(90deg,#372b2638 0 1px,transparent 1px 14.28%),#1e1918}
.nd-review .plot-point[data-featured]{outline:2px solid var(--paper);outline-offset:3px}
.nd-review .plot-point[data-outside-axis]{border-radius:0;clip-path:polygon(0 50%,100% 0,100% 100%);outline:none}
.nd-review .plot-point[data-outside-axis]:focus-visible{clip-path:none}
.nd-chart-data{margin-top:1.3rem}
.nd-stop-preview{font:.8rem/1.3 system-ui,sans-serif;color:var(--muted)}
.nd-event-stats .nd-card:first-child{background:#291e1a;border-color:#614139}
.nd-event-stats .nd-value small{font:.55em var(--display)}
.nd-review .nd-sidebar .nd-brand::after,.nd-review .nd-light::after{content:'';display:inline-block;width:1.65rem;height:.84rem;margin-left:.55rem;background:radial-gradient(circle at 46% 64%,#ca5551 0 12%,transparent 14%),radial-gradient(ellipse at 30% 53%,#5d8c70 0 25%,transparent 27%),radial-gradient(ellipse at 68% 37%,#4b785e 0 25%,transparent 27%);transform:rotate(-8deg)}
.nd-review .nd-light{position:relative}
.nd-review .nd-light::after{position:absolute;right:.9rem;top:.35rem;width:2.6rem;height:1.4rem}
body:has(.nd-landing) .nd-snow{display:none}
.nd-snow{position:fixed;inset:0;pointer-events:none;z-index:3;opacity:.38;background:radial-gradient(circle at 22px 57px,#fff7e6 0 1.2px,transparent 2px) 0 0/233px 173px,radial-gradient(circle at 85px 137px,#fff7e6 0 1.4px,transparent 2px) 0 0/347px 239px,radial-gradient(circle at 170px 71px,#fff7e680 0 .6px,transparent 2px) 0 0/227px 271px}
@media(prefers-reduced-motion:no-preference){.nd-snow{animation:nd-snow-drift 2s ease-out both}@keyframes nd-snow-drift{from{transform:translateY(-14px);opacity:.15}to{transform:none;opacity:.38}}}
@media(prefers-reduced-motion:reduce){.nd-snow{display:none}}
@media(max-width:760px){.nd-review .nd-sidebar nav{display:flex}.nd-review .nd-sidebar h2{display:none}.nd-review .nd-plot-header button{padding:.4rem .52rem}.nd-snow{display:none}}
.nd-review .nd-sidebar .nd-mobile-nav{display:none}
.nd-review :is(a,button,summary,input,select):focus-visible{outline:2px solid var(--gold);outline-offset:3px}
@media(max-width:760px){
.nd-review .nd-sidebar .nd-desktop-nav{display:none}
.nd-review .nd-sidebar .nd-mobile-nav{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.25rem}
.nd-mobile-nav details{display:contents}
.nd-mobile-nav :is(a,summary){display:flex;align-items:center;justify-content:center;min-height:44px}
.nd-mobile-nav summary{cursor:pointer;color:var(--paper);border-radius:.6rem}
.nd-mobile-nav details[open] summary{background:#2d2421}
.nd-mobile-nav summary[aria-current]{box-shadow:inset 0 -2px var(--gold)}
.nd-mobile-nav .nd-mobile-extra{grid-column:1/-1;display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}
.nd-mobile-nav details:not([open]) .nd-mobile-extra{display:none}
.nd-mobile-nav .nd-mobile-extra a{text-align:left;justify-content:flex-start}
}
@media(max-width:980px){.nd-review .nd-coverage{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:760px){
.nd-review main{padding-top:1.35rem}
.nd-review .nd-hero h1{font-size:clamp(3.3rem,10vw,4.2rem)}
.nd-sealed-intro{grid-template-columns:1fr}.nd-sealed-intro .nd-envelope{width:min(75%,17rem);margin:1rem auto}
.nd-review .nd-time-machine .nd-stepper{grid-template-columns:1fr;text-align:left;gap:.85rem}
.nd-time-machine .nd-stepper::before{top:.5rem;bottom:.5rem;left:.75rem;width:2px;height:auto}
.nd-review .nd-time-machine .nd-stepper a{grid-template-columns:1.7rem 1fr;justify-items:start;padding:0;column-gap:.65rem}
.nd-stepper .nd-stop{grid-row:span 2;width:1.35rem;height:1.35rem}
.nd-proof-flow{grid-template-columns:1fr;margin:1rem 0;gap:1rem}.nd-disk{width:8rem;margin:auto}.nd-disk::after{display:none}
.nd-landing nav{position:static;justify-content:center;flex-wrap:wrap;padding:.5rem}
}
@media(max-width:360px){.nd-featured .nd-card{padding:1rem}.nd-featured .nd-envelope{right:.7rem}.nd-sealed-intro .nd-countdown span{min-width:4.5rem}}
@media(prefers-reduced-motion:no-preference){
.nd-festive .nd-featured,.nd-festive .nd-proof,.nd-festive .nd-time-machine,.nd-festive .nd-seal-chart{animation:nd-arrive .55s ease-out both}
@keyframes nd-arrive{from{opacity:.5;transform:translateY(8px)}to{opacity:1;transform:none}}
.nd-advent:hover{transform:perspective(20rem) rotateY(-12deg);transition:transform .2s}
}

"""


from nightdesk.review_polish_style import POLISH_STYLE  # noqa: E402

STYLE += POLISH_STYLE + '''
.nd-review [data-quiet-toggle]{padding:.55rem .7rem;color:var(--paper);background:transparent;border:1px solid var(--line);border-radius:.55rem;font:inherit;cursor:pointer}
.nd-review .nd-desktop-nav [data-quiet-toggle]{margin:.7rem .6rem 0}
.nd-review .nd-mobile-extra [data-quiet-toggle]{grid-column:1/-1;min-height:44px;margin-top:.35rem}
html[data-quiet] body.nd-review :is(.nd-snow,.nd-garland,.nd-treat){display:none!important}
html[data-quiet] body.nd-review :is(.nd-festive,.nd-living-cover) *{animation:none!important;transition:none!important}
html[data-review-background] body.nd-review :is(.nd-festive,.nd-living-cover) *{animation-play-state:paused!important}
'''

DISPLAY_SCRIPT = """
<script>
(() => {
  const root = document.documentElement;
  const key = 'night-desk.quiet-display.v1';
  const controls = [...document.querySelectorAll('[data-quiet-toggle]')];
  let enabled = false;
  try { enabled = localStorage.getItem(key) === '1'; } catch {}
  function sync() {
    root.toggleAttribute('data-quiet', enabled);
    for (const button of controls) {
      button.hidden = false;
      button.setAttribute('aria-pressed', String(enabled));
    }
  }
  for (const button of controls) button.addEventListener('click', () => {
    enabled = !enabled;
    try { localStorage.setItem(key, enabled ? '1' : '0'); } catch {}
    sync();
  });
  window.addEventListener('storage', event => {
    if (event.key !== key && event.key !== null) return;
    enabled = event.newValue === '1';
    sync();
  });
  const more = document.querySelector('.nd-mobile-nav details');
  more?.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || !more.open) return;
    event.preventDefault();
    more.open = false;
    more.querySelector('summary').focus();
  });
  function syncVisibility() { root.toggleAttribute('data-review-background', document.hidden); }
  document.addEventListener('visibilitychange', syncVisibility);
  syncVisibility();
  sync();
})();
</script>
"""



def display_time(value):
    local = datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(ZoneInfo("America/New_York"))
    return f"{local:%a %b} {local.day} · {local:%I:%M %p}".replace("· 0", "· ") + " ET"


def sidebar(active="", *, sections=True):
    groups = [("Today", (("review.html", "Tonight"), ("morning-brief.html", "Morning brief"),
                         ("earnings-week.html", "Earnings week"))),
              ("Research", (("replays.html", "Earnings replays"), ("sealed.html", "Sealed before release"),
                            ("compare.html", "Compare events"))),
              ("Trust", (("ask.html", "Ask Night Desk"), ("proof.html", "Proof on Archil")))] if sections else []
    def link(href, label):
        current = ' aria-current="page"' if href == active else ""
        return f'<a href="{href}"{current}>{label}</a>'

    quiet_toggle = '<button type="button" data-quiet-toggle aria-pressed="false" hidden>Reduce decorations</button>'
    links = []
    for title, pages in groups:
        links.append(f"<h2>{title}</h2>")
        links.extend(link(href, label) for href, label in pages)
    mobile = ""
    if sections:
        more = (("morning-brief.html", "Morning brief"), ("sealed.html", "Sealed before release"),
                ("compare.html", "Compare events"), ("proof.html", "Proof on Archil"), ("ask.html", "Ask Night Desk"))
        current = ' aria-current="true"' if any(href == active for href, _ in more) else ""
        mobile = (
            '<nav class="nd-mobile-nav" aria-label="Night Desk navigation">'
            + link("review.html", "Tonight") + link("earnings-week.html", "Week") + link("replays.html", "Replays")
            + f'<details><summary{current}>More</summary><div class="nd-mobile-extra">'
            + "".join(link(href, label) for href, label in more) + quiet_toggle + "</div></details></nav>"
        )
    return ('<a class="nd-skip" href="#nd-main">Skip to content</a><aside class="nd-sidebar">'
            '<a class="nd-brand" href="hero.html">Night Desk</a>'
            f'<nav class="nd-desktop-nav" aria-label="Night Desk navigation">{"".join(links)}{quiet_toggle if sections else ""}</nav>{mobile}</aside>')


def festive_decoration(festive):
    return '<div class="nd-garland" aria-hidden="true"></div><div class="nd-snow" aria-hidden="true"></div>' if festive else ""


def document(title, content, active, *, festive=False, script="", extra_style="", leading_style=""):
    decoration = festive_decoration(festive)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{escape(title)} · Night Desk</title>{FAVICON}'
            f'<style>{leading_style}{STYLE}{extra_style}</style></head><body class="nd-review"><div class="{"nd-festive" if festive else ""}">'
            f'{decoration}{sidebar(active)}<main id="nd-main" tabindex="-1">{content}</main></div>{script}{DISPLAY_SCRIPT}</body></html>')
