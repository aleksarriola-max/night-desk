# Working with the Night Desk disk (for AI agents)

Night Desk keeps its memory on an Archil disk. You can research it with the agent you already use (Claude Code, Codex)
through a zero-dependency MCP server. No API key and no extra model is involved: you bring the reasoning, the disk brings the evidence.

```bash
claude mcp add night-desk -- python -m nightdesk.cli mcp     # run inside the repo; credentials come from .env
```

Tools: `nd_brief` (latest brief), `nd_packet` (one company's full packet), `nd_query` (read-only SQL), `nd_read` (quote evidence lines), `nd_verify` (re-verify every claim).

## Rules of engagement
1. **Cite `file:line`.** Every statement about a company must point at a line you actually read with `nd_read`. If you cannot point at it, say it is inference.
2. **Files over memory.** The append-only files are the source of truth; SQLite is a rebuildable index.
3. **Separate evidence from inference.** Say which sentence the filing contains and which sentence is yours.
4. **Never write investment advice.** Describe what changed, what the history says, and what is unknown.
5. **Run `nd_verify` before you rely on a claim** you plan to repeat. A dropped claim means the evidence moved.
6. Yahoo data (consensus, dates) is unofficial and may be wrong or stale; EDGAR text is authoritative. Say which source a number came from.

## Schema (SQLite, `nightdesk query "..."`)
`filings(ticker, acc, form, filed, items, sha256, lines)` · `snapshots(ticker, file, fetched, next_earnings, consensus_avg, consensus_low, consensus_high, analysts)` ·
`history(ticker, d, est, rep, surprise_pct)` · `facts(ticker, concept, unit, start, end, val, acc, filed, line)` · `insider(ticker, acc, filed, buy_usd, lines, sha256)` ·
`claims(id, brief, ticker, kind, text, evidence, run)` · `runs(ts, changes, setups, dropped, wrote, tickers, failed)` · views `v_latest_consensus`, `v_insider_buys`.

## Good research prompts
- "Using nd_packet for NVDA and nd_read on the cited lines, what exactly changed in its risk factors, and what did the new paragraphs say?"
- "Query facts for restatement candidates across the watchlist, read both source lines, and tell me which look like reclassifications."
- "Which tickers report in the next 10 days with falling consensus and a history of misses? Show the SQL and the evidence."
