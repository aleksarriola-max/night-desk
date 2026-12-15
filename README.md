# Night Desk

**An overnight earnings research desk powered by Archil.** Fresh workers mount the same disk, check SEC filings and earnings estimates, and verify the changes against archived sources. In the morning, follow the companies you care about, read the sourced brief, and prepare for their next earnings calls.

**[Open Night Desk](https://aleksarriola-max.github.io/night-desk/)** · **[Watch the final demo](https://youtu.be/1DMFyiuaKAo)** · **[See Proof on Archil](https://aleksarriola-max.github.io/night-desk/review/proof.html)** · **[Run it locally](#reproduce-the-review-locally)**

Built for the Archil Holiday Hackathon · `#ArchilHolidayHack` `#Archil`

## Try the daily research flow

The public app opens without an account. Watchlists stay in the browser and can be exported as JSON.

1. **Follow Micron.** Choose **Set up my desk**, then **Follow Micron Technology**. Select **Open my Morning Brief** to see the view filtered to the companies you follow. [Open your desk](https://aleksarriola-max.github.io/night-desk/review/review.html#your-desk) · [Morning Brief](https://aleksarriola-max.github.io/night-desk/review/morning-brief.html)
2. **Prepare for its earnings call.** In Earnings Week, open the issuer announcement, switch between Eastern and device time, or download the visible calls as a calendar file. Choose **Prepare for Micron** to try a hypothetical EPS around the sealed guidance reference. The lab shows the historical sample size and omits a range when there are too few comparable cases. [Earnings Week](https://aleksarriola-max.github.io/night-desk/review/earnings-week.html) · [Micron Scenario Lab](https://aleksarriola-max.github.io/night-desk/review/sealed.html#micron-lab)
3. **See what happened after past earnings.** Compare EPS surprise with next-close returns, switch to Nasdaq-relative returns, and open a replay to see what was known at each point in time. [Compare events](https://aleksarriola-max.github.io/night-desk/review/compare.html)

## What Archil proved

| Check | Observed result |
| --- | --- |
| Reader recovery on Archil | Two independent readers kept seeing the previous brief during an interrupted publication. A fresh microVM and the Archil S3 API observed the replacement after recovery. A second trial reproduced the result on a disposable disk. [Proof](https://aleksarriola-max.github.io/night-desk/review/proof.html#reader-visibility) · [Repeat run](https://github.com/aleksarriola-max/night-desk/actions/runs/49218427533) |
| Production Pages recovery | The December 12 brief stayed available during the failed deployment. Pages verified the recovered December 14 brief 7.40 seconds after the recovery deployment request. This measures the first verified Pages response. [Proof](https://aleksarriola-max.github.io/night-desk/review/proof.html#production-brief-recovery) · [Recovery receipt](https://github.com/aleksarriola-max/night-desk/actions/runs/49380754186) |
| Production turn with zero changes | A manually dispatched Night Shift published updated run status while keeping the same complete brief. The publication workflow distinguishes scheduled runs so their receipts can be identified directly. [Run receipt](https://github.com/aleksarriola-max/night-desk/actions/runs/49381024620) · [Published status](https://aleksarriola-max.github.io/night-desk/review/nightly-state.json) |
| Incremental work | The same corpus was run with one and four workers, with and without changes. The receipt gives reuse, reprocessing, and phase timings for both configurations. [Incremental workload receipt](https://aleksarriola-max.github.io/night-desk/review/proof.html#incremental-workload-sweep) |
| Micron checkpoint forks | Two separate Archil forks started from the same checkpoint and evaluated hypothetical EPS above and below the reference. The original pre-release seals remain pinned. [Checkpoint receipts](https://aleksarriola-max.github.io/night-desk/review/proof.html#micron-checkpoint-forks) |

## How it works with Archil

1. A fresh Archil microVM mounts the durable disk and collects or recovers dated source documents.
2. The research pipeline normalizes the inputs and verifies material claims against retained evidence. The disk retains the corpus, snapshots, seals, briefs and rebuildable SQLite index.
3. A publication journal gates the visible state. While an interrupted write remains staged, readers continue to resolve the previously committed brief. The retry completes recovery and makes the replacement visible.
4. The static frontend renders the verified outputs. The review can be rebuilt from pinned public evidence without an Archil account, and CI checks the package and captures it in Chromium. Review, staging and public promotion have separate gates. [Operations and release verification](docs/REVIEW_RELEASE.md)

<details>
<summary>Design references</summary>

![Night Desk cover design](docs/img/hero.png)

| Replay a release | Sealed before Micron reports |
|---|---|
| ![NVDA Q3 FY2027 replay design](docs/img/replay.png) | ![Micron seal design](docs/img/sealed.png) |
| **Compare EPS surprises and returns** | **Proof on Archil** |
| ![Compare events design](docs/img/compare.png) | ![Proof on Archil design](docs/img/proof.png) |

[Tonight design](docs/img/tonight.png)

</details>

## Reproduce the review locally

The source ZIP contains the pinned research inputs. Pages records its exact tested revision in the public bundle manifest. [Source on main](https://github.com/aleksarriola-max/night-desk/tree/main) · [Source ZIP](https://codeload.github.com/aleksarriola-max/night-desk/zip/refs/heads/main) · [Public bundle manifest](https://aleksarriola-max.github.io/night-desk/review/bundle-manifest.json)

The local build below serves the same routes and includes both recovery receipts,
the historical comparison and the pinned Micron seals.

The daily workspace uses one [shared browser script](scripts/review_workspace.js)
for watchlists, research filters and calendar actions. The build names that file from its content and
verifies it in the package alongside the evidence. The experimental runners
and browser-test harness are used to verify the product and generate receipts.

The [75-second Proof-first recording](DEMO.md#proof-first-recording) shows what
readers saw during recovery and follows Micron from the watchlist into the lab.
The [earlier 21-case recording](DEMO.md#recorded-hackathon-submission) follows
NVIDIA Q3 FY2027 and has its own pinned source and bundle.

The current collection has 53 cases. It includes two AMD quarters in line with
consensus and two Micron quarters where a smaller-than-guided loss coincided with
a falling share price. The AMD Q4 FY2023 and Q3 FY2026 consensus values are re-derived in CI from retained
extracts with source timestamps and original response hashes. The review
page also marks the retained Interactive Brokers primary reference for
NVIDIA Q4 FY2025. The separate Newsquawk reference remains the input to the
comparative study and is checked against its dated PDF. The current checkout
can build an offline review with
both pinned Micron receipts from the source tree without a GitHub sign-in or Archil
credentials.

```bash
python -m pip install -r requirements.txt
python scripts/build_replays.py out/judge-current --local --with-pinned-seals
python -m http.server 8000 --bind 127.0.0.1 --directory out/judge-current
```

Open [the local landing page](http://127.0.0.1:8000/hero.html) while the server is running. This build checks the seals against the pinned
registry and recomputes their ranges from the exact training versions. Run
`python scripts/replay_bundle.py verify out/judge-current --seal-registry examples/upcoming/verified-seals.json --require-training`
to repeat that check. The Actions run checks the public receipt copies against the objects
restored directly from Archil and includes the independent SEC, price and transcript
receipts.

Open `out/judge-current/compare.html` for the local comparison. The chart and table
share filters, including the EPS reference source. The table shows both
stock and benchmark-relative returns. Each chart point links to the market
evidence. The page address records the filters so a link on the same hosted
site or extracted bundle reopens that view. The CSV includes the matching
events, estimate method, source URLs, timestamps, returns and replay hashes.
The table also includes absolute EPS surprises for nonpositive
references. The CI bundle adds
verified source receipts, the two real seals restored from Archil, and a
file manifest. From the project directory, check an extracted bundle with
`python scripts/replay_bundle.py verify path/to/extracted-bundle`. The verifier
checks file hashes and recomputes the archived coverage counts against the
replay inputs and the included receipts. New bundles also carry the exact
case inputs and research checkpoint specifications so the verifier can
recompute the replay stages, walk-forward results, research checkpoints
and any completed sealed scenario outcomes offline. For the hackathon bundle, pass
`--seal-registry examples/upcoming/verified-seals.json` to require the exact
archived Micron receipts shown in the demo.


```
$ nightdesk run --site
# Night Desk brief — 2026-12-11
## What changed
### NVDA — NVIDIA CORP
- NVDA 10-Q filed 2026-12-09 changes Item 1A (Risk Factors) versus the 10-Q filed 2026-08-26:
  98 new, 5 reworded, 24 dropped paragraphs (of 124). [corpus/NVDA/filings/0001045810-26-000101.txt:L2258] [corpus/NVDA/filings/0001045810-26-000075.txt:L2069]
...
### Earnings setups (reporting within 30 days)
- ORCL surprise history over the last 8 prints: median +4.8%, IQR -0.7% to +8.3%; beat 5, missed 3.
  Realistic EPS range around consensus from its own history: 1.88 to 2.05 (n=8; not a forecast). [earnings/ORCL/history.jsonl:L1-L8]
```

## Query it, research it, hand it to an agent

```bash
python -m nightdesk.cli query "SELECT ticker, filed, buy_usd FROM v_insider_buys"   # read-only SQL over the disk's SQLite index
python -m nightdesk.cli packet NVDA                                                # one company: dossier, trails, filings, insiders, claims, file:line refs
claude mcp add night-desk -- python -m nightdesk.cli mcp                           # let Claude Code / Codex research the disk (no API key; see AGENTS.md)
```

The SQLite index is rebuilt from the append-only files whenever they change; the files remain the source of truth. Queries run inside an Archil exec with the database opened read-only.

## Why this needs Archil (and what breaks without it)

The insight is **change detection over a compounding corpus**, not "AI summarizes filings". That only works if state survives between runs, and the agent that runs each night has no memory of its own (in the demo it is a fresh GitHub Actions VM).

| Without the Archil disk | With it |
|---|---|
| Nothing to diff a new 10-Q against: the previous one is gone | Immutable filing text from every prior night sits on the disk, so Item 1A is compared paragraph by paragraph |
| Consensus-estimate **revision trail** cannot exist: free sources only expose today's number | Each change is a snapshot file; the trail grows every night and cannot be recovered later |
| Evidence pointers would rot (files change or vanish) | Corpus files are immutable or append-only, so `file:line` keeps resolving and hashes keep matching |
| "Nothing changed" is unprovable | A second run leaves the research corpus and archived briefs byte-identical while recording coverage in the run log |
| Fetching 20 companies serially in one process | The watchlist is sharded across parallel `disk.exec()` microVMs, each with the same disk mounted |

How Archil is used, precisely:

- **Durable disk** (`archil.create_disk`): holds the corpus, snapshots, notebooks, briefs, a SQLite index, the Python dependencies (installed once into `/mnt/archil/.pylib`) and the code itself (`/mnt/archil/app`).
- **Serverless tool calls** (`disk.exec(..., stream=True)`): every fetch, diff, verification and commit runs *inside* a Firecracker microVM with the disk mounted at `/mnt/archil`. The local CLI is only an orchestrator. It uploads code and reads results through the disk's S3-compatible object API (`put_object` / `get_object`), which keeps exec calls to about 9 per night.
- **Parallelism**: `fetch-filings` and `fetch-earnings` each fan out across shards of the watchlist, one microVM per shard.
- **Checkpoint forks**: the Micron experiment forks one paused Archil sandbox into separate above- and below-guidance scenarios. The scheduled night shift uses fresh exec microVMs. [Fork and recovery evidence](docs/ARCHIL_BENCHMARK.md)

## Scale and reliability (measured on real data)

| Run | Tickers | Time | Result |
|---|---|---|---|
| Cold, scratch disk | 100 (98 on EDGAR) | 476 s | 560 filings, 646 Form 4s, 35 verified changes, 0 fetch errors |
| Warm, nothing new | 100 | 82 s | `No changes`, research artifacts unchanged |
| Manual dispatch on main | 20 | 17.1 s | No verified changes. [Run record](https://github.com/aleksarriola-max/night-desk/actions/runs/48932637253) |
| Isolated CLI verification on Archil | 1 | 22.9 s live, 9.3 s repeat | 30 verified changes on the live run. The repeat preserved six archived files byte for byte. [Run record](https://github.com/aleksarriola-max/night-desk/actions/runs/48996655183) |

The first two rows use `scripts/scale_test.py`; Archil usage stayed at $0.00 on the Developer plan. Design choices that make a long overnight job safe: a per-exec time budget (an exec is capped at 5 minutes, so big shards stop cleanly and defer the rest to further rounds), a 1.5 requests/second limiter per microVM (6 combined with 4 shards; SEC asks for under 10), one patient retry for failed tickers, a failure budget (the run saves a preview and exits non-zero without archiving a brief if more than 25% of tickers fail), and an honest coverage line in every brief.

## What the backtest says (and does not say)

Use `nightdesk backtest --point-in-time --json` for a capture-aware
walk-forward audit. It only trains on earlier prints observed by midnight
Eastern at the start of the held-out earnings date. The output counts events
skipped for insufficient observed history. Outcomes use the latest archived
provider version. The default backtest is retrospective and may incorporate
provider revisions made after a scored event.


`nightdesk backtest` replays the history-only part of the stated setup rules over 358 real prints on the 20-ticker disk, judging each print using only the prints before it:

| Verdict from history alone | Prints | Beat rate | 95% interval |
|---|---|---|---|
| conservative (Rule 1) | 172 | 88% | 82-92% |
| mixed (Rule 3) | 85 | 87% | 78-93% |
| high (Rule 2) | 2 | n/a: too few to say | |
| unreliable (flagged as uninformative) | 99 | 62% | 52-71% |
| all prints | 358 | 80% | 76-84% |

Honest reading: beating the consensus is the norm for this watchlist (80% of prints), "conservative" lifts that by about 8 points, and Rule 2 almost never fires, so it should not be trusted yet. The rules are descriptive, not a trading signal. Windows overlap, revisions are not tested (past trails are not on the disk) and the watchlist is selected, so the intervals are optimistic. We publish this rather than a flattering number.

## Quickstart

```bash
pip install -r requirements.txt            # just the archil SDK locally
export ARCHIL_API_KEY=key-...              # console.archil.com/api-keys
export ARCHIL_REGION=aws-us-east-1
export SEC_CONTACT=you@example.com         # SEC fair-access User-Agent; sent only as an exec env var, never stored on the disk

python -m nightdesk.cli init               # creates the disk, installs deps onto it, sets the default 20-ticker watchlist
python -m nightdesk.cli run --site         # the whole night shift; opens out/site/index.html
```

| Command | What it does |
|---|---|
| `nightdesk init [--watchlist MSTR,AAPL,...]` | create/find the disk, install deps once, resolve tickers to CIKs |
| `nightdesk run [--site] [--shards 4] [--dry]` | fetch filings and estimates in parallel microVMs, diff, verify, write |
| `nightdesk --disk nightdesk-demo run --as-of YYYY-MM-DD --seed-estimates 7` | prepare a date-filtered historical seed on a separate disk, with optional labeled Yahoo estimate backfill |
| `nightdesk brief [file]` | print the latest archived brief |
| `nightdesk dossier NVDA` | print a company's living notebook |
| `nightdesk status` | disk, watchlist, run log, Archil usage |
| `nightdesk verify` | re-verify **every** archived claim against the disk as it is now |
| `nightdesk site [--brief latest]` | build the read-only static page (see `DESIGN.md`) |
| `--disk NAME` (global) | use another disk (e.g. a scratch demo disk) |

A nightly run is automated by `.github/workflows/nightly.yml` (add `ARCHIL_API_KEY` and `SEC_CONTACT` as repo secrets). The runner is a blank VM each time; the disk is the memory. The Actions summary shows execution status, publication outcome, and coverage for each source. The detailed brief can be expanded below those results.

The [source integration workflow](.github/workflows/source-integration.yml)
refreshes the earnings calendar each weekday at 12:25 UTC. It checks existing
calls against issuer announcements, looks for newly announced calls and
stores the calendar candidate, its source check report and the verified review
site. To inspect the candidate in the app, download the calendar review artifact,
serve the extracted directory with the local server command above, and open
`earnings-week.html`. Transcript
source checks share this workflow on Tuesdays and when the workflow is launched
manually. The workflow stores review artifacts. A public calendar update
requires promoting the verified candidate through the release process.

## How a night works

```mermaid
flowchart LR
  CLI[nightdesk run<br/>local orchestrator] -->|put_object: code| D[(Archil disk<br/>/mnt/archil)]
  CLI -->|N parallel exec| F[fetch-filings<br/>EDGAR to immutable corpus]
  CLI -->|N parallel exec| E[fetch-earnings<br/>yfinance to snapshots]
  CLI -->|1 exec| N[night: diff, claims, brief,<br/>VERIFY, commit]
  F --> D
  E --> D
  N --> D
  D -->|get_object: brief| CLI
```

1. **fetch-filings** (shards): EDGAR submissions API → new 8-K / 10-K / 10-Q text stored immutably at `corpus/<T>/filings/<accession>.txt` (block-aware HTML→text so line numbers are stable), indexed in `index.jsonl`; XBRL company facts appended to `facts.jsonl`. Polite: identified User-Agent and a 1.5 req/s limiter per microVM (6 req/s combined across the default 4 shards, comfortably under SEC's 10 req/s guideline; it is an overnight job, so it is deliberately unhurried).
2. **fetch-earnings** (shards): Yahoo consensus, next earnings date, Yahoo's own estimate-trend table and the quarterly history. A new snapshot file is written **only when something changed**, so the revision trail is a clean list of real moves.
3. **night** (one exec): *diff* (what is new since the last verified brief) → *analyze* (surprise statistics, ranges, revision direction; plain Python, the model never computes) → *write* (deterministic templates, **no LLM anywhere at runtime**) → *verify* → *commit* (notebook, claims ledger, state, SQLite index).

### What it detects

| Signal | How |
|---|---|
| New filings, with 8-K item tags | EDGAR item codes; high-signal items (1.02, 1.03, 2.04, 2.06, 3.01, 4.01, 4.02, 5.01, 5.02) are called out |
| Rewritten risk language | Item 1A paragraphs of a new 10-K/10-Q vs the previous same-form filing: new / reworded / dropped |
| Silent restatements | The same XBRL concept and period reported with a different value in a later filing (stock-split rescaling is filtered out) |
| Consensus moves, date moves | Snapshot vs the last **briefed** snapshot; rounding noise ignored, slow drift accumulates |
| New earnings prints | Reported vs consensus; plus **our own ledger**: the consensus *we had on disk* before the print |
| Earnings setup | Own surprise history (median, IQR, beat rate, n), an EPS range around consensus, revision direction, and a rule-based verdict |

### The verifier (the part that makes it trustworthy)

Each claim carries evidence pointers `{path, line, sha256 of that line}` (filings also a whole-file hash) and a `data` block. Before anything reaches the brief, the verifier:

1. re-opens each pointed line and checks its hash,
2. **re-derives** the claim from the files (re-runs the risk-language diff, recomputes the restatement percentage from the two fact lines, recomputes surprise statistics and the verdict from the history rows cited),
3. **drops** any claim that fails. It is never softened, and the brief says how many were dropped.

`nightdesk verify` runs this over every claim ever archived. Edit one character in a stored filing and it fails and names the claim (`scripts/e2e.py` does exactly that).

### Earnings setup rules (stated, not a score)

1. *Conservative*: n ≥ 6, beat rate ≥ 75%, median surprise ≥ +3%, and consensus not cut.
2. *High*: the last two prints missed, or beat rate ≤ 40%, and consensus not raised.
3. Otherwise *mixed*. If estimates are near zero or change sign, or n < 4, or the distribution is very wide, the history is declared **not informative** and no range is shown.

The range is the consensus moved by the company's own interquartile surprise. It is descriptive statistics over at most 8 quarters, never a forecast, and nothing here is a recommendation to buy or sell.

## Disk layout

```
/mnt/archil
├── corpus/<T>/filings/<accession>.txt    immutable filing text
├── corpus/<T>/index.jsonl                append-only: form, date, items, sha256 per filing
├── corpus/<T>/facts.jsonl                append-only XBRL facts (11 concepts)
├── earnings/<T>/snapshots/<ts>.json      consensus snapshots, written only on change (the revision trail)
├── earnings/<T>/history.jsonl            append-only: estimate vs reported per quarter
├── notebook/<T>.md                       the living dossier, appended per run with evidence
├── briefs/<date>.md                      archived briefs;  briefs/claims.jsonl  every verified claim
├── index.sqlite  state.json  runs.jsonl  watchlist.json
├── app/*.py                              the code that runs inside the microVMs
└── .pylib/                               yfinance + bs4, installed once
```

## Tests

```bash
pip install pytest beautifulsoup4 && python -m pytest tests -q
python scripts/e2e.py                             # real EDGAR + Yahoo + a scratch Archil disk: seed, live run, no-change run (research artifacts byte-identical), tamper test
```

## Measured on the real thing

- First 20-ticker night (cold disk, includes installing dependencies): **2 min 7 s**; later nights: **7–20 s**.
- About **9 exec calls** per night at the default 4 shards (plus 1 for `verify`/`site`). At Archil's $0.05 per 1,000 tool calls that is a fraction of a cent.
- The 20-company corpus after the first night is **3 MB** (130 filings, 5,293 XBRL facts); the dependencies add 26 MB.
- The scheduled watchlist covers 20 tickers. The 100-ticker cold and warm runs in the scale table used an isolated scratch disk. Each shard saves progress per filing so a later run can resume incomplete work.

## Data sources and honest limits

- **SEC EDGAR** (official, free): 8-K, 10-K, 10-Q and amendments in full text, plus Form 4 insider filings (surfaced only for open-market purchases of $100k or more; sales are mostly plans and tax withholding, so they are not surfaced). Item 2.02 filings also archive same-accession HTML exhibits of type EX-99.x, with source URL, document hash, and text path in the research packet. The verify command also detects altered or missing exhibit files. Proxy statements, image-only text, and exhibits outside that scope are not imported. A diff cannot see what a filing omits.
- **Yahoo Finance via `yfinance`** (unofficial): consensus, dates, reported EPS. It can be wrong, stale (e.g. some "next earnings" dates are stale and are ignored when in the past) or blocked. The filings core works without it. Revision history *before our first snapshot* is Yahoo's own trend table, labeled as such, and the demo seed uses it openly.
- **Restatement flags are candidates**, not conclusions: they include legitimate reclassifications.
- **Small samples**: ranges use at most 8 quarters; the brief always shows n. Percent surprises are meaningless around zero (for example fair-value accounting at MSTR), so no range is shown there and percentages are suppressed.
- The first night after adding a ticker reports only the last 7 days; older material is marked seen silently so the first brief is not a wall of text.
- Not investment advice.

## Hackathon checklist

1. Built on Archil: disk + parallel serverless `exec` microVMs (this README, the video).
2. Public repo with this README.
3. Demo video: see `DEMO.md`.
4. X draft with `@archildata`, `#ArchilHolidayHack` and `#Archil` in [the demo guide](DEMO.md).

MIT licensed. Code, design and brief were built during the hackathon window.

## Earnings-event replay

Use the [research workflow](RESEARCH_WORKFLOW.md) for a complete analyst exercise.

The bundled NVDA Q3 FY2027 case is a reconstruction from public observations.
The prior comparison is NVIDIA management guidance, with availability set
conservatively to midnight after the dated Q2 release. The 8-K acceptance
timestamp is the observable release boundary used in this replay. The market
window uses the regular-session Close column for November 17 and 18.

```bash
python -m nightdesk.cli replay examples/nvda-fy27q3.json --as-of 2026-11-17T16:00:00-05:00
python -m nightdesk.cli replay examples/nvda-fy27q3.json --as-of 2026-11-17T16:20:51-05:00
python -m nightdesk.cli replay examples/nvda-fy27q3.json --as-of 2026-11-18T16:00:00-05:00
python -m nightdesk.cli replay examples/nvda-fy27q3.json
```

The four commands show the setup, reported results, next-session close, and call review.
The transcript review uses a conservative day-after-print cutoff, because the
exact publication time of the Q3 transcript was not captured. The output includes source URLs, table locators, and the hash of
the curated input. This command currently runs locally from that input. The
price change covers the full window, which can include other news. The Nasdaq Composite is the descriptive benchmark. Relative performance is the
stock price return minus the index price return over the same regular closes.
The Argus estimate is displayed as a non-GAAP analyst reference. The return study uses
the separate, dated Newsquawk consensus reference across Q1, Q2 and Q3. For Q3, the
public Newsquawk calendar provides the expected EPS and the study assumes an adjusted basis.
The replay displays this assumption alongside the source.

For a browser walkthrough, generate the linked stages and open
`out/replay/index.html`. Each page contains only the observations for its cutoff.

```bash
python -m nightdesk.cli replay examples/nvda-fy27q3.json --site out/replay
```

To rehearse with an existing Archil disk, pin the case once and then use its
printed SHA-256 from a separate process. The remote engine rehashes the case
before using it and evaluates every phase inside the mounted disk's exec.

```bash
CASE_SHA=$(python -m nightdesk.cli --disk nightdesk-demo replay examples/nvda-fy27q3.json --pin)
python -m nightdesk.cli --disk nightdesk-demo replay "$CASE_SHA" --from-disk --site out/replay
```

### Walk-forward return study

```bash
python -m nightdesk.cli return-study examples/nvda-fy27q3.json
```

Supply additional case files to compare each issuer's historical return range
with ranges conditioned on whether adjusted EPS beats its dated reference.
Both approaches use the middle 50% of observed relative returns. The
historical baseline uses all eligible prior cases, and the conditional method
uses the matching scenario. Cases enter training only after their outcome
was known and only before the target cutoff. The study uses only prior cases for the same issuer and benchmark with matching
EPS basis, EPS adjustment policy, estimate method, market window and price basis. Cases without these
cohort fields are ineligible.

A range requires eight eligible observations. Scores compare both methods on
the same folds and show interval hits, width and absolute median-prediction
error averaged across folds (mean absolute error). A conditional result grades
the range for the scenario that happened; it does not predict which scenario
will happen. The bundled NVDA events yield zero paired folds and no range. The chronology and scoring regression uses synthetic fixtures.

The final stage links to both downloadable JSON files. Recompute the recorded
observations and metrics from the exact input with the verifier below.

```bash
python -m nightdesk.cli replay out/replay/input.json --verify out/replay/replay.json
```

This checks agreement with the curated case. The source links and table or
page locators are the evidence for reviewing the observations themselves.

### Transcript evidence

The scheduled workflow looks up AMD transcripts on the issuer's results index
and checks ten reviewed pages from Q4 FY2023 through Q4 FY2024.
It also checks a page of Micron's prepared
remarks from each of Q3 and Q4 FY2026. The Micron rows use the recorded
verification time. The review also links third-party transcripts of Micron's
separate analyst calls and compares management's answers on capacity spending.
Verification against the original webcast audio remains pending.
The plan in `examples/nightly-transcript-plan.json`
pins the PDF, extracted page and matching passage by SHA-256.
When the publisher changes a document, Night Desk records the failed
verification and keeps the previously archived receipt available. Temporary HTTP
failures on the publisher index and PDF downloads get a bounded retry. A final
HTTP failure includes its status code in the run report. The
nightly site and run report show the transcript stage and its coverage.

For a transcript PDF you are authorized to use, the optional
`transcript-check` command checks the cited page and emits a receipt with
the source URL, availability timestamp, and hashes for the document, page
text, and matched passage. It does not print the transcript text. Keep the
source PDF and your evidence text out of the public repo unless licensed for
redistribution. Supply the actual availability time or record a conservative
cutoff if the exact time was not captured.

```bash
pip install '.[transcripts]'
python -m nightdesk.cli transcript-check call.pdf --source https://example.com/call.pdf --available-at 2026-11-19T00:00:00-05:00 --page 8 --evidence evidence.txt
```

The NVDA replays cover Q1, Q2 and Q3 FY2027. All three exceeded the
management revenue guidance midpoint and the dated Newsquawk adjusted EPS
consensus. NVDA rose in the Q2 window and fell in the Q1 and Q3 windows.
Q1 and Q2 are eligible prior events for the Q3 scenario. Q2 through Q4 FY2026 are also included. Their adjusted EPS excludes stock-based compensation, so the FY2027 scenarios exclude those events. The Q3 FY2026 estimate uses the publisher's dated weekly PDF. Its creation metadata predates the issue week, and the case uses the end of the issue's first day as a conservative availability convention.

After verifying the replay bundles, build a single comparison page:

```bash
python -m nightdesk.cli compare-replays out/replay-q1/replay.json out/replay-q2/replay.json out/replay/replay.json --output out/compare.html
```

The Archil PR workflow packages the curated replay collection and the comparison
in one artifact. Run `python scripts/build_replays.py out/replay --local` to rebuild the replay pages locally. Open `review.html` in the CI package after unzipping for the comparison, scenario study, and verification receipts.
The SEC receipts verify the Eastern acceptance time displayed in EDGAR against the stored release checkpoint. This is the filing acceptance time. The SEC does not give a first-publication timestamp for the filing content. The market receipt checks that the two quoted sessions are adjacent in the Nasdaq Composite series. The embedded consensus receipts identify the exact EPS observation and timestamp
used at the cutoff. Five articles expose publication timestamps. The three
weekly PDFs expose creation timestamps, which is recorded separately from the
replays' issue-date availability convention. AMD and Broadcom Q3 FY2025 add two peer issuers to the historical NVIDIA cohort. Both exclude equity compensation from adjusted EPS. The pooled reference has too few events to estimate a range.

### Recovering an interrupted publication

The local build above includes the recorded Archil experiment. Open
[Proof → What did the reader see?](http://127.0.0.1:8000/proof.html#reader-visibility)
to expand the brief served during the fault and the brief served after recovery.
The [original receipt](docs/evidence/brief-reader-visibility.json) and
[repeat receipt](docs/evidence/brief-reader-visibility-repeat.json) contain the
full hashes and sampled read times. The build validates both receipts. This
offline check uses the recorded evidence and requires no Archil credentials.

To collect new observations, configure an Archil API key for a disposable
environment and run the same experiment as the
[reader-recovery CI job](.github/workflows/ci.yml):

```bash
python scripts/check_brief_reader_visibility.py out/reader-recovery.json --temporary-pilot-disk
```

The experiment uses a synthetic filing and a temporary Archil disk. Compare
the previous, staged and recovered hashes before comparing times. Recovery
times measure the first completed probe that returned the new brief, including
transport and, for the mounted reader, microVM startup.

#### Recover a journaled run

An exclusive directory on the Archil disk serializes publication. A journal
records the research files and state before changes are attempted. Catchable
errors restore those files immediately. If an exec is terminated abruptly,
confirm through Archil that the publishing exec has ended, then remove only
the empty `.night-publish` directory on that disk and rerun the shift.
Leave `.night-publish.json` in place: the next writer uses it to restore the
previous state before rebuilding the brief. Run `nightdesk verify` after the retry.


### Historical seeds and point-in-time replays

Start a historical seed on an empty named disk, separate from the default
live disk. Retrying the same cutoff is allowed until that disk runs live.
By default historical seeding skips Yahoo earnings. The optional
`--seed-estimates` flag deliberately uses Yahoo's retrospective trend data
and does not establish independent point-in-time provenance. Use the
`replay` command with a pinned, sourced case for publication-grade
cutoff and availability checks.

To ask for the conditional ranges **before** the Q3 release, pass a target
case and any eligible observations of prior events:

```bash
python -m nightdesk.cli return-scenarios examples/nvda-fy27q3.json examples/nvda-fy27q1.json examples/nvda-fy27q2.json
```

The target's EPS reference is read at its cutoff. The tool never uses its
realized surprise or return to choose a scenario. It shows both scenarios
and the source hashes of the prior cases considered. With the bundled input
there are two eligible prior events, both beats. Both ranges remain unavailable.

Replay schema 2 requires an explicit accounting basis on EPS observations
and checks dollars per share independently. The older schema 1 remains
readable for legacy cases.

The downloaded CI bundle includes `bundle-manifest.json` with the tested
commit, pull-request head, run URL, and a SHA-256 inventory. Unzip the
artifact and verify it with:

```bash
python scripts/replay_bundle.py verify path/to/unzipped-bundle
```

Compare the manifest with the copy from the linked GitHub Actions run.
The manifest detects changes relative to that copy; it is not a signature.


A new-print claim credits a prior estimate to Night Desk only when the
capture predates the print date and the source is not a retrospective seed.
Snapshots keep a separate actual observation timestamp, while old live
snapshots remain readable using their original capture timestamp. A missing
Yahoo EPS estimate is reported as unavailable.

To make a checked transcript citation available in the issuer's
`nightdesk packet`, add `--register-ticker NVDA --fiscal-quarter 2027Q3`
to `transcript-check` and select the existing Archil disk with `--disk`.
The receipt is stored under its content hash, and repeating the same input
uses the same key. The disk receives the metadata and hashes only.

The NVIDIA cases pin the regular-session start and end timestamps and link
to the exchange calendar. The replay validates the configured before-open
or after-close timing and uses the same endpoints for equity and benchmark.
When using raw prices through a split, supply a sourced split factor;
already adjusted closes cannot be adjusted again.

The walk-forward report also checks an external pooled baseline when
enough comparable events exist across at least two other issuers. It keeps
the pooled comparison on the same folds for all three models and reports
the underlying case hashes. The bundled NVIDIA events alone cannot support
this comparison. The CI artifact includes the resulting `return-study.json`.

If the publish response is interrupted, confirm the exact archived attempt
by passing the local report and the same disk used by the night shift.

```bash
python -m nightdesk.cli --disk nightdesk check-run out/run-report.json
```

The command reads the Archil log and prints the matching record, including
whether a brief was written and its path. When the log includes a response
hash, the command checks that response on Archil. It also compares populated
report fields, including publication and coverage, with the matching log row.
Older runs can still be
confirmed through the log. If the shift exceeded the coverage
budget, it can confirm the separate hold receipt without treating the
preview as a published brief. Exit code 1 indicates that the
archive could not confirm the attempt. A pending publication journal can
mean that a writer is still running or that recovery is needed after it exits.
The command leaves the disk and the
local report untouched. For a committed attempt with an archived response,
add `--restore-to out/restored-run` to write a new report, Markdown brief and
site into a new directory. The command verifies the archived response hash
before rebuilding the files.

In GitHub Actions the report also records the event type, commit and run
link. Use the event field to distinguish scheduled runs from manual or PR
verification runs.

The local night-shift runner writes `out/run-report.json` with elapsed time
and failures per source. A missing shard response counts as incomplete
coverage for each ticker without a confirmed result. Explicitly skipped
sources remain visible in the report.

The CI bundle's `market-close-receipt.json` contains four NVDA closes captured
from ChartExchange and four Nasdaq Composite closes captured from FRED. CI
recomputes the returns from the pinned rows. Run
`python scripts/check_market_closes.py` to repeat the live source check.

### Capture a scenario before a future announcement

Use `nightdesk seal-scenarios TARGET.json HISTORY.json ...` with an existing
Archil disk and an upcoming event. The target requires `ticker`, `quarter`,
`benchmark`, and the `study_cohort` fields used in the curated replay cases.
It also requires `scheduled_release` with an ISO 8601 `at` and a public HTTPS
`url`, plus `eps_reference` with `available`, `value`, `unit`, `basis`,
`url` and `locator`. Use a scheduled release time with a UTC offset and
a dated EPS source. No reported results are needed.

A fresh Archil exec checks the submitted scenario hash and records when it
observed the packet. Capture stops once the scheduled release time has
arrived or if the estimate is still unavailable. The receipt records the
provided schedule and the runtime timestamp. The clock check does not
establish the actual release time independently. CI exercises new captures
with a synthetic target and restores the demo's real Micron seals by digest
from `examples/upcoming/verified-seals.json`. Rebuilding the review package
keeps those timestamps and inputs tied to the video.

For a Micron release already ingested by the night shift, derive the EPS
from the archived EX-99.1. The case records EDGAR acceptance as its timing
source and includes the archive path, document hash and EPS line reference. Reconciliation with
`--verify-on-disk` re-extracts the adjusted EPS from the same archive and
checks that the replay preserved the earnings release metadata.

```bash
nightdesk --disk NAME prepare-micron-release SEAL.json --output RELEASE.json
nightdesk --disk NAME reconcile-scenario SEAL.json RELEASE.json --release-only --verify-on-disk
```

The command finds the archived SEC exhibit for the sealed fiscal quarter.
If multiple committed exhibits match, supply the chosen accession after
`SEAL.json` to identify the source explicitly.

Immediately after the announcement, add `--release-only` to verify the EPS
surprise and identify the realized EPS scenario with just the official release
and pre-release inputs. This mode returns `market_not_evaluated` and supplies
no return or range coverage verdict.
To include this stage in an existing review bundle, run
`python scripts/restore_review_seals.py BUNDLE --release-only RELEASE.json`,
then regenerate `review.html` and the manifest with
`python scripts/replay_bundle.py create BUNDLE --review-page`. The bundle
verifier reconstructs each release-stage receipt from the embedded input.
For Micron, the bundle also includes the SEC manifest and the archived exhibit
text. The verifier checks the exhibit hash and re-extracts its EPS before
accepting the release input.
When the exhibit contains a distinct GAAP diluted EPS highlight, the receipt
reports it with its own line citation. Only the adjusted diluted EPS is
compared with the sealed adjusted EPS reference.
The receipt also records reported revenue in USD billions when a unique
revenue highlight can be extracted from the exhibit.
The review page links to each cited line in an offline evidence page. The
verifier rebuilds those excerpts from the archived exhibit text.

For an after-close Micron release, capture the equity closes from the public
monthly history and the Nasdaq Composite closes from FRED.

```bash
python -m pip install -e '.[market]'
python scripts/capture_micron_market.py RELEASE.json --output MARKET.json --documents-dir MARKET-SOURCES
python scripts/capture_micron_market.py RELEASE.json --output MARKET.json --documents-dir MARKET-SOURCES --verify
```

The capture waits for both prices and requires data for the first subsequent
published Nasdaq session. When an intervening weekday has no index value,
Nasdaq's published calendar must independently confirm that the market was
closed. The capture retains that calendar document with the quote documents.
If the exchange site rejects the command-line request, download the original
[Nasdaq schedule HTML](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule?lang=en)
and supply it with `--calendar-document`.
When capture reads the calendar, it uses any listed early close and rejects
conflicting time overrides. Otherwise the close defaults to 16:00 Eastern.
For an early-close week, supply the official schedule with `--calendar-document`
or specify the close with `--release-close` or `--next-close`.
The combined review builder validates the closing window against Nasdaq's
schedule and keeps that source with the review. Use a saved copy of the
official HTML if the publisher blocks direct access.

```bash
python scripts/advance_micron_review.py release out/micron-release
python scripts/advance_micron_review.py market out/micron-market --calendar-document NASDAQ-SCHEDULE.html
```

The release review stays available while the next close or its market data
is pending. The market stage publishes its own directory after verification.

Keep `MARKET-SOURCES` alongside the receipt. The verification command checks
each document hash and reconstructs the receipt, including the four close
values and any intervening closures, without a network connection.

After independently capturing the stock and benchmark closes, use
`nightdesk complete-market-replay RELEASE.json MARKET.json --market-documents MARKET-SOURCES --output OUTCOME.json`.
With `--market-documents`, the command verifies the receipt before writing the
outcome. The flag is optional for manually sourced receipts.
The market JSON carries `ticker`, `benchmark`, a replay-format `window`,
`sources.equity.url` and `sources.benchmark.url`, the four dated close
values under `source_rows`, and `intervening_closed_weekdays` from the
market calendar. Use the close date recorded in each window endpoint.
The completed replay preserves the seal cutoff separately from the first
market observation.

After the announcement and the next regular close, run
`nightdesk reconcile-scenario SEAL.json OUTCOME.json --verify-on-disk`.
For a Micron outcome built from the archived SEC exhibit and captured prices,
append `--market-receipt MARKET.json --market-documents MARKET-SOURCES` to
reconstruct the outcome from both sets of sources before scoring the scenario.
A successful reconciliation includes `checked_market_documents: true`.
To include the verified market stage in a review bundle, run
`python scripts/restore_review_seals.py BUNDLE --release-only RELEASE.json --market-receipt MARKET.json --market-documents MARKET-SOURCES`,
then regenerate the review page and manifest. An offline verifier with
`pip install -e '.[market]'` can rederive both outcomes from the packaged
release inputs, market receipt and document hashes.
Add `--additional-seal OTHER-SEAL.json` to evaluate both of the pinned Micron
scenarios against a single release or market outcome. The command returns one
result per seal in argument order. Each result records the shared outcome hash,
its own EPS threshold and the range available in that seal.
Supply the official release time and source, reported diluted adjusted EPS,
and the completed stock and benchmark closes in the outcome replay. The
command uses the estimate embedded in the seal. It refuses an outcome if
Archil observed the packet after the actual release or if the issuer,
quarter, benchmark or study cohort differs. It reports whether the observed
relative return landed in the selected sealed range when a range was
available. The optional disk check matches both archived objects by bytes.

### Test a specified EPS-surprise threshold

Use `--minimum-surprise-pct 10` with `return-scenarios` and `return-study`
to compare returns after adjusted EPS beats a positive estimate by at
least 10% with returns below that threshold. The comparison uses the
source EPS values directly, so a surprise of exactly 10% qualifies.
Ranges still require the same minimum comparable history. To record that
rule in a prospective seal, include `"surprise_threshold_pct": "10"` in
the target input. Reconciliation uses the rule stored in the seal.

Each scenario can report both `stock_range_pct` for the stock's own
close-to-close move and `range_pp` for its return after subtracting the
Nasdaq Composite move. The two ranges use the same pre-release grouping
rules and have their own sample counts. The study scores each outcome in
its own units on matching folds. A sealed scenario records any available
ranges and can check both after the event.
