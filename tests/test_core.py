import json, os
from pathlib import Path
import pytest
from helpers import *
from nd_common import p, jl_read, jload, jl_append
import nd_earnings as E, nd_filings as F, nd_engine as G


# ---------------------------------------------------------------- pure logic
def rows(vals):
    return [{"d": f"2026-0{i+1}-01", "est": e, "rep": r} for i, (e, r) in enumerate(vals)]


def test_stats_basic():
    st = E.stats(rows([(1, 1.1), (1, 1.05), (1, 0.98), (1, 1.1), (1, 1.2), (1, 1.0), (1, 1.04), (1, 1.07)]))
    assert st["n"] == 8 and st["beats"] == 6 and st["misses"] == 1 and st["meets"] == 1 and st["flags"] == []
    assert st["median"] == 6.0


def test_stats_flags_near_zero_and_sign():
    st = E.stats(rows([(0.01, 0.5), (1, 1.1), (1, 1.1), (1, 1.1), (1, 1.1), (1, 1.1)]))
    assert "near_zero_estimates" in st["flags"]
    st = E.stats(rows([(-1, -0.5), (1, 1.1), (1, 1.1), (1, 1.1), (1, 1.1), (1, 1.1)]))
    assert "sign_changes" in st["flags"]
    assert E.expectation_range(1.0, st) is None  # no silly range


def test_range_is_consensus_moved_by_own_iqr():
    st = E.stats(rows([(1, 1.10), (1, 1.05), (1, 1.02), (1, 1.08), (1, 1.04), (1, 1.06), (1, 1.03), (1, 1.07)]))
    lo, hi = E.expectation_range(2.0, st)
    assert lo < 2.0 * (1 + st["q1"] / 100) + 1e-6 and hi > lo and abs(lo - (2 + 2 * st["q1"] / 100)) < 1e-3


def test_verdict_rules():
    cons = E.stats(rows([(1, 1.1)] * 7 + [(1, 1.2)]))
    assert E.setup_verdict(cons, "flat")[0] == "conservative"
    assert E.setup_verdict(cons, "down")[0] != "conservative"  # cut consensus blocks Rule 1
    high = E.stats(rows([(1, 1.1)] * 5 + [(1, 0.9), (1, 0.8)]))  # latest two (by date) are the misses? dates ascend -> last rows newest
    assert E.setup_verdict(high, "down")[0] == "high"
    bad = E.stats(rows([(0.01, 0.5)] * 6))
    assert E.setup_verdict(bad, "up")[0] == "unreliable"


def test_revision_dir_needs_both_windows():
    assert E.revision_dir({"current": 0.97, "30d": 1.0, "90d": 1.0})[0] == "down"
    assert E.revision_dir({"current": 1.05, "30d": 1.0, "90d": 1.0})[0] == "up"
    assert E.revision_dir({"current": 1.05, "30d": 1.0, "90d": 1.05})[0] == "flat"
    assert E.revision_dir(None)[0] == "unknown"


def test_split_adjustment_is_not_a_restatement():
    assert F._split_like(10.0) and F._split_like(0.1) and not F._split_like(1.3)
    watch("AAA")
    base = {"c": "EarningsPerShareDiluted", "u": "USD/shares", "s": "2024-01-01", "e": "2024-06-30", "fp": "Q2", "fy": 2024, "form": "10-Q"}
    jl_append(p("corpus", "AAA", "facts.jsonl"), [{**base, "v": 10.0, "a": "A1", "filed": "2024-08-01"}, {**base, "v": 1.0, "a": "A2", "filed": "2024-11-01"}])
    assert F.restatements("AAA") == []
    base["u"], base["c"] = "USD", "StockholdersEquity"
    jl_append(p("corpus", "AAA", "facts.jsonl"), [{**base, "v": 100.0, "a": "B1", "filed": "2024-08-01"}, {**base, "v": 170.0, "a": "B2", "filed": "2024-11-01"}])
    r = F.restatements("AAA")
    assert len(r) == 1 and round(r[0]["rel"], 2) == 0.70


def test_same_day_companyfacts_disagreement_has_no_proven_revision_order():
    watch("AAA")
    base = {"c": "StockholdersEquity", "u": "USD", "s": None, "e": "2024-06-30",
            "filed": "2024-08-01", "form": "10-Q"}
    path = p("corpus", "AAA", "facts.jsonl")
    jl_append(path, [{**base, "v": 100, "a": "A1"},
                     {**base, "v": 170, "a": "A2", "form": "10-Q/A"}])
    assert F.restatements("AAA") == []
    filing("AAA", "A1", "10-Q", "2024-08-01")
    filing("AAA", "A2", "10-Q/A", "2024-08-01")
    claims, notes = G.build_change_claims("AAA", "AAA", {"tickers": {}}, "2024-08-01")
    assert "revision order unresolved" in notes["extra"][0]
    assert "facts.jsonl`, lines 1, 2." in notes["extra"][1]
    assert all(claim["kind"] != "restatement" for claim in claims)
    from nightdesk.site import build_html

    html = build_html({"claims": claims, "notes": notes, "date": "2024-08-01",
                       "tickers": 1, "run_ts": "2024-08-01T23:00:00Z"})
    assert "Unresolved SEC fact conflicts" in html
    for evidence in notes["fact_conflicts"][0]["evidence"]:
        assert f'facts.jsonl:L{evidence["line"]}' in html
        assert evidence["line_sha256"] in html
    jl_append(path, [{**base, "v": 180, "a": "A3", "filed": "2024-11-01"}])
    assert F.restatements("AAA") == []
    jl_append(path, [{**base, "v": 190, "a": "A4", "filed": "2025-02-01"}])
    revision, = F.restatements("AAA")
    assert (revision["old_line"], revision["new_line"]) == (3, 4)
    assert (revision["old"], revision["new"]) == (180, 190)

    jl_append(p("runs.jsonl"), [{"fact_conflicts": notes["fact_conflicts"]}])
    assert G.verify_all()["fact_conflicts"] == {"verified": 1, "errors": []}
    facts_file = Path(path)
    original = facts_file.read_text(encoding="utf-8")
    facts = original.splitlines()
    row = json.loads(facts[0])
    row["v"] = 999
    facts[0] = json.dumps(row)
    facts_file.write_text("\n".join(facts) + "\n", encoding="utf-8")
    report = G.verify_all()
    assert not report["ok"]
    assert "evidence changed: corpus/AAA/facts.jsonl:L1" in report["fact_conflicts"]["errors"][0]["reason"]


def test_risk_diff_added_removed_modified():
    base = "we depend on key suppliers and a small number of large customers whose loss would harm our results of operations"
    alpha = "regulatory changes in several jurisdictions could increase our compliance costs and limit how we may operate"
    zulu = "a cyberattack on our systems could disrupt service interrupt operations and expose confidential customer data"
    old = ["Item 1A.", "Risk Factors", alpha, "completely different retired paragraph about legacy product lines that no longer matter to investors at all", base + " today", "Item 1B."]
    new = ["Item 1A.", "Risk Factors", alpha, base + " going forward", zulu, "Item 1B."]
    po, pn = p("old.txt"), p("new.txt")
    open(po, "w").write("\n".join(old)); open(pn, "w").write("\n".join(new))
    d = G.risk_diff(pn, po)
    assert len(d["added"]) == 1 and len(d["removed"]) == 1 and len(d["modified"]) == 1


def test_fmt_refs_ranges():
    e = lambda l: {"path": "a/b.jsonl", "line": l}
    assert G.fmt_refs([e(1), e(2), e(3), e(7)]) == "[a/b.jsonl:L1-L3,L7]"


# ---------------------------------------------------------------- engine on a synthetic disk
def setup_basic():
    watch("AAA")
    filing("AAA", "0001-26-000001", "8-K", "2026-12-10", "2.02,9.01")


def test_new_filing_claim_verified_and_written():
    setup_basic()
    r = G.night()
    assert r["changes"] == 1 and r["wrote"] and r["dropped"] == []
    assert "8-K on 2026-12-10" in r["brief"] and "[corpus/AAA/index.jsonl:L1]" in r["brief"]
    assert os.path.exists(p("notebook", "AAA.md")) and os.path.exists(p("index.sqlite"))


def test_idempotent_second_run_only_records_operational_telemetry():
    setup_basic()
    first = G.night()
    before = tree_hash()
    r = G.night()
    assert r["changes"] == 0 and not r["wrote"] and "**No changes.**" in r["brief"]
    assert tree_hash() == before
    first_run, second_run = [row for _, row in jl_read(p("runs.jsonl"))]
    assert first_run["brief"] == first["brief_path"]
    assert second_run["brief"] is None and second_run["changes"] == 0


def test_first_run_baseline_hides_old_filings():
    watch("AAA")
    filing("AAA", "0001-26-000001", "8-K", "2026-10-01", "5.02")  # old: baseline, silent
    filing("AAA", "0001-26-000002", "8-K", "2026-12-09", "5.02")
    r = G.night()
    assert r["changes"] == 1 and "2026-12-09" in r["brief"] and "2026-10-01" not in r["brief"]
    assert "High-signal item: 5.02" in r["brief"]


def test_tamper_filing_is_caught_and_dropped():
    setup_basic()
    G.night()
    assert G.verify_all()["ok"]
    path = p("corpus", "AAA", "filings", "0001-26-000001.txt")
    s = open(path).read().replace("body text", "BODY TEXT EDITED")
    open(path, "w").write(s)
    v = G.verify_all()
    assert not v["ok"] and "immutable filing modified" in v["dropped"][0]["reason"]


def test_tamper_evidence_line_is_caught():
    setup_basic()
    G.night()
    ip = p("corpus", "AAA", "index.jsonl")
    open(ip, "w").write(open(ip).read().replace("2026-12-10", "2026-12-11"))
    v = G.verify_all()
    assert not v["ok"]


def test_forged_claim_data_does_not_rederive():
    setup_basic()
    G.night()
    c = [c for _, c in jl_read(p("briefs", "claims.jsonl"))][0]
    c["data"]["form"] = "10-K"  # lie about the filing type, evidence lines untouched
    ok, dropped = G.Verifier().verify([c])
    assert dropped and "does not" in dropped[0]["reason"] or "differs" in dropped[0]["reason"]


def test_routine_8ks_are_batched():
    watch("AAA")
    for i in range(5):
        filing("AAA", f"0001-26-00000{i}", "8-K", f"2026-12-0{i+5}", "7.01,8.01")
    r = G.night()
    assert r["changes"] == 1 and "5 routine 8-Ks" in r["brief"]
    assert G.verify_all()["ok"]


def test_estimate_revision_claim_once():
    watch("AAA")
    snapshot("AAA", "2026-12-04T10:00:00Z", 1.00)
    G.night()  # baseline: first snapshot is not a change
    snapshot("AAA", "2026-12-11T10:00:00Z", 1.10)
    r = G.night()
    assert r["changes"] == 1 and "moved from 1.00 to 1.10 (+10.0%)" in r["brief"]
    assert G.night()["changes"] == 0
    assert G.verify_all()["ok"]


def test_date_change_claim():
    watch("AAA")
    snapshot("AAA", "2026-12-04T10:00:00Z", 1.0, nxt="2026-12-16")
    G.night()
    snapshot("AAA", "2026-12-11T10:00:00Z", 1.0, nxt="2026-12-18")
    r = G.night()
    assert "date changed from 2026-12-16 to 2026-12-18" in r["brief"]


def test_new_print_uses_our_own_snapshot_ledger():
    watch("AAA")
    snapshot("AAA", "2026-12-05T10:00:00Z", 1.00, nxt="2026-12-09")
    G.night()
    history("AAA", [("2026-12-09", 1.05, 1.20)])
    r = G.night()
    assert r["changes"] == 1
    assert "Yahoo Finance lists AAA reported EPS of 1.20 for 2026-12-09 versus Yahoo consensus 1.05" in r["brief"]
    assert "provider row does not establish" in r["brief"]
    assert "Our own snapshot of 2026-12-05T10:00:00Z had consensus at 1.00" in r["brief"] and "+20.0% versus our file" in r["brief"]
    assert G.verify_all()["ok"]


def test_setup_section_with_range_and_verdict():
    watch("AAA")
    history("AAA", [(f"2026-0{i}-15", 1.0, 1.05 + i * 0.01) for i in range(1, 9) if i < 10])
    snapshot("AAA", "2026-12-10T10:00:00Z", 2.0, nxt="2026-12-15", trend={"current": 2.0, "7d": 2.0, "30d": 2.0, "60d": 2.0, "90d": 2.0})
    r = G.night()
    b = r["brief"]
    assert "## Earnings setups" in b and "AAA reports 2026-12-15 (in 4 days)" in b
    assert "Realistic EPS range around consensus" in b and "not a forecast" in b
    assert "**Setup:** Rule 1" in b
    assert r["dropped"] == [] and not r["wrote"]  # setups alone never write files (nothing changed)


def test_dropped_claim_is_never_softened():
    setup_basic()
    os.remove(p("corpus", "AAA", "filings", "0001-26-000001.txt"))  # evidence vanishes
    r = G.night()
    assert r["changes"] == 0 and len(r["dropped"]) == 1 and "No verified changes" in r["brief"] and "DROPPED" in r["brief"]


def test_rounding_noise_is_not_a_revision_but_drift_accumulates():
    watch("AAA")
    snapshot("AAA", "2026-12-04T10:00:00Z", 3.45000)
    G.night()
    snapshot("AAA", "2026-12-05T10:00:00Z", 3.45002)  # noise
    assert G.night()["changes"] == 0
    snapshot("AAA", "2026-12-06T10:00:00Z", 3.52)  # drift vs the last BRIEFED baseline now exceeds the threshold
    r = G.night()
    assert r["changes"] == 1 and "moved from 3.45 to 3.52 (+2.0%)" in r["brief"]


def test_percent_not_shown_on_near_zero_or_sign_flip():
    assert E.pct_text(-0.08, -0.09).startswith("percent not meaningful")
    assert E.pct_text(3.7, -0.2).startswith("percent not meaningful")
    assert E.pct_text(2.0, 2.2) == "+10.0%"


def test_seeded_estimate_is_labeled_as_yahoo_backfill():
    watch("AAA")
    snapshot("AAA", "2026-12-04T10:00:00Z", 1.00)
    p0 = p("earnings", "AAA", "snapshots")
    f = os.path.join(p0, os.listdir(p0)[0])
    s = jload(f); s["source"] = "test; backfill from Yahoo eps_trend (7d ago)"
    from nd_common import jsave
    jsave(f, s)
    G.night()
    snapshot("AAA", "2026-12-11T10:00:00Z", 1.20)
    assert "Yahoo's own 7/30/90-day-ago figure used to seed the trail" in G.night()["brief"]


def test_evidence_carries_a_line_preview_for_the_page():
    setup_basic()
    r = G.night()
    assert all(e.get("preview") for c in r["claims"] for e in c["evidence"] if e["path"].endswith(".txt"))
    assert any("Item 2.02" in e["preview"] for c in r["claims"] for e in c["evidence"])


# ---------------------------------------------------------------- Form 4 insiders
import nd_insider as I

F4 = """<?xml version="1.0"?><ownershipDocument><issuer><issuerTradingSymbol>ZZZ</issuerTradingSymbol></issuer>
<reportingOwner><reportingOwnerId><rptOwnerName>Jane Roe</rptOwnerName></reportingOwnerId>
<reportingOwnerRelationship><isDirector>1</isDirector><isOfficer>1</isOfficer><officerTitle>CFO</officerTitle></reportingOwnerRelationship></reportingOwner>
<nonDerivativeTable>
<nonDerivativeTransaction><securityTitle><value>Common Stock</value></securityTitle><transactionDate><value>2026-12-03</value></transactionDate>
<transactionCoding><transactionCode>P</transactionCode></transactionCoding>
<transactionAmounts><transactionShares><value>2000</value></transactionShares><transactionPricePerShare><value>75.5</value></transactionPricePerShare><transactionAcquiredDisposedCode><value>A</value></transactionAcquiredDisposedCode></transactionAmounts>
<postTransactionAmounts><sharesOwnedFollowingTransaction><value>9000</value></sharesOwnedFollowingTransaction></postTransactionAmounts></nonDerivativeTransaction>
<nonDerivativeTransaction><securityTitle><value>Common Stock</value></securityTitle><transactionDate><value>2026-12-03</value></transactionDate>
<transactionCoding><transactionCode>S</transactionCode></transactionCoding>
<transactionAmounts><transactionShares><value>500</value></transactionShares><transactionPricePerShare><value>80</value></transactionPricePerShare><transactionAcquiredDisposedCode><value>D</value></transactionAcquiredDisposedCode></transactionAmounts>
<postTransactionAmounts><sharesOwnedFollowingTransaction><value>8500</value></sharesOwnedFollowingTransaction></postTransactionAmounts></nonDerivativeTransaction>
</nonDerivativeTable></ownershipDocument>"""


def put_form4(t, acc, filed, xml=F4):
    parsed = I.parse_form4(xml)
    text = I.doc_text(acc, filed, parsed)
    path = p("corpus", t, "insider", f"{acc}.txt")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8", newline="\n").write(text)
    jl_append(p("corpus", t, "insider", "index.jsonl"), [{"acc": acc, "filed": filed, "sha256": sha(text), "lines": text.count("\n"),
              "url": "u", "buy_usd": round(sum(I.buy_value(x) for x in parsed["tx"]), 2), "fetched": "x"}])
    return path


def test_form4_parse_and_roundtrip():
    x = I.parse_form4(F4)
    assert x["issuer"] == "ZZZ" and len(x["tx"]) == 2 and "Jane Roe (Director/CFO)" in x["tx"][0]["who"]
    assert I.buy_value(x["tx"][0]) == 151000.0 and I.buy_value(x["tx"][1]) == 0  # sale is never a buy
    back = I.parse_tx_line(I.tx_line(x["tx"][0]))
    assert back["shares"] == 2000 and back["price"] == 75.5 and back["code"] == "P"


def test_insider_buy_claim_verified_and_tamper_dropped(fresh_disk):
    watch("ZZZ"); put_form4("ZZZ", "0001-26-000001", "2026-12-04")
    r = G.night(day="2026-12-05", no_write=True)
    ins = [c for c in r["claims"] if c["kind"] == "insider_buy"]
    assert len(ins) == 1 and "$151,000" in ins[0]["text"] and "Jane Roe" in ins[0]["text"] and r["dropped"] == []
    # tamper: bump the price in the immutable evidence file -> verifier must drop the claim, not soften it
    path = p("corpus", "ZZZ", "insider", "0001-26-000001.txt")
    open(path, "w").write(open(path).read().replace("@ 75.5", "@ 750"))
    r2 = G.Verifier().verify(ins)
    assert r2[0] == [] and r2[1][0]["kind"] == "insider_buy"


def test_small_buys_ignored(fresh_disk):
    watch("ZZZ"); put_form4("ZZZ", "0001-26-000002", "2026-12-04", F4.replace(">2000<", ">100<"))
    assert not [c for c in G.night(day="2026-12-05", no_write=True)["claims"] if c["kind"] == "insider_buy"]


def test_coverage_gap_is_stated_in_brief(fresh_disk):
    watch("ZZZ"); jsave(p("coverage.json"), {"failed": {"ZZZ": "Timeout"}})
    assert "COVERAGE GAP" in G.night(day="2026-12-05", no_write=True)["brief"]


# ---------------------------------------------------------------- database + agent layer
def test_query_is_read_only_and_single_statement(fresh_disk):
    watch("ZZZ"); put_form4("ZZZ", "0001-26-000009", "2026-12-04")
    ok = G.run_query("SELECT ticker, buy_usd FROM v_insider_buys")
    assert ok["ok"] and ok["rows"] == [["ZZZ", 151000.0]]
    assert not G.run_query("DROP TABLE insider")["ok"]
    assert not G.run_query("SELECT 1; DROP TABLE insider")["ok"]
    assert G.run_query("SELECT COUNT(*) FROM insider")["rows"] == [[1]]  # still there


def test_packet_dedupes_history_and_orders_by_date(fresh_disk):
    watch("ZZZ"); history("ZZZ", [("2026-01-01", 1.0, None), ("2025-10-01", 0.9, 1.0), ("2026-01-01", 1.0, 1.2)])
    h = G.packet("ZZZ")["surprise_history"]
    assert [x["d"] for x in h] == ["2025-10-01", "2026-01-01"] and h[-1]["rep"] == 1.2
    assert not G.packet("NOPE")["ok"]


# ---------------------------------------------------------------- belief ledger
def _setup_aaa():
    watch("AAA")
    history("AAA", [(f"2026-0{i}-15", 1.0, 1.05 + i * 0.01) for i in range(1, 9)])
    snapshot("AAA", "2026-12-10T10:00:00Z", 2.0, nxt="2026-12-15", trend={"current": 2.0, "7d": 2.0, "30d": 2.0, "60d": 2.0, "90d": 2.0})


def _plant_belief(verdict="mixed", why="Rule 3: no rule fired", day="2026-11-01"):
    jl_append(p("beliefs.jsonl"), [{"t": "AAA", "day": day, "run": "x", "verdict": verdict, "why": why, "snap": "s"}])


def test_belief_change_flagged_verified_and_ledger_updated():
    _setup_aaa(); _plant_belief()
    r = G.night(day="2026-12-11")
    bc = [c for c in r["claims"] if c["kind"] == "belief_change"]
    assert len(bc) == 1 and "2026-11-01" in bc[0]["text"] and "Rule 3" in bc[0]["text"] and r["dropped"] == [] and r["wrote"]
    assert [b["verdict"] for _, b in jl_read(p("beliefs.jsonl"))][-1] == bc[0]["data"]["now"]["verdict"]
    assert "AAA setup changed since this dossier last recorded it" in open(p("notebook", "AAA.md")).read()
    again = G.night(day="2026-12-11")  # nothing new: the new belief is now the last belief
    assert not [c for c in again["claims"] if c["kind"] == "belief_change"] and not again["wrote"]


def test_unchanged_belief_is_not_a_claim():
    _setup_aaa()
    v, w = E.setup_verdict(E.stats([r for _, r in E.history_rows("AAA")]), "flat")
    _plant_belief(verdict=v, why=w)
    assert not [c for c in G.night(day="2026-12-11", no_write=True)["claims"] if c["kind"] == "belief_change"]


def test_belief_claim_dropped_if_ledger_line_is_tampered():
    _setup_aaa(); _plant_belief()
    c = [c for c in G.night(day="2026-12-11", no_write=True)["claims"] if c["kind"] == "belief_change"][0]
    open(p("beliefs.jsonl"), "w").write(open(p("beliefs.jsonl")).read().replace("Rule 3: no rule fired", "Rule 9: edited"))
    ok, dropped = G.Verifier().verify([c])
    assert ok == [] and dropped[0]["kind"] == "belief_change"


# ---------------------------------------------------------------- risk themes
def _risk_pair(new_extra):
    common = "our revenue depends on a handful of large enterprise contracts and macroeconomic conditions could reduce customer spending materially"
    old = ["Item 1A.", "Risk Factors", common, "Item 1B."]
    new = ["Item 1A.", "Risk Factors", common] + new_extra + ["Item 1B."]
    watch("AAA")
    filing("AAA", "0001-26-0000a1", "10-Q", "2026-09-01", lines=old)
    filing("AAA", "0001-26-0000a2", "10-Q", "2026-12-09", lines=new)


def test_risk_change_names_themes_with_evidence_and_rederives():
    _risk_pair(["a ransomware attack or other cyber incident could disrupt our operations and expose customer data to unauthorized access by third parties",
                "new tariffs and export controls imposed by governments could raise our costs and restrict the markets where we may sell our products"])
    r = G.night(day="2026-12-11")
    rc = [c for c in r["claims"] if c["kind"] == "risk_change"][0]
    assert set(rc["data"]["themes"]) == {"cybersecurity", "tariffs and trade"} and "New paragraphs touch:" in rc["text"] and r["dropped"] == []
    ok, dropped = G.Verifier().verify([rc]); assert ok and not dropped
    forged = json.loads(json.dumps(rc)); forged["data"]["themes"]["litigation"] = rc["data"]["themes"]["cybersecurity"]
    ok, dropped = G.Verifier().verify([forged]); assert dropped and not ok


def test_risk_change_without_theme_words_has_no_themes():
    _risk_pair(["the company may face changes in the preferences of its customers that are difficult to predict and could lower demand for its offerings overall"])
    rc = [c for c in G.night(day="2026-12-11", no_write=True)["claims"] if c["kind"] == "risk_change"][0]
    assert "themes" not in rc["data"] and "touch:" not in rc["text"]


# ---------------------------------------------------------------- EPS basis cross-check
def _eps_fixture(rep=1.52, gaap=0.98, start="2026-07-01", end="2026-09-30"):
    watch("AAA")
    history("AAA", [("2026-11-20", 1.4, rep)])
    jl_append(p("corpus", "AAA", "facts.jsonl"), [{"c": "EarningsPerShareDiluted", "u": "USD/shares", "s": start, "e": end, "v": gaap, "a": "0001-26-00000q", "fp": "Q3", "fy": 2026, "form": "10-Q", "filed": "2026-11-05"}])
    jsave(p("state.json"), {"created": "x", "tickers": {"AAA": {"baselined": True, "eps_briefed": [], "insider_briefed": []}}})


def test_eps_basis_gap_is_reported_labelled_and_verified():
    _eps_fixture()
    r = G.night(day="2026-12-11")
    c = [c for c in r["claims"] if c["kind"] == "eps_basis"]
    assert len(c) == 1 and "+55%" in c[0]["text"] and "Yahoo row does not identify its accounting basis" in c[0]["text"] and r["dropped"] == [] and r["wrote"]
    assert not [x for x in G.night(day="2026-12-11")["claims"] if x["kind"] == "eps_basis"]  # reported once


def test_eps_close_values_and_non_quarter_periods_are_ignored():
    _eps_fixture(rep=1.00, gaap=0.98)
    assert not [c for c in G.night(day="2026-12-11", no_write=True)["claims"] if c["kind"] == "eps_basis"]
    import shutil
    for d in ("corpus", "earnings"):
        shutil.rmtree(p(d), ignore_errors=True)  # start the second scenario from a clean disk
    _eps_fixture(start="2026-01-01", end="2026-09-30")  # nine-month year-to-date is a different period
    assert not [c for c in G.night(day="2026-12-11", no_write=True)["claims"] if c["kind"] == "eps_basis"]


def test_eps_cross_check_abstains_when_the_latest_sec_facts_conflict():
    _eps_fixture()
    path = p("corpus", "AAA", "facts.jsonl")
    _, original = jl_read(path)[0]
    jl_append(path, [{**original, "a": "same-day-copy"}])
    assert len(G.eps_pairs("AAA")) == 1

    jl_append(path, [{**original, "a": "same-day-conflict", "v": 0.75}])
    assert G.eps_pairs("AAA") == []
    assert not any(claim["kind"] == "eps_basis"
                   for claim in G.night(day="2026-12-11", no_write=True)["claims"])


def test_eps_claim_dropped_when_fact_line_is_tampered():
    _eps_fixture()
    c = [c for c in G.night(day="2026-12-11", no_write=True)["claims"] if c["kind"] == "eps_basis"][0]
    open(p("corpus", "AAA", "facts.jsonl"), "w").write(open(p("corpus", "AAA", "facts.jsonl")).read().replace("0.98", "1.50"))
    ok, dropped = G.Verifier().verify([c]); assert dropped and not ok


# ---------------------------------------------------------------- backtest
def test_backtest_uses_only_earlier_prints_and_reports_intervals():
    import nd_backtest as B
    watch("AAA")
    # 6 early beats (+8%) then a miss: the 7th print is judged 'conservative' from history alone, and it missed
    history("AAA", [(f"2025-0{i}-15", 1.0, 1.08) for i in range(1, 7)] + [("2025-07-15", 1.0, 0.9)])
    out = B.run(["AAA"])
    rows = {r["verdict"]: r for r in out["rows"]}
    assert out["prints_evaluated"] == 1 and rows["conservative"]["n"] == 1 and rows["conservative"]["beat_rate"] == 0.0
    assert rows["conservative"]["beat_ci95"][0] == 0.0 and rows["ALL"]["n"] == 1 and out["caveats"]
    assert B.wilson(0, 0) == (None, None) and B.wilson(5, 10)[0] < 0.5 < B.wilson(5, 10)[1]


def test_failed_index_rebuild_preserves_published_index(monkeypatch):
    setup_basic()
    G.night()
    index = Path(p("index.sqlite"))
    before = index.read_bytes()

    def fail_to_read_watchlist():
        raise OSError("simulated source failure")

    monkeypatch.setattr(G, "watchlist", fail_to_read_watchlist)
    with pytest.raises(OSError, match="source failure"):
        G.build_sqlite()
    assert index.read_bytes() == before
    assert list(index.parent.glob(".nd-index-*")) == []


def test_overlapping_night_publish_is_rejected_then_can_retry(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    setup_basic()
    entered, release = Event(), Event()
    original = G.calculate_night

    def hold_once(*args, **kwargs):
        entered.set()
        assert release.wait(10)
        return original(*args, **kwargs)

    monkeypatch.setattr(G, "calculate_night", hold_once)
    with ThreadPoolExecutor(max_workers=1) as pool:
        publishing = pool.submit(G.night)
        try:
            assert entered.wait(10)
            response = G.night()
            assert response["ok"] is False and "already publishing" in response["error"]
        finally:
            release.set()
        assert publishing.result()["wrote"]
    assert not G.night()["wrote"]
    assert len(jl_read(p("briefs", "claims.jsonl"))) == 1


def test_failed_publication_restores_previous_research_files(monkeypatch):
    setup_basic()
    first = G.night()
    assert first["wrote"]
    filing("AAA", "0001-26-000010", "8-K", "2026-12-11", "5.02")
    before = tree_hash()
    original_append = G.jl_append

    def fail_after_run_log(path, rows):
        original_append(path, rows)
        if path == p("runs.jsonl"):
            raise OSError("simulated interruption after publication writes")

    with monkeypatch.context() as patch:
        patch.setattr(G, "jl_append", fail_after_run_log)
        with pytest.raises(OSError, match="simulated interruption"):
            G.night()

    assert tree_hash() == before
    assert len(jl_read(p("runs.jsonl"))) == 1
    second = G.night()
    assert second["wrote"]
    assert len(jl_read(p("briefs", "claims.jsonl"))) == 2
    assert G.verify_all()["ok"]


@pytest.mark.parametrize("metadata", [
    {"source": "yfinance; backfill from Yahoo eps_trend (7d ago)"},
    {"observed_at": "2026-12-10T10:00:00Z"},
])
def test_report_does_not_credit_retrospective_snapshot_as_pre_release(metadata):
    watch("AAA")
    snapshot("AAA", "2026-12-05T10:00:00Z", 1.00, nxt="2026-12-09")
    path, survey = E.snapshots("AAA")[0]
    G.jsave(path, {**survey, **metadata})
    G.night()
    history("AAA", [("2026-12-09", None, 1.20)])
    result = G.night()
    [claim] = [claim for claim in result["claims"] if claim["kind"] == "new_print"]
    assert "Yahoo consensus is unavailable" in claim["text"]
    assert "our_snap" not in claim["data"]
    assert G.verify_all()["ok"]



def test_provider_eps_correction_references_the_previously_archived_row():
    watch("AAA")
    jsave(p("state.json"), {"tickers": {"AAA": {"baselined": True, "hist": 1}}})
    history("AAA", [("2026-12-09", 1.05, 1.20), ("2026-12-09", 1.05, 1.18)])
    result = G.night(day="2026-12-11")
    claim, = [item for item in result["claims"] if item["kind"] == "new_print"]
    assert "Revised provider row. Previously archived: EPS 1.20, estimate 1.05." in claim["text"]
    assert {item["line"] for item in claim["evidence"]} == {1, 2}
    assert G.verify_all()["ok"]
    assert not any(item["kind"] == "new_print" for item in G.night(day="2026-12-11")["claims"])



def test_ingest_records_reverted_eps_without_repeating_unchanged_rows(monkeypatch):
    import datetime as dt
    import sys
    from types import SimpleNamespace

    watch("AAA")
    print_at = dt.datetime(2026, 12, 9)
    today = dt.date(2026, 12, 11)

    class EarningsDates(list):
        def iterrows(self):
            return iter(self)

    response = EarningsDates()
    ticker = SimpleNamespace(calendar={}, earnings_estimate=None, eps_trend=None, eps_revisions=None,
                             get_earnings_dates=lambda **_: response)
    monkeypatch.setitem(sys.modules, "yfinance", SimpleNamespace(Ticker=lambda _: ticker))
    for values, expected_count in (([1.20], 1), ([1.18], 1), ([1.20], 1), ([1.20, 1.20], 0), ([1.18, 1.20], 0)):
        response[:] = [(print_at, {"Reported EPS": value, "EPS Estimate": 1.05}) for value in values]
        result = E.fetch_one("AAA", today)
        assert result["new_history_rows"] == expected_count
    assert result["ambiguous_history_dates"] == ["2026-12-09"]
    assert [row["rep"] for _, row in E.history_rows("AAA")] == [1.20, 1.18, 1.20]
    packet = G.packet("AAA")
    assert packet["surprise_history"][0]["rep"] == 1.20
    versions, = packet["provider_eps_versions"]
    assert [row["rep"] for row in versions["observations"]] == [1.20, 1.18, 1.20]
    assert [row["ref"] for row in versions["observations"]] == [
        f"earnings/AAA/history.jsonl:L{line}" for line in (1, 2, 3)
    ]



def test_packet_eps_cutoff_excludes_later_and_undated_observations():
    watch("AAA")
    base = {"d": "2026-12-09", "est": 1.05}
    jl_append(p("earnings", "AAA", "history.jsonl"), [
        {**base, "rep": 1.20, "fetched": "2026-12-09T22:00:00Z"},
        {**base, "rep": 1.18, "fetched": "2026-12-10T22:00:00Z"},
        {**base, "d": "2026-11-09", "rep": 1.10, "fetched": "x"},
        {**base, "rep": 1.22, "fetched": "2026-12-09T16:45:00-05:00"},
    ])
    directory = Path(E.snap_dir("AAA"))
    directory.mkdir(parents=True)
    for name, fetched, observed, estimate, source in (
        ("a", "2026-12-09T22:00:00Z", None, 1.0, "provider"),
        ("b", "2026-12-09T23:00:00Z", "2026-12-10T22:00:00Z", 1.05, "provider"),
        ("c", "2026-12-09T22:00:00Z", "2026-12-09T22:00:00Z", 2.0, "provider backfill"),
        ("d", "2026-12-09T22:00:00Z", "2026-12-09", 3.0, "provider"),
    ):
        payload = {"fetched": fetched, "source": source, "consensus": {"avg": estimate}}
        if observed is not None:
            payload["observed_at"] = observed
        (directory / f"{name}.json").write_text(json.dumps(payload), encoding="utf-8")
    before = G.packet("AAA", eps_as_of="2026-12-10T16:59:59-05:00")
    assert [row["rep"] for row in before["surprise_history"]] == [1.20]
    first_versions, = before["provider_eps_versions"]
    assert [row["rep"] for row in first_versions["observations"]] == [1.22, 1.20]
    assert [row[1] for row in before["consensus_trail"]] == [1.0]
    after = G.packet("AAA", eps_as_of="2026-12-10T17:00:00-05:00")
    assert [row["rep"] for row in after["surprise_history"]] == [1.18]
    assert [row[1] for row in after["consensus_trail"]] == [1.0, 1.05]
    assert [row["path"] for row in before["consensus_evidence"]] == ["earnings/AAA/snapshots/a.json"]
    latest = after["consensus_evidence"][-1]
    assert latest["path"] == "earnings/AAA/snapshots/b.json"
    assert latest["observed_at"] == "2026-12-10T22:00:00Z"
    assert jload(p(*latest["path"].split("/")))["consensus"]["avg"] == latest["estimate"]
    current = G.packet("AAA")
    assert len(current["consensus_trail"]) == 4
    assert [row["rep"] for row in current["surprise_history"]] == [1.10, 1.18]
    assert current["provider_eps_versions"] == after["provider_eps_versions"]
    versions, = after["provider_eps_versions"]
    assert [row["rep"] for row in versions["observations"]] == [1.22, 1.20, 1.18]
    assert [row["ref"].split(":L")[-1] for row in versions["observations"]] == ["4", "1", "2"]
    assert not G.packet("AAA", eps_as_of="2026-12-10")["ok"]



def test_point_in_time_backtest_excludes_later_provider_revisions():
    import nd_backtest as B

    watch("AAA")
    rows = [{"d": f"2025-0{month}-15", "est": 1.0, "rep": 1.08,
             "fetched": f"2025-0{month}-16T01:00:00Z"} for month in range(1, 7)]
    rows += [{"d": "2025-07-15", "est": 1.0, "rep": 0.9, "fetched": "2025-07-16T01:00:00Z"}]
    rows += [{"d": f"2025-0{month}-15", "est": 1.0, "rep": 0.9,
              "fetched": "2025-07-15T05:00:00Z"} for month in (5, 6)]
    rows.append({"d": "2025-05-15", "est": 1.0, "rep": 0.9, "fetched": "2025-05-15T23:30:00Z"})
    jl_append(p("earnings", "AAA", "history.jsonl"), rows)

    historical = B.run(["AAA"], point_in_time=True)
    retrospective = B.run(["AAA"])
    assert historical["history_mode"] == "point_in_time" and historical["prints_evaluated"] == 1
    assert {row["verdict"]: row["n"] for row in historical["rows"]}["conservative"] == 1
    assert {row["verdict"]: row["n"] for row in retrospective["rows"]}["high"] == 1
    fold, = historical["folds"]
    assert fold["status"] == "scored" and fold["verdict"] == "conservative"
    assert fold["outcome_ref"] == "earnings/AAA/history.jsonl:L7"
    assert fold["training_refs"] == [f"earnings/AAA/history.jsonl:L{line}" for line in range(6, 0, -1)]
    assert fold["cutoff"] == "2025-07-15T00:00:00-04:00"

    zero_history = [{**row, "est": 0.0} if row["d"] == "2025-06-15" else row for row in rows]
    Path(p("earnings", "AAA", "history.jsonl")).write_text(
        "".join(json.dumps(row) + "\n" for row in zero_history), encoding="utf-8",
    )
    no_score = B.run(["AAA"], point_in_time=True)
    assert no_score["prints_evaluated"] == 0 and no_score["insufficient_observed_history"] == 1
    assert no_score["folds"][0]["usable_training_count"] == 5


def test_packet_filters_transcript_pages_by_publisher_time():
    from hashlib import sha256

    watch("AAA")
    root = Path(p("corpus", "AAA", "transcript-receipts"))
    root.mkdir(parents=True)
    for page, available in enumerate(("2026-12-11T03:00:00+05:00",
                                      "2026-12-10T18:00:00-05:00",
                                      "2026-12-10"), 1):
        item = {"schema": 1, "ticker": "AAA", "fiscal_quarter": "2026Q4",
                "receipt": {"available_at": available, "page": page}}
        raw = json.dumps(item).encode()
        (root / f"{sha256(raw).hexdigest()}.json").write_bytes(raw)
    before = G.packet("AAA", transcripts_as_of="2026-12-10T21:59:59Z")
    assert before["transcript_receipts"] == []
    at = G.packet("AAA", transcripts_as_of="2026-12-10T22:00:00Z")
    assert at["transcripts_as_of"] == "2026-12-10T22:00:00+00:00"
    assert [row["receipt"]["page"] for row in at["transcript_receipts"]] == [1]
    assert [row["receipt"]["page"] for row in G.packet("AAA")["transcript_receipts"]] == [2, 1]
    assert not G.packet("AAA", transcripts_as_of="2026-12-10")["ok"]


def test_packet_filings_cutoff_uses_acceptance_even_when_filing_dates_match():
    watch("AAA")
    entries = [
        {"acc": accession, "form": "8-K", "filed": "2026-08-04", "items": "2.02", **timing}
        for accession, timing in (
            ("A1", {"accepted_at": "2026-08-04T20:15:59Z"}),
            ("A2", {}),
            ("A3", {}),
        )
    ]
    jl_append(p("corpus", "AAA", "index.jsonl"), entries)
    manifest = {"acc": "A2", "filed": "2026-08-04", "accepted_eastern": "2026-08-04T16:16:00", "exhibits": []}
    jsave(p("corpus", "AAA", "exhibits", "A2.json"), manifest)
    before = G.packet("AAA", filings_as_of="2026-08-04T20:15:59Z")
    assert len(before["recent_filings"]) == 1 and before["earnings_exhibits"] == []
    at = G.packet("AAA", filings_as_of="2026-08-04T16:16:00-04:00")
    assert len(at["recent_filings"]) == 2 and at["earnings_exhibits"] == [manifest]
    assert [row["acceptance_ref"] for row in at["filing_evidence"]] == [
        "corpus/AAA/exhibits/A2.json", "corpus/AAA/index.jsonl:L1",
    ]
    assert len(G.packet("AAA")["recent_filings"]) == 3
    assert not G.packet("AAA", filings_as_of="2026-08-04")["ok"]


def test_full_packet_cutoff_excludes_later_insider_disclosures_and_current_narrative():
    import datetime as dt

    watch("AAA")
    notebook = Path(p("notebook", "AAA.md"))
    notebook.parent.mkdir(parents=True)
    notebook.write_text("Later dossier conclusion", encoding="utf-8")
    jl_append(p("briefs", "claims.jsonl"), [
        {"ticker": "AAA", "id": "1", "kind": "filing", "text": "Later analysis", "evidence": []},
    ])
    entries = [
        {"acc": accession, "filed": "2026-12-10", "buy_usd": 100_000, **timing}
        for accession, timing in (
            ("A1", {"accepted_at": "2026-12-10T22:00:00Z"}),
            ("A2", {"accepted_at": "2026-12-10T22:00:01Z"}),
            ("A3", {}),
        )
    ]
    jl_append(p("corpus", "AAA", "insider", "index.jsonl"), entries)
    before = G.packet("AAA", as_of="2026-12-10T21:59:59Z")
    assert before["insider_filings"] == []
    at = G.packet("AAA", as_of="2026-12-10T17:00:00-05:00")
    assert at["insider_evidence"] == [{
        "path": "corpus/AAA/insider/A1.txt", "acceptance_at": "2026-12-10T22:00:00+00:00",
        "index_ref": "corpus/AAA/insider/index.jsonl:L1",
    }]
    for key in ("as_of", "eps_as_of", "transcripts_as_of", "filings_as_of"):
        assert dt.datetime.fromisoformat(at[key]) == dt.datetime(2026, 12, 10, 22, tzinfo=dt.timezone.utc)
    assert at["dossier"] is None and at["archived_claims"] == []
    current = G.packet("AAA")
    assert current["dossier"] == "Later dossier conclusion" and len(current["archived_claims"]) == 1
    assert len(current["insider_filings"]) == 3
    assert not G.packet("AAA", as_of="2026-12-10")["ok"]
    assert not G.packet("AAA", as_of=at["as_of"], eps_as_of=at["as_of"])["ok"]
