# Night Desk roadmap: from hackathon entry to the reference for evidence-first overnight research

## Done (v1.0)
- Archil disk as the agent's memory; fetch, diff, verify and commit all run inside Firecracker exec microVMs.
- EDGAR filings + XBRL facts + risk-language diffs + restatement candidates; Yahoo consensus with its own revision ledger; Form 4 open-market buys.
- Evidence-first: every claim carries `file:line` + hashes; a verifier re-derives numbers and drops (never softens) failures; tamper test.
- Idempotent (a quiet night writes nothing), coverage-honest (a data outage is a stated gap, a failure budget fails the run), rate-limited for SEC fair access.
- SQLite query layer, research packets, and an MCP server so Claude Code / Codex can research the disk with no API key.
- CI (offline tests) and a scheduled night-shift GitHub Action; 30 tests; real-data e2e.

## Shipped after v1.0 (Dec 12)
- **Belief ledger:** `beliefs.jsonl` records what each dossier believed; a changed setup is flagged against the earlier line.
- **EPS basis cross-check:** Yahoo reported EPS vs SEC XBRL GAAP diluted EPS for the matching quarter (uses data already on the disk; no 8-K exhibit scraping).
- **Risk-language themes:** nine deterministic keyword families on new paragraphs, re-derived by the verifier.
- **Backtest:** `nightdesk backtest` with intervals. Finding: Rule 1 lifts the beat rate about 8 points over an 80% base; Rule 2 almost never fires.
- **Guardrail gate:** `scripts/guard.sh` (compile, 43 tests including schema, no-advice language lint and coverage-honesty contracts, secret scan) runs in CI and before every commit.

## Next (ordered by value)
1. ~~Entity memory.~~ (shipped as the belief ledger) Per-company "what I believed last quarter" snapshots, so the brief can say "this contradicts the Nov 3 dossier line". Needs only append-only notes + hashes.
2. **Second primary source.** Replace Yahoo-only consensus risk with a cross-check (company earnings-date press release 8-K Item 2.02 is already on the disk: compare reported EPS in the filing text against Yahoo's reported value and flag disagreements).
3. **Language-change taxonomy.** Classify risk-factor additions (litigation, going-concern, customer concentration, cybersecurity, tariffs) by deterministic keyword families with evidence lines; keep it rule-based so it stays verifiable.
4. **Insider clusters.** Flag 2+ distinct insiders buying within 30 days; add 13D/13G and 8-K 5.02 officer-change context.
5. **Scale proof.** 100-ticker and 500-ticker runs with measured time, request counts and Archil usage published in the README.
6. **Published brief page.** Optional GitHub Pages deploy of the site artifact (off by default: it is a public page).
7. **Agent workflows.** Ready-made Claude Code / Codex prompts and a nightly "research pass" where the agent reads the brief via MCP and writes questions into `research/` notes that cite evidence.
8. **Self-hosted fonts and accessibility audit** of the brief page (WCAG AA, keyboard filter chips, reduced motion).
9. **Backtest harness.** Replay (`--as-of`) across past quarters to measure how often flagged setups preceded misses, reported with honest sample sizes.

## What would make this the reference in its field
- **Provenance as a product feature.** Most research agents give fluent text; this one gives claims you can re-derive. Keep every new signal under the same contract: evidence line, hash, re-derivation, drop on failure.
- **Honest failure.** Publish coverage gaps and data-source limits in every brief. Never fill silence with plausible text.
- **Reproducibility.** Anyone can clone the repo, create a disk, replay a past date with `--as-of`, and get the same claims.
- **Boring reliability.** Fair-access SEC behavior, retries with back-off, atomic writes, idempotent runs, a CI that runs on every push.
- **Open method.** The rules (surprise IQR range, setup verdict) are written in the brief itself, so a skeptic can disagree with a rule rather than a black box.
