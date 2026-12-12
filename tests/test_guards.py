"""Guardrails that every present and future signal must pass: they test the CONTRACT, not one feature."""
import re
import nd_engine as G, nd_insider as I
from nd_common import *
from helpers import *
from test_core import put_form4

BANNED = [r"\byou should\b", r"\bwe recommend\b", r"\brecommend(ed|s)? (buying|selling|that you)\b", r"\bbuy (the|this|shares)\b", r"\bsell (the|this|shares)\b",
          r"\bprice target\b", r"\bguarantee", r"\bwill (beat|miss|rise|fall|surge|crash)\b", r"\bundervalued\b", r"\bovervalued\b", r"\bstrong (buy|sell)\b"]
REQUIRED = {"id", "kind", "ticker", "text", "evidence", "data", "marks"}


def scenario():
    """A night that exercises as many claim kinds as possible."""
    watch("AAA", "BBB")
    filing("AAA", "0001-26-000001", "8-K", "2026-12-09", "2.02,5.02")
    filing("AAA", "0001-26-000002", "10-Q", "2026-12-08")
    put_form4("BBB", "0001-26-000003", "2026-12-09")
    history("AAA", [(f"2026-0{i}-15", 1.0, 1.05 + i * 0.01) for i in range(1, 9)])
    snapshot("AAA", "2026-12-10T10:00:00Z", 2.0, nxt="2026-12-15", trend={"current": 2.0, "7d": 2.0, "30d": 2.0, "60d": 2.0, "90d": 2.0})


def test_every_claim_honours_the_schema_contract():
    scenario()
    r = G.night(day="2026-12-11", no_write=True)
    assert r["claims"], "scenario must produce claims"
    for c in r["claims"]:
        assert REQUIRED <= set(c), c["kind"]
        assert c["evidence"], f"{c['kind']} claim has no evidence"
        for e in c["evidence"]:
            assert {"path", "line", "line_sha256"} <= set(e) and e["line"] >= 1 and len(e["line_sha256"]) == 64, c["kind"]
        assert c["text"].strip() and c["ticker"] in ("AAA", "BBB")
        assert c["kind"] in G.PRIORITY or c["kind"].startswith("setup_"), f"unregistered kind {c['kind']}"


def test_brief_never_gives_advice_or_predictions():
    scenario()
    brief = G.night(day="2026-12-11", no_write=True)["brief"]
    # the brief is allowed to state that it is NOT advice; strip those disclaimers before linting
    body = re.sub(r"(?i)(not (a )?(investment )?advice|not a recommendation[^.\n]*|not a forecast|never a recommendation)", "", brief)
    for pat in BANNED:
        assert not re.search(pat, body, re.I), f"advice/prediction language matched {pat!r}"


def test_every_surfaced_claim_is_verified_and_none_dropped_in_a_clean_scenario():
    scenario()
    r = G.night(day="2026-12-11", no_write=True)
    assert r["dropped"] == [] and len(r["claims"]) >= 3


def test_failures_are_stated_never_silent():
    scenario(); jsave(p("coverage.json"), {"failed": {"AAA": "Timeout"}})
    assert "COVERAGE GAP" in G.night(day="2026-12-11", no_write=True)["brief"]
