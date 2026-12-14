import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from nightdesk import site


def test_earnings_charts_offer_keyboard_expandable_exact_values():
    surprises = site.surprise_strip([("2026-11-18", 45.125, 1.0, 1.45125), ("2026-12-01", None, 0, 0)])
    assert '<summary>Earnings surprise data</summary>' in surprises
    assert '<td>+45.125%</td>' in surprises
    assert '<td>0</td><td>0</td><td>Unavailable</td>' in surprises
    snapshots = site.spark([("2026-11-18T09:00:00Z", None, "<provider>"), ("2026-12-01T09:00:00Z", 1.34, "Yahoo")])
    assert '<summary>Consensus snapshot data</summary>' in snapshots
    assert '<td>Unavailable</td><td>&lt;provider&gt;</td>' in snapshots
    assert '<td>1.34</td><td>Yahoo</td>' in snapshots

    ranges = site.range_viz(None, {"data": {"avg": 0}}, {"low": -0.6, "high": 0.25})
    assert '<summary>EPS range data</summary>' in ranges
    assert 'Consensus</th><td>0</td>' in ranges
    assert 'Analyst low</th><td>-0.6</td>' in ranges
    assert 'Analyst high</th><td>0.25</td>' in ranges
    assert 'Historical EPS range unavailable' in ranges
    ranges = site.range_viz({"data": {"avg": 2.25, "range": [2.171, 2.357]}}, None, None)
    assert 'Historical low</th><td>2.171</td>' in ranges
    assert 'Historical high</th><td>2.357</td>' in ranges
    assert 'Thin line:' not in ranges


def test_nightly_site_exposes_unreviewed_publisher_transcripts_without_crediting_them():
    base = "https://d1io3yog0oux5.cloudfront.net/_abcd/amd/db/841/8900/webcast_transcript/"
    checked = base + "checked.pdf"
    pending = base + "pending.pdf"
    report = {
        "transcript_discovery": {
            "ticker": "AMD", "status": "completed",
            "documents": [
                {"fiscal_quarter": "2026Q3", "status": "listed", "source": pending},
                {"fiscal_quarter": "2026Q2", "status": "listed", "source": checked},
                {"fiscal_quarter": "2026Q1", "status": "ambiguous", "source": None},
                {"fiscal_quarter": "2025Q4", "status": "listed", "source": "https://example.com/foreign.pdf"},
            ],
        },
        "transcript_results": [
            {"ticker": "AMD", "fiscal_quarter": "2026Q2", "source": checked, "page": 4,
             "status": "failed", "stage": "verify", "error": "publisher_locator_changed"},
        ],
    }
    html = site.transcript_evidence(report)
    assert f'<a href="{pending}">AMD 2026Q3 publisher transcript</a>' in html
    assert "Their excerpts are pending verification" in html
    assert "AMD 2026Q2 · page 4" in html
    assert f'href="{checked}"' not in html
    assert "2026Q1" not in html and "foreign.pdf" not in html


def test_partial_refresh_does_not_claim_nothing_changed():
    result = {
        "date": "2026-12-11", "run_ts": "2026-12-11T05:00:00",
        "tickers": 3, "claims": [], "notes": {"failed": {"NVDA": "timeout"}},
    }
    html = site.build_html(result)
    assert "No verified changes." in html
    assert "1 of 3 companies could not be fully refreshed." in html
    assert "Last available data may be shown for NVDA." in html
    assert "<em>Nothing</em> changed." not in html
    result["notes"]["failed"] = {}
    assert "<em>Nothing</em> changed." in site.build_html(result)


def test_run_diagnostics_distinguishes_skipped_partial_and_withheld_stages():
    result = {"date": "2026-12-12", "run_ts": "2026-12-12T10:30:00Z", "tickers": 2,
              "claims": [], "notes": {"failed": {"MU": "timeout"}}}
    report = {"publication_withheld": True, "dry_run": False, "published": False,
              "source_failures": {"filings": {"MU": "timeout"}},
              "stages": {"filings": {"skipped": False, "seconds": 1.25},
                         "earnings": {"skipped": True, "seconds": 0},
                         "publish": {"status": "confirmed", "seconds": 0.5}}}
    source = "https://s25.q4cdn.com/621799436/files/doc_financials/2026/q4/remarks.pdf#page=9"
    report["transcript_results"] = [
        {"ticker": "MU", "fiscal_quarter": "2026Q4", "page": 9, "status": "verified",
         "evidence_kind": "Prepared remarks", "page_url": source, "timing_basis": "verified_at",
         "available_at": "2026-12-12T10:00:00Z"},
        {"ticker": "MU", "fiscal_quarter": "2026Q3", "page": 3, "status": "failed",
         "stage": "verify", "error": "publisher_pdf_changed"},
    ]
    html = site.build_html(result, run_report=report)
    assert f'href="{source}">Prepared remarks</a>' in html
    assert 'verified at <time datetime="2026-12-12T10:00:00Z">' in html
    assert "Publisher PDF changed (verify)" in html
    report["transcript_results"][0]["page_url"] = "https://example.com/fake.pdf#page=9"
    assert "fake.pdf" not in site.build_html(result, run_report=report)
    assert 'href="../run-report.json">Run report (JSON)</a>' in html
    assert "Publication withheld because coverage was incomplete." in html
    assert "SEC filings</th><td>1 company incomplete</td><td>1.250 s</td>" in html
    assert "SEC filings</th><td>MU</td>" in html
    unconfirmed = {**report, "publication_withheld": False, "published": None}
    assert "Publication unconfirmed." in site.build_html(result, run_report=unconfirmed)
    assert "Earnings data</th><td>Skipped</td><td>—</td>" in html
    assert "Verification and publication</th><td>Preview verified · publication held</td><td>0.500 s</td>" in html
    assert 'href="../run-report.json"' not in site.build_html(result)


def test_archived_eps_check_uses_the_matching_run(monkeypatch, tmp_path):
    old, latest = "briefs/2026-12-11.md", "briefs/2026-12-11-2.md"
    claim = {"ticker": "NVDA", "kind": "eps_basis", "text": "Yahoo vs SEC",
             "data": {}, "evidence": []}
    objects = {
        old: "First brief", latest: "Second brief — EPS",
        "briefs/claims.jsonl": "\n".join(json.dumps({**claim, "brief": path, "run": ts})
                                          for path, ts in [(old, "first"), (latest, "second")]),
        "runs.jsonl": "\n".join(json.dumps(run) for run in [
            {"ts": "first", "brief": old, "tickers": 3, "failed": []},
            {"ts": "second", "brief": latest, "tickers": 3, "failed": ["NVDA"]},
            {"ts": "second", "brief": None, "tickers": 4, "failed": []},
        ]),
    }
    disk = SimpleNamespace(list_objects=lambda _: SimpleNamespace(
        objects=[SimpleNamespace(key=key) for key in (latest, old)]))
    monkeypatch.setattr(site.A, "read_optional_object", lambda _, key: objects[key].encode() if key in objects else None)
    monkeypatch.setattr(site.A, "run_remote", lambda *_: pytest.fail("Archive called live engine"))
    monkeypatch.setattr(site.A, "deploy", lambda *_: pytest.fail("Archive deployed code"))
    site.build(disk, tmp_path, brief_file="latest")
    assert (tmp_path / "brief.md").read_text(encoding="utf-8") == objects[latest]
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "EPS BASIS CHECK" in html
    assert "1 of 3 companies could not be fully refreshed." in html
    assert "Nothing was dropped." not in html


def test_preview_does_not_append_to_disk(fresh_disk):
    before = {path.relative_to(fresh_disk): path.read_bytes()
              for path in Path(fresh_disk).rglob("*") if path.is_file()}
    result = site.G.night(no_write=True)
    after = {path.relative_to(fresh_disk): path.read_bytes()
             for path in Path(fresh_disk).rglob("*") if path.is_file()}
    assert result["wrote"] is False
    assert before == after


def test_evidence_stamp_is_an_expandable_source_with_escaped_text():
    evidence = {
        "path": "corpus/NVDA/filings/demo.txt",
        "line": 8,
        "preview": "<tag> plain source text",
        "line_sha256": "a" * 64,
    }
    html = site.stamp(evidence)
    assert '<details class="evidence">' in html
    assert '<summary class="stamp"' in html
    assert "&lt;tag&gt; plain source text" in html
    assert "corpus/NVDA/filings/demo.txt:L8" in html
    assert "a" * 64 in html


def test_skipped_sources_prevent_a_complete_refresh_claim(fresh_disk):
    site.G.jsave(site.G.p("coverage.json"), {"failed": {}, "skipped_sources": ["earnings", "insiders"]})
    report = site.G.night(no_write=True)
    assert "**No verified changes.**" in report["brief"]
    assert "Sources skipped for this run: earnings, insiders." in report["brief"]
    assert "all 0 tickers refreshed" not in report["brief"]
    html = site.build_html(report)
    assert "<strong>Sources skipped:</strong> earnings, insiders." in html
    assert "No verified changes." in html


def test_pinned_coverage_isolated_from_a_concurrent_refresh(fresh_disk):
    first = b'{"failed":{"NVDA":"timeout"},"skipped_sources":[]}'
    digest = site.G.sha(first)
    record = Path(site.G.p("coverage", f"{digest}.json"))
    record.parent.mkdir()
    record.write_bytes(first)
    site.G.jsave(site.G.p("coverage.json"), {"failed": {"AMD": "other run"}})

    result = site.G.night(no_write=True, coverage_id=digest)
    assert result["notes"]["failed"] == {"NVDA": "timeout"}
    record.write_bytes(b'{"failed":{}}')
    with pytest.raises(ValueError, match="Coverage snapshot hash mismatch"):
        site.G.night(no_write=True, coverage_id=digest)


def test_verifier_reconciles_run_log_with_its_coverage_snapshot(fresh_disk):
    raw = b'{"failed":{"NVDA":"timeout"},"skipped_sources":["insiders"],"ambiguous_eps":{"AMD":["2026-10-31"]}}'
    digest = site.G.sha(raw)
    path = Path(site.G.p("coverage", digest + ".json"))
    path.parent.mkdir()
    path.write_bytes(raw)
    site.G.night()
    site.G.night(coverage_id=digest)
    report = site.G.verify_all()
    assert report["ok"]
    assert report["run_coverage"] == {"verified_runs": 1, "legacy_runs": 1, "errors": []}

    runs_path = Path(site.G.p("runs.jsonl"))
    runs = [json.loads(line) for line in runs_path.read_text(encoding="utf-8").splitlines()]
    original = runs_path.read_text(encoding="utf-8")
    assert runs[-1]["ambiguous_eps"] == {"AMD": ["2026-10-31"]}
    runs[-1]["ambiguous_eps"] = {}
    runs_path.write_text("\n".join(map(json.dumps, runs)) + "\n", encoding="utf-8")
    report = site.G.verify_all()
    assert not report["ok"]
    assert report["run_coverage"]["errors"][0]["reason"] == "Run coverage disagrees with the pinned snapshot"

    runs_path.write_text(original, encoding="utf-8")
    path.unlink()
    report = site.G.verify_all()
    assert not report["ok"]
    assert report["run_coverage"]["errors"][0]["reason"] == "Coverage snapshot is missing"


def test_brief_discloses_confirmed_and_skipped_sources(fresh_disk):
    site.G.jsave(site.G.p("coverage.json"), {
        "failed": {"NVDA": "timeout"}, "skipped_sources": ["insiders"],
        "ambiguous_eps": {"AMD": ["2026-10-31"]},
        "by_source": {"filings": {"attempted": 4, "confirmed": 3, "skipped": False},
                      "earnings": {"attempted": 4, "confirmed": 4, "skipped": False},
                      "insiders": {"attempted": 0, "confirmed": 0, "skipped": True}},
    })
    report = site.G.night(no_write=True)
    html = site.build_html(report)
    assert "Coverage by source" in html
    assert "Conflicting provider EPS rows" in html and "AMD · 2026-10-31" in html
    assert "conflicting EPS rows for 2026-10-31" in report["brief"]
    assert "3 of 4 companies confirmed" in html
    assert "4 of 4 companies confirmed" in html
    assert "<strong>Insider filings</strong>" in html and "Skipped</li>" in html


def test_quiet_brief_links_to_latest_published_revision(monkeypatch, tmp_path):
    old, latest = "briefs/2026-12-11.md", "briefs/2026-12-11-2.md"
    claim = {"ticker": "NVDA", "kind": "eps_basis", "text": "Archived comparison",
             "data": {}, "evidence": []}
    objects = {
        old: "Earlier research", latest: "Revised research",
        "runs.jsonl": json.dumps({"brief": latest, "fact_conflicts": [{
            "label": "Archived SEC conflict",
            "evidence": [{"path": "corpus/NVDA/facts.jsonl", "line": 4, "line_sha256": "a" * 64}],
        }]}),
        "briefs/claims.jsonl": "\n".join(json.dumps({**claim, "brief": key, "run": key})
                                        for key in (old, latest)),
    }
    disk = SimpleNamespace(list_objects=lambda _: SimpleNamespace(
        objects=[SimpleNamespace(key=key) for key in (latest, old)]))
    monkeypatch.setattr(site.A, "read_optional_object", lambda _, key: objects[key].encode() if key in objects else None)
    monkeypatch.setattr(site.A, "deploy", lambda *_: pytest.fail("Archive deployed code"))
    monkeypatch.setattr(site.A, "run_remote", lambda *_: pytest.fail("Archive called live engine"))
    report = {"date": "2026-12-11", "run_ts": "repeat", "tickers": 3, "claims": [], "brief": "No verified changes.",
              "notes": {"failed": {}}}
    site.build(disk, tmp_path, report)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert 'href="last-change/index.html">Last brief with changes (2026-12-11-2.md)' in html
    assert (tmp_path / "last-change/brief.md").read_text(encoding="utf-8") == "Revised research"
    archived = (tmp_path / "last-change/index.html").read_text(encoding="utf-8")
    assert "Archived SEC conflict" in archived and "facts.jsonl:L4" in archived
    assert "Archived SEC conflict" not in html
    report["publication_withheld"] = True
    report["claims"] = [claim]
    site.build(disk, tmp_path, report)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "Publication held because the coverage failure budget was exceeded" in html
    assert 'href="last-change/index.html"' in html


def test_archive_reader_holds_previous_brief_during_pending_publication(monkeypatch, tmp_path, capsys):
    from hashlib import sha256
    import io
    from types import SimpleNamespace

    from nightdesk import cli, mcp_server
    old, next_brief = "briefs/2026-12-11.md", "briefs/2026-12-11-2.md"
    claim = {"ticker": "NVDA", "kind": "eps_basis", "text": "Verified claim", "data": {}, "evidence": []}
    old_claims = (json.dumps({**claim, "brief": old, "run": "first"}) + "\n").encode()
    previous_result = json.dumps({"brief": "Previous verified brief"}).encode()
    next_result = json.dumps({"brief": "Next verified brief"}).encode()
    previous_attempt, next_attempt = "a" * 32, "b" * 32
    old_runs = (json.dumps({"ts": "first", "brief": old, "attempt_id": previous_attempt,
                            "result_sha256": sha256(previous_result).hexdigest()}) + "\n").encode()
    next_run = json.dumps({"ts": "next", "brief": next_brief, "attempt_id": next_attempt,
                           "result_sha256": sha256(next_result).hexdigest()}).encode()
    next_result_path = f"attempts/completed/{next_attempt}.json"
    objects = {
        old: b"Previous verified brief",
        next_brief: b"Next verified brief",
        f"attempts/completed/{previous_attempt}.json": previous_result,
        next_result_path: next_result,
        "briefs/claims.jsonl": old_claims + json.dumps({**claim, "brief": next_brief, "run": "next"}).encode(),
        "runs.jsonl": old_runs + next_run,
        ".night-publish.json": json.dumps({"append_files": {
            "briefs/claims.jsonl": len(old_claims), "runs.jsonl": len(old_runs), next_brief: None,
        }}).encode(),
    }
    monkeypatch.setattr(site.A, "read_optional_object", lambda _, key: objects.get(key))
    monkeypatch.setattr(site.A, "connect", lambda *args, **kwargs: object())
    monkeypatch.setattr(site.A, "load_env", lambda: None)

    def read_mcp_brief():
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "nd_brief"}},
        ]
        with monkeypatch.context() as patch:
            patch.setattr("sys.stdin", io.StringIO("".join(json.dumps(request) + "\n" for request in requests)))
            mcp_server.serve()
        hello, tools, brief = map(json.loads, capsys.readouterr().out.splitlines())
        assert hello["result"]["serverInfo"]["name"] == "night-desk"
        assert "nd_brief" in {tool["name"] for tool in tools["result"]["tools"]}
        return json.loads(brief["result"]["content"][0]["text"])

    site.build(object(), tmp_path, brief_file="latest")
    assert (tmp_path / "brief.md").read_bytes() == objects[old]
    assert read_mcp_brief() == {"brief": objects[old].decode(), "file": old}
    cli.cmd_brief(SimpleNamespace(disk=None, file=next_brief))
    assert capsys.readouterr().out.strip() == "No committed brief available for that selection."
    cli.cmd_brief(SimpleNamespace(disk=None, file=None))
    assert capsys.readouterr().out.strip() == objects[old].decode()
    with pytest.raises(SystemExit, match="no archived brief"):
        site.build(object(), tmp_path, brief_file=next_brief)
    del objects[".night-publish.json"]
    site.build(object(), tmp_path, brief_file="latest")
    assert (tmp_path / "brief.md").read_bytes() == objects[next_brief]
    assert read_mcp_brief() == {"brief": objects[next_brief].decode(), "file": next_brief}
    cli.cmd_brief(SimpleNamespace(disk=None, file=next_brief.split("/")[-1]))
    assert capsys.readouterr().out.strip() == objects[next_brief].decode()

    # The journal is gone, but a corrupted result or altered Markdown still cannot be served.
    objects[next_result_path] = b"Corrupted result"
    assert read_mcp_brief() == {"brief": objects[old].decode(), "file": old}
    objects[next_result_path] = next_result
    objects[next_brief] = b"Altered Markdown"
    assert read_mcp_brief() == {"brief": objects[old].decode(), "file": old}
    site.build(object(), tmp_path, brief_file="latest")
    assert (tmp_path / "brief.md").read_bytes() == objects[old]
    cli.cmd_brief(SimpleNamespace(disk=None, file=next_brief))
    assert capsys.readouterr().out.strip() == "No committed brief available for that selection."
