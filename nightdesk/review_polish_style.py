"""Styles for the design-fidelity blocks in scripts/review_polish.py."""
POLISH_STYLE = """
.nd-treat{display:inline-block;width:var(--s);height:var(--s);vertical-align:middle;flex:none}.nd-treat svg{width:100%;height:100%;display:block;overflow:visible}
@media(prefers-reduced-motion:no-preference){.nd-steam{animation:nd-steam 3s ease-in-out infinite;opacity:0}.nd-steam-2{animation-delay:1.4s}
@keyframes nd-steam{0%{opacity:0;transform:translateY(4px)}50%{opacity:.6}100%{opacity:0;transform:translateY(-6px)}}
.nd-bob{animation:nd-bob 4s ease-in-out infinite}@keyframes nd-bob{50%{transform:translateY(-6px) rotate(4deg)}}
.nd-lid{animation:nd-lid 3.4s ease-in-out infinite}@keyframes nd-lid{70%,90%,100%{transform:none}80%{transform:translateY(-7px)}}
.nd-review main>*{animation:nd-rise .7s cubic-bezier(.2,.7,.2,1) both}.nd-review main>*:nth-child(2){animation-delay:.08s}.nd-review main>*:nth-child(3){animation-delay:.16s}.nd-review main>*:nth-child(4){animation-delay:.24s}.nd-review main>*:nth-child(5){animation-delay:.32s}.nd-review main>*:nth-child(n+6){animation-delay:.4s}
@keyframes nd-rise{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
.nd-bar i{animation:nd-grow .7s cubic-bezier(.2,.7,.2,1) var(--d,0s) both}@keyframes nd-grow{from{transform:scaleY(0)}}
.nd-rev-track i{animation:nd-growx .9s cubic-bezier(.2,.7,.2,1) .4s both}@keyframes nd-growx{from{transform:scaleX(0)}}
.nd-door-open .nd-door-front{animation:nd-door 2.4s cubic-bezier(.4,.1,.2,1) .8s both}@keyframes nd-door{0%,15%{transform:perspective(700px) rotateY(0)}70%,100%{transform:perspective(700px) rotateY(-86deg)}}}
.nd-up{color:var(--sage)}.nd-down{color:var(--coral)}.nd-small{font-size:.82rem}.nd-inline{font:1.1rem var(--display)!important;color:var(--muted)}
.nd-hand{font:500 1.45rem/1.15 'Caveat','Segoe Print',cursive;color:var(--gold);margin:0;transform:rotate(-1.5deg)}
.nd-review .nd-status.nd-state-quiet{color:var(--paper);border-color:#4a3d36;background:#1e1918}
.nd-review .nd-status.nd-state-partial{color:var(--gold);border-color:#6b5232;background:#2a2016}
.nd-revs{list-style:none;margin:.6rem 0 0;padding:0}
.nd-rev{display:grid;grid-template-columns:4.5rem 8rem minmax(0,1fr) 5.5rem auto;gap:1rem;align-items:center;padding:.7rem 0;border-top:1px solid var(--line);font-family:ui-monospace,monospace;font-size:.88rem}
.nd-rev-track{position:relative;height:.5rem;border-radius:1rem;background:#2a2220;display:block}.nd-rev-track i{position:absolute;top:0;bottom:0;border-radius:1rem;transform-origin:left}
.nd-rev-track i.down{background:#a24441;transform-origin:right}.nd-rev-track i.up{background:#5f8f6a}
.nd-quiet{display:flex;gap:1rem;align-items:center;padding:1rem;border-radius:.8rem;background:#171210;border:1px solid var(--line);margin-top:.8rem}.nd-quiet p{margin:0}
@media(max-width:760px){.nd-rev{grid-template-columns:3.5rem minmax(0,1fr) auto}.nd-rev-track,.nd-rev .nd-stamp{display:none}}
.nd-review button.nd-stamp{background:transparent;cursor:pointer}
.nd-drawer::backdrop{background:#0008}
.nd-drawer{position:fixed;inset:0 0 0 auto;margin:0;width:min(30rem,100%);height:100%;max-width:none;max-height:none;padding:0;color:var(--paper);background:#1a1513;border:0;border-left:1px solid #3a2f2a;box-shadow:-30px 0 60px #0008;overflow:auto;box-sizing:border-box}
@media(prefers-reduced-motion:no-preference){.nd-drawer[open]{animation:nd-slide .35s cubic-bezier(.2,.7,.2,1)}@keyframes nd-slide{from{transform:translateX(100%)}}}
.nd-drawer header{display:flex;justify-content:space-between;align-items:center;padding:1rem 1.3rem;border-bottom:1px solid var(--line)}
.nd-drawer header button{min-width:44px;min-height:44px;border-radius:50%;border:1px solid var(--line);cursor:pointer;font-size:1.1rem}
.nd-drawer-body{padding:1.3rem}.nd-path{font:600 .8rem ui-monospace,monospace;color:var(--paper);word-break:break-all}
.nd-lines{font:500 .82rem/1.6 ui-monospace,monospace;background:#14110f;border:1px solid var(--line);border-radius:.7rem;padding:.6rem .6rem .6rem 3.2rem;color:#5c5350}
.nd-lines .nd-ghost i{display:block;height:.45rem;margin:.55rem 0;border-radius:1rem;background:#2a2220}.nd-lines .nd-hit{background:#ca555124;border-left:3px solid #ca5551;padding:.3rem .5rem;color:var(--paper)}
.nd-lines code{white-space:pre-wrap;word-break:break-all}
.nd-drawer dl{display:grid;grid-template-columns:auto 1fr;gap:.3rem 1rem;font:500 .8rem ui-monospace,monospace;color:var(--muted)}.nd-drawer dd{margin:0;color:var(--paper)}
.nd-ok{color:var(--sage);font-size:.88rem}
.nd-math{border-radius:.8rem;background:#14110f;border:1px solid var(--line);padding:.8rem 1rem;margin:.7rem 0}.nd-math small{display:block;font:700 .7rem ui-monospace,monospace;letter-spacing:.1em;text-transform:uppercase;color:var(--muted)}
.nd-math code{display:block;margin-top:.4rem;font-size:.95rem}.nd-math-rel{background:#2a1f1b;border-color:#5a3a33}
.nd-replay-headline{margin-top:1.3rem}.nd-review .nd-call-card{margin:1rem 0}
.nd-call-head{display:flex;justify-content:space-between;align-items:baseline}.nd-call-pair{display:grid;grid-template-columns:1fr auto 1fr;gap:1rem;align-items:center;margin-top:1rem}
.nd-review .nd-page{display:block;border-radius:.8rem;background:#14110f;border:1px solid var(--line);padding:1rem;text-decoration:none;color:var(--paper)}
.nd-page small{display:block;font:700 .72rem ui-monospace,monospace;color:var(--muted)}.nd-page b{display:block;font:400 2.8rem/1.1 var(--display);margin:.3rem 0}.nd-page span{font-size:.85rem;color:#cdbfae}
.nd-review .nd-page-new{background:#16201b;border-color:#2c4235}.nd-page-new b,.nd-page-new small{color:var(--sage)}.nd-call-pair i{color:var(--gold);font-style:normal;font-size:1.5rem}
.nd-notes header{display:flex;justify-content:space-between;align-items:flex-end;margin-top:2rem}.nd-notes h2{margin:0}
.nd-tag{display:inline-block;padding:.25rem .7rem;border-radius:2rem;font:700 .72rem ui-monospace,monospace;letter-spacing:.06em}
.nd-tag.nd-sage{background:#24332a;color:var(--sage)}.nd-tag.nd-coral{background:#3a1f1f;color:var(--coral)}.nd-tag.nd-gold{background:#2a2220;color:var(--gold)}.nd-tag.nd-blue{background:#1f2a33;color:#a8bbd9}
.nd-note p{font-size:1.02rem;line-height:1.6}
.nd-abstain{display:flex;gap:1rem;align-items:flex-start;border-color:#6b5232!important;background:#2a2016!important}
.nd-abstain-icon{flex:none;display:grid;place-items:center;width:2.2rem;height:2.2rem;border-radius:50%;border:2px solid var(--gold);color:var(--gold);font:700 1.1rem ui-monospace,monospace}
.nd-abstain h3{margin:0 0 .3rem;font-size:1.9rem}
.nd-hero-actions{display:flex;gap:.6rem;flex-wrap:wrap}
.nd-legend{display:flex;flex-wrap:wrap;gap:1.2rem;font-size:.85rem;color:var(--muted);margin:1.2rem 0}.nd-legend span{display:flex;gap:.45rem;align-items:center}
.nd-sw{display:inline-block;width:.7rem;height:.7rem;border-radius:2px}.nd-up-bg{background:#5f8f6a}.nd-down-bg{background:#a24441}
.nd-issuer{margin-top:1rem;animation-delay:var(--d)}.nd-issuer header{display:flex;flex-wrap:wrap;justify-content:space-between;gap:1rem;align-items:center}
.nd-issuer header>div:first-child{display:flex;gap:.8rem;align-items:center}.nd-issuer h2{margin:0;font-size:1.9rem}
.nd-ticker{padding:.35rem .6rem;border-radius:.45rem;background:var(--paper);color:var(--ink);font:700 .9rem ui-monospace,monospace}
.nd-issuer-stats{display:flex;gap:1.3rem;font-size:.85rem;color:var(--muted)}.nd-issuer-stats b{font:400 1.45rem var(--display);color:var(--paper)}.nd-issuer-stats b.nd-down{color:var(--coral)}.nd-issuer-stats b.nd-up{color:var(--sage)}
.nd-strip{display:flex;gap:.35rem;overflow-x:auto;padding:.9rem 0 .4rem;scrollbar-width:thin;scrollbar-color:#3a2f2a transparent}
.nd-review .nd-qt{flex:1 0 4rem;min-width:4rem;display:flex;flex-direction:column;align-items:center;gap:.35rem;padding:.5rem .2rem;border-radius:.6rem;border:1px solid transparent;text-decoration:none;color:var(--paper);font:600 .68rem ui-monospace,monospace;position:relative}
.nd-review .nd-qt:hover{background:#2a2220;border-color:#3a2f2a}.nd-review .nd-featured-q{background:#2a2016;border-color:#6b5232}
.nd-dot{display:inline-block;width:.6rem;height:.6rem;border-radius:50%;border:1.5px solid var(--muted);box-sizing:border-box}.nd-dot-beat{background:var(--gold);border-color:var(--gold)}.nd-dot-none{border-style:dashed}
.nd-bar{position:relative;display:block;width:1.5rem;height:6rem}.nd-bar::before{content:'';position:absolute;left:-1.2rem;right:-1.2rem;top:3rem;height:1px;background:#4a3d36}
.nd-bar i{position:absolute;left:0;right:0;border-radius:3px}.nd-bar i.nd-up{bottom:3rem;background:#5f8f6a;transform-origin:bottom}.nd-bar i.nd-down{top:3rem;background:#a24441;transform-origin:top}
.nd-bar i.nd-none{top:2.75rem;height:.5rem;background:repeating-linear-gradient(45deg,#3a2f2a 0 3px,#2a2220 3px 6px)}
.nd-steps ol{list-style:none;padding:0;margin:1rem 0 0;display:grid;gap:.9rem}.nd-steps li{display:grid;grid-template-columns:2.1rem 1fr;gap:.8rem}
.nd-steps li>span{display:grid;place-items:center;width:2.1rem;height:2.1rem;border-radius:50%;background:#2a2220;border:1px solid var(--line);color:var(--gold);font:600 .8rem ui-monospace,monospace}
.nd-steps small{font:700 .75rem ui-monospace,monospace;color:var(--gold)}.nd-steps p{margin:.2rem 0 0}
.nd-gift-card{display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;gap:.8rem}
.nd-advent-cal header{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:.6rem}.nd-advent-cal h2{margin:0;font-size:2rem}
.nd-advent-cal ol{list-style:none;padding:0;margin:1rem 0 0;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:.7rem}
.nd-door{position:relative;min-height:9.5rem;border-radius:.8rem;overflow:hidden;background:#1e1918;border:1px solid var(--line)}.nd-door-open,.nd-door-sealed{border-color:#6b5232}
.nd-door-inside{position:absolute;inset:0;padding:.8rem .8rem .8rem 1.6rem;display:flex;flex-direction:column;justify-content:flex-end;gap:.3rem;background:radial-gradient(circle at 50% 35%,#f7dc9a33,transparent 70%),#2a2016}
.nd-door-inside small{font:700 .7rem ui-monospace,monospace;color:var(--gold)}.nd-door-inside b{font:700 .95rem ui-monospace,monospace}
.nd-door-front{position:absolute;inset:0;box-sizing:border-box;padding:.8rem;display:flex;flex-direction:column;justify-content:space-between;background:#3a2622;transform-origin:left center;backface-visibility:hidden}
.nd-door-sealed .nd-door-front{background:#3b2a20}.nd-door-front small{font:700 .7rem ui-monospace,monospace;letter-spacing:.1em;color:#cdbfae;text-transform:uppercase}
.nd-door-front b{font:400 3rem/1 var(--display)}.nd-door-front span{font:700 .72rem ui-monospace,monospace}
.nd-door-front::after{content:'';position:absolute;top:0;bottom:0;right:24%;width:6px;background:#ca5551d9}
.nd-door-sealed .nd-door-front::before{content:'';position:absolute;right:.7rem;top:.7rem;width:1.4rem;height:1.4rem;border-radius:50%;background:#c99a44;box-shadow:inset 0 0 0 3px #a87e34;z-index:1}
.nd-door>a{position:absolute;inset:0;z-index:2}.nd-door>a:focus-visible{outline:3px solid var(--gold);outline-offset:-4px;border-radius:.8rem}
.nd-door [data-door-empty]{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
@media(max-width:760px){.nd-advent-cal ol{grid-template-columns:1fr 1fr}}
.nd-ww table{width:100%;border-collapse:collapse;margin-top:.6rem}.nd-ww td{padding:.7rem .8rem .7rem 0;border-top:1px solid var(--line);vertical-align:top;font-size:.92rem}.nd-ww td:first-child{color:var(--muted);width:45%}
.nd-review main table{border-collapse:collapse;margin:.8rem 0}.nd-review main table caption{text-align:left;color:var(--muted);font-size:.85rem;padding-bottom:.4rem}.nd-review main table th,.nd-review main table td{padding:.45rem .9rem .45rem 0;text-align:left;border-bottom:1px solid var(--line)}
.nd-review main table thead th{font:700 .7rem ui-monospace,monospace;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.nd-review details>summary{cursor:pointer;color:var(--gold);font-weight:600;padding:.3rem 0}
.nd-review .nd-disk{height:7.5rem}.nd-review .nd-disk span{margin-top:1.4rem}
.nd-agent{grid-template-columns:minmax(0,1.6fr) minmax(0,1fr)!important}@media(max-width:1000px){.nd-agent{grid-template-columns:1fr!important}}
.nd-chat{display:flex;flex-direction:column;gap:1rem}.nd-msg{line-height:1.65}.nd-msg-user{align-self:flex-end;max-width:80%;padding:.9rem 1.1rem;border-radius:1rem 1rem .3rem 1rem;background:#2a2220}
.nd-toolcall{border-radius:.7rem;background:#14110f;border:1px solid var(--line);padding:.7rem .9rem;font:500 .8rem/1.6 ui-monospace,monospace;color:#cfd8d0}.nd-toolcall b{color:var(--gold)}.nd-toolcall code{display:block;color:var(--muted);margin-top:.3rem;white-space:pre-wrap}
.nd-tools{list-style:none;padding:0;margin:.6rem 0 0}.nd-tools li{padding:.7rem 0;border-top:1px solid var(--line)}.nd-tools b{font:600 .85rem ui-monospace,monospace;color:var(--gold)}.nd-tools p{margin:.3rem 0 0;font-size:.9rem;color:#cdbfae}
@media(max-width:760px){.nd-setup{grid-template-columns:3.5rem minmax(0,1fr)}.nd-setup em{grid-column:2;justify-self:start}.nd-call-pair{grid-template-columns:1fr}.nd-call-pair i{display:none}.nd-issuer-stats{gap:.8rem}}
.nd-agent pre{white-space:pre-wrap;word-break:break-word}.nd-sign{display:flex;align-items:center;gap:1rem;margin-top:1rem}
.nd-paper{background:var(--paper)!important;color:#14110f;border:0!important;box-shadow:0 30px 70px #0007;position:relative}
.nd-paper .nd-label{color:#a24441}.nd-paper .nd-rev,.nd-paper .nd-setup,.nd-paper h3,.nd-paper .nd-rev b,.nd-paper .nd-rev span,.nd-paper .nd-setup span{color:#14110f}.nd-paper h3{margin:1.6rem 0 .3rem;font-size:1.5rem}.nd-paper h2{color:#14110f}.nd-paper .nd-muted{color:#6f6560}.nd-paper .nd-rev{border-color:#e3d9c6}.nd-paper .nd-rev-track{background:#e3d9c6}
.nd-review .nd-paper .nd-stamp{color:#a24441;border-color:#d99a96}.nd-paper .nd-up{color:#326644}.nd-paper .nd-down{color:#a24441}
.nd-paper>.nd-treat{position:absolute;right:-1.4rem;top:-1.6rem;transform:rotate(14deg)}
.nd-setup{display:grid;grid-template-columns:4.5rem minmax(0,1fr) auto;gap:1rem;align-items:baseline;padding:.6rem 0;border-top:1px solid #e3d9c6;font-size:.92rem}
.nd-setup b{font-family:ui-monospace,monospace}.nd-setup em{font-style:normal;font:600 .75rem ui-monospace,monospace;padding:.2rem .55rem;border-radius:2rem;background:#14110f;color:var(--paper)}
"""
POLISH_STYLE += """
.nd-review .nd-card{position:relative}.nd-corner-treat{position:absolute;right:1rem;top:-1.2rem;transform:rotate(10deg)}
.nd-table-fold{margin-top:1.5rem}.nd-review main>.nd-card+.nd-card,.nd-review main>section+section{margin-top:1rem}.nd-table-fold>summary{font-size:1rem}
@media(max-width:980px){.nd-paper>.nd-treat{right:1rem;top:-1.4rem;--s:52px!important;transform:none}}
"""
