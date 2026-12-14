import pytest

from scripts.replay_bundle import create_manifest, verify_manifest


def test_offline_verifier_checks_dynamic_compare_observation_links(tmp_path):
    from scripts.replay_bundle import verify_offline_links

    names = {"compare.html": None, "release.html": None}
    (tmp_path / "compare.html").write_text(
        '<tr data-release-evidence="release.html#obs-adjusted_eps"></tr>', encoding="utf-8"
    )
    release = tmp_path / "release.html"
    release.write_text('<tr id="obs-adjusted_eps"></tr>', encoding="utf-8")
    verify_offline_links(tmp_path, names)
    release.write_text('<tr id="obs-other"></tr>', encoding="utf-8")
    with pytest.raises(ValueError, match="release.html#obs-adjusted_eps"):
        verify_offline_links(tmp_path, names)


def test_reader_visibility_rejects_interrupted_draft_as_a_committed_brief():
    import json
    from pathlib import Path

    from scripts.replay_bundle import verify_reader_visibility

    path = Path(__file__).resolve().parents[1] / "docs/evidence/brief-reader-visibility.json"
    receipt = json.loads(path.read_bytes())
    verify_reader_visibility(receipt)

    mounted = receipt["readers"]["mounted"]
    for observation in ("during_failure", "after_retry"):
        receipt["staged_sha256"] = mounted[observation]["brief"]["sha256"]
        with pytest.raises(ValueError, match="Interrupted draft matches a committed reader result"):
            verify_reader_visibility(receipt)
    receipt["staged_sha256"] = "z" * 64
    with pytest.raises(ValueError, match="Invalid interrupted draft hash"):
        verify_reader_visibility(receipt)


@pytest.mark.parametrize(("field", "value", "error"), [
    ("fault_hold_ms", -1, "clock values"),
    ("recovery_response_ms", float("inf"), "clock values"),
    ("last_old_probe_start_ms", 99, "does not match its probe"),
    ("start_ms", False, "invalid or out of order"),
])
def test_reader_visibility_rejects_altered_clock_values(field, value, error):
    import json
    from pathlib import Path

    from scripts.replay_bundle import verify_reader_visibility

    path = Path(__file__).resolve().parents[1] / "docs/evidence/brief-reader-visibility-repeat.json"
    receipt = json.loads(path.read_bytes())
    verify_reader_visibility(receipt)
    mounted = receipt["readers"]["mounted"]
    if field == "last_old_probe_start_ms":
        mounted[field] = value
    elif field == "start_ms":
        mounted["polls"][-1][field] = value
    else:
        receipt[field] = value
    with pytest.raises(ValueError, match=error):
        verify_reader_visibility(receipt)


def test_sealed_ranges_show_medians_only_when_the_sample_supports_an_interval():
    from decimal import Decimal

    from bs4 import BeautifulSoup
    from nightdesk.return_study import summarize_returns
    from scripts.replay_bundle import sealed_ranges_table

    returns = [-4, -3, -2, -1, 0, 1, 2, 3]
    sample = summarize_returns([
        {"ticker": "MU", "stock_return": Decimal(value) if value != -4 else None, "return": Decimal(value)}
        for value in returns
    ])
    html = sealed_ranges_table({
        "benchmark": "Nasdaq Composite", "minimum_comparables": 8, "scenarios": {"beat": sample},
    }, [("beat", "Above reference")])
    soup = BeautifulSoup(html, "html.parser")
    stock, benchmark = (cell.get_text(" ") for cell in soup.select("tbody td"))
    assert "Range unavailable (7 comparable events)" in stock
    assert "Median" not in stock
    assert "8 comparable events" in benchmark
    assert "Median -0.50 pp" in benchmark
    assert "3 outperformed, 1 matched, 4 underperformed" in benchmark


def test_bundle_detects_replaced_missing_and_unexpected_files(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", "tested")
    monkeypatch.setenv("NIGHTDESK_PR_HEAD", "head")
    replay = tmp_path / "replay.json"
    replay.write_text("{}", encoding="utf-8")
    manifest = create_manifest(tmp_path)
    assert verify_manifest(tmp_path) == manifest
    assert manifest["workflow"]["pull_request_head"] == "head"
    replay.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="replay.json"):
        verify_manifest(tmp_path)
    replay.unlink()
    (tmp_path / "untracked.html").write_text("new", encoding="utf-8")
    with pytest.raises(ValueError, match="replay.json, untracked.html"):
        verify_manifest(tmp_path)


def test_review_page_links_available_evidence_before_sealing(tmp_path, monkeypatch):
    from scripts.replay_bundle import write_review_page

    (tmp_path / "compare.html").write_text("<html></html>", encoding="utf-8")
    (tmp_path / "return-study.json").write_text('{"input_cases":6,"paired_folds":0}', encoding="utf-8")
    (tmp_path / "consensus-receipts.json").write_text("[]", encoding="utf-8")
    (tmp_path / "replay-cases.json").write_text(
        '[{"case":"nvda-fy27q3","replay":"nvda/replay.json"}]', encoding="utf-8",
    )
    (tmp_path / "nvda").mkdir()
    (tmp_path / "nvda/index.html").write_text("<html></html>", encoding="utf-8")
    (tmp_path / "nvda/call.html").write_text('<table><tr id="obs-current_fy28_growth"></tr></table>', encoding="utf-8")
    monkeypatch.setenv("GITHUB_REPOSITORY", "example/night-desk")
    monkeypatch.setenv("GITHUB_RUN_ID", "42")
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    monkeypatch.setenv("NIGHTDESK_PR_HEAD", "b" * 40)
    write_review_page(tmp_path)
    html = (tmp_path / "review.html").read_text(encoding="utf-8")
    assert 'href="https://github.com/example/night-desk/actions/runs/42"' in html
    assert f'href="https://github.com/example/night-desk/commit/{"a" * 40}"' in html
    assert f'href="https://github.com/example/night-desk/commit/{"b" * 40}"' in html
    assert 'href="compare.html">Compare 6 earnings events' in html
    assert 'href="nvda/index.html">Open NVIDIA Q3 FY2027, the demo replay' in html
    assert 'href="nvda/call.html#obs-current_fy28_growth"' in html
    assert "Check the evidence for NVIDIA growth guidance" in html
    assert 'href="#scenario-evaluation"' in html
    assert 'id="scenario-evaluation" tabindex="-1"' in html
    assert 'href="#verification-receipts"' in html
    assert 'id="verification-receipts" tabindex="-1"' in html
    assert "Review the sealed Micron scenarios" not in html
    assert 'href="consensus-receipts.json"' in html
    assert 'href="sec-exhibit-receipt.json"' not in html
    assert "no events with ranges from both methods" in html
    create_manifest(tmp_path)
    assert "review.html" in verify_manifest(tmp_path)["files"]


def test_collection_discovers_cases_and_uses_only_earlier_cutoffs(tmp_path):
    import csv
    import json
    from decimal import Decimal
    from pathlib import Path

    from scripts.build_replays import build_collection
    from scripts.replay_bundle import EPS_MARKET_CSV, write_review_page

    examples = Path(__file__).resolve().parents[1] / "examples"
    source, destination = tmp_path / "cases", tmp_path / "output"
    source.mkdir()
    for name in ("nvda-fy27q3.json", "avgo-fy25q3.json", "amd-fy25q3.json", "nvda-fy26q4.json"):
        (source / name).write_bytes((examples / name).read_bytes())
    (source / "nvda-market-close-receipt.json").write_text("{}", encoding="utf-8")
    specs = json.loads((examples / "research-checks.json").read_bytes())
    (source / "research-checks.json").write_text(json.dumps(specs[:1]), encoding="utf-8")

    assert build_collection(source, destination) == 4
    before = destination / "avgo-fy25q3/pre-release-scenarios.json"
    assert json.loads(before.read_text(encoding="utf-8"))["pooled_baseline"]["n"] == 0
    before = destination / "nvda-fy26q4/pre-release-scenarios.json"
    assert json.loads(before.read_text(encoding="utf-8"))["pooled_baseline"]["issuers"] == ["AMD", "AVGO"]
    assert (destination / "replay.json").is_file()
    assert json.loads((destination / "return-study.json").read_text(encoding="utf-8"))["input_cases"] == 4

    assert (destination / "input.json").read_bytes() == (source / "nvda-fy27q3.json").read_bytes()
    write_review_page(destination)
    create_manifest(destination)
    verify_manifest(destination)
    brief = destination / "morning-brief.html"
    original_brief = brief.read_text(encoding="utf-8")
    reported = next(row["reported"] for row in json.loads(
        (destination / "replay-observations.json").read_bytes())["observations"] if row["ticker"] == "NVDA")
    for original, altered in (
        ("2.68 USD/share</strong>", "999.99 USD/share</strong>"),
        (f'href="{reported["url"]}">Reported EPS', 'href="https://example.org/other">Reported EPS'),
    ):
        assert original in original_brief
        brief.write_text(original_brief.replace(original, altered, 1), encoding="utf-8")
        create_manifest(destination)
        with pytest.raises(ValueError, match="Morning Brief EPS observations differ"):
            verify_manifest(destination)
    brief.write_text(original_brief, encoding="utf-8")
    create_manifest(destination)
    verify_manifest(destination)

    export = destination / EPS_MARKET_CSV
    export_bytes = export.read_bytes()
    assert b",2.68," in export_bytes

    rows = csv.DictReader(export_bytes.decode("utf-8").splitlines())
    for row in rows:
        stock = (Decimal(row["stock_after_close_usd"]) * Decimal(row["stock_split_factor"])
                 / Decimal(row["stock_before_close_usd"]) - 1) * 100
        index = (Decimal(row["benchmark_after_close_points"]) / Decimal(row["benchmark_before_close_points"]) - 1) * 100
        assert stock == Decimal(row["stock_return_pct"])
        assert index == Decimal(row["benchmark_return_pct"])
        assert stock - index == Decimal(row["benchmark_relative_return_pp"])
    showcase = next(row for row in csv.DictReader(export_bytes.decode("utf-8").splitlines())
                    if row["ticker"] == "NVDA" and row["fiscal_quarter"] == "Q3 FY2027")
    assert showcase["reported_eps_source_url"].endswith("/q3fy27pr.htm")
    assert showcase["reported_eps_source_locator"] == "Q3 FY27 non-GAAP summary, diluted EPS"
    assert showcase["eps_reference_available_at"] < showcase["cutoff"]
    assert showcase["stock_before_close_source_locator"] == "November 17 regular-session Close column"

    export.write_bytes(export_bytes.replace(b"November 17 regular-session Close column",
                                             b"November 17 regular-session Open column", 1))
    create_manifest(destination)
    with pytest.raises(ValueError, match="EPS market CSV differs"):
        verify_manifest(destination)
    export.write_bytes(export_bytes)
    checkpoints = destination / "research-checks.json"
    checkpoint_bytes = checkpoints.read_bytes()
    checkpoints.unlink()
    create_manifest(destination)
    with pytest.raises(ValueError, match="require both the rule definitions and evaluated results"):
        verify_manifest(destination)
    altered_checks = json.loads(checkpoint_bytes)
    altered_checks[0]["threshold"] = "1000"
    checkpoints.write_text(json.dumps(altered_checks), encoding="utf-8")
    create_manifest(destination)
    with pytest.raises(ValueError, match="research checkpoints differ from the bundled replays"):
        verify_manifest(destination)
    checkpoints.write_bytes(checkpoint_bytes)
    original = before.read_bytes()
    preview = json.loads(original)
    preview["pooled_training_inputs"].pop()
    before.write_text(json.dumps(preview), encoding="utf-8")
    create_manifest(destination)
    with pytest.raises(ValueError, match="nvda-fy26q4: pre-release scenarios differ"):
        verify_manifest(destination)
    before.write_bytes(original)
    replay_path = destination / "replay.json"
    report = json.loads(replay_path.read_bytes())
    report[-1]["metrics"]["close_to_close_return_pct"] = "9000.00"
    replay_path.write_text(json.dumps(report), encoding="utf-8")
    create_manifest(destination)
    with pytest.raises(ValueError, match="Replay differs from the pinned input"):
        verify_manifest(destination)


def test_evidence_coverage_rejects_missing_and_stale_case_receipts(tmp_path):
    import json

    from scripts.replay_bundle import verify_evidence_coverage

    from pathlib import Path
    from nightdesk.replay import phases
    from nightdesk.return_study import threshold_sensitivity, validate

    examples = Path(__file__).resolve().parents[1] / "examples"
    source_input = examples / "mu-fy26q3.json"
    input_raw = source_input.read_bytes()
    (tmp_path / "input.json").write_bytes(input_raw)
    stages = phases(input_raw)
    completed = stages[-1]
    captured = json.loads((examples / "nvda-market-close-receipt.json").read_bytes())["windows"]["mu-fy26q3"]
    row = {"case": "case-one", "input_sha256": completed["input_sha256"]}
    (tmp_path / "replay-cases.json").write_text(json.dumps([{**row, "replay": "replay.json", "input": "input.json"}]), encoding="utf-8")
    (tmp_path / "replay.json").write_text(json.dumps(stages), encoding="utf-8")
    (tmp_path / "return-study.json").write_text(json.dumps(validate([completed])), encoding="utf-8")
    (tmp_path / "return-threshold-study.json").write_text(
        json.dumps(threshold_sensitivity([completed])), encoding="utf-8",
    )
    consensus = tmp_path / "consensus-receipts.json"
    reference = completed["observations"]["adjusted_eps_reference"]
    consensus_row = {**row, "source": reference["url"], "eps_usd": reference["value"],
                     "available_for_replay": reference["available"], "cutoff": completed["cutoff"],
                     "timestamp_kind": "sec_filing_acceptance", "document_timestamp": reference["available"]}
    for changed, diagnostic in (({"eps_usd": "999"}, "EPS or source"),
                                ({"document_timestamp": completed["cutoff"]}, "timing")):
        # Keep the case hash fixed while altering the receipt's material fields.
        consensus.write_text(json.dumps([{**consensus_row, **changed}]), encoding="utf-8")
        with pytest.raises(ValueError, match=f"consensus: captured {diagnostic}"):
            verify_evidence_coverage(tmp_path)
    consensus.write_text(json.dumps([consensus_row]), encoding="utf-8")
    market = tmp_path / "market-close-receipt.json"
    market_row = {**captured, **row}
    market.write_text(json.dumps({"windows": {"q1": market_row}}), encoding="utf-8")
    corrupted = {**market_row, "source_rows": {**market_row["source_rows"], "after_close": "999"}}
    market.write_text(json.dumps({"windows": {"q1": corrupted}}), encoding="utf-8")
    with pytest.raises(ValueError, match="captured prices differ.*case-one"):
        verify_evidence_coverage(tmp_path)
    market.write_text(json.dumps({"windows": {"q1": market_row}}), encoding="utf-8")

    coverage = verify_evidence_coverage(tmp_path)["coverage"]
    assert coverage["market"] == {"verified": 1, "status": "complete"}
    assert coverage["sec"] == {"verified": 0, "status": "unavailable"}
    assert coverage["transcript"]["status"] == "unavailable"

    sec_path = tmp_path / "sec-exhibit-receipt.json"
    reported = {key: dict(completed["observations"][key]) for key in ("revenue", "gaap_eps", "adjusted_eps")}
    sec_row = {**row, "url": reported["revenue"]["url"], "accepted_at": reported["revenue"]["available"],
               "observations": reported}
    sec_path.write_text(json.dumps({"q1": sec_row}), encoding="utf-8")
    assert verify_evidence_coverage(tmp_path)["coverage"]["sec"]["verified"] == 1
    reported["adjusted_eps"]["basis"] = "gaap-diluted"
    sec_path.write_text(json.dumps({"q1": sec_row}), encoding="utf-8")
    with pytest.raises(ValueError, match="sec: captured adjusted_eps value, unit or basis differs"):
        verify_evidence_coverage(tmp_path)
    sec_path.unlink()

    report = tmp_path / "evidence-coverage.json"
    report.write_text(json.dumps({"case_count": 1, "coverage": coverage}), encoding="utf-8")
    create_manifest(tmp_path)
    verify_manifest(tmp_path)
    coverage["market"]["verified"] = 0
    report.write_text(json.dumps({"case_count": 1, "coverage": coverage}), encoding="utf-8")
    create_manifest(tmp_path)
    with pytest.raises(ValueError, match="Evidence coverage does not match"):
        verify_manifest(tmp_path)
    source = json.loads(input_raw)["sources"]["current_call"]
    pages = {"sample": {**row, "source_key": "current_call", "receipt": dict(source["receipt"]),
                        "timing": source.get("timing")}}
    (tmp_path / "transcript-receipts.json").write_text(json.dumps(pages), encoding="utf-8")
    (tmp_path / "transcript-archive-receipt.json").write_text(
        json.dumps({"verified_receipts": 1, "paths": {"sample": "archive/path"}}), encoding="utf-8",
    )
    assert verify_evidence_coverage(tmp_path)["coverage"]["transcript"] == {
        "verified": 1, "status": "complete", "cases": {"case-one": ["current_call"]},
    }
    archive_path = tmp_path / "transcript-archive-receipt.json"
    archive = json.loads(archive_path.read_bytes())
    archive["unique_archived_pages"] = 2
    archive_path.write_text(json.dumps(archive), encoding="utf-8")
    with pytest.raises(ValueError, match="page count differs"):
        verify_evidence_coverage(tmp_path)
    archive["unique_archived_pages"] = 1
    archive_path.write_text(json.dumps(archive), encoding="utf-8")
    pages["sample"]["receipt"]["page"] += 1
    (tmp_path / "transcript-receipts.json").write_text(json.dumps(pages), encoding="utf-8")
    with pytest.raises(ValueError, match="Transcript source or extraction receipt differs"):
        verify_evidence_coverage(tmp_path)
    pages["sample"]["receipt"] = source["receipt"]
    pages["sample"]["input_sha256"] = "stale"
    (tmp_path / "transcript-receipts.json").write_text(json.dumps(pages), encoding="utf-8")
    with pytest.raises(ValueError, match="Transcript receipt is unexpected or stale"):
        verify_evidence_coverage(tmp_path)
    (tmp_path / "transcript-receipts.json").unlink()
    market.write_text('{"windows": {}}', encoding="utf-8")
    with pytest.raises(ValueError, match="market.*case-one"):
        verify_evidence_coverage(tmp_path)
    consensus.write_text(json.dumps([{**row, "input_sha256": "stale"}]), encoding="utf-8")
    with pytest.raises(ValueError, match="consensus.*case-one"):
        verify_evidence_coverage(tmp_path)


def test_research_checkpoints_keep_prior_thresholds_and_pending_outcomes():
    import json
    from pathlib import Path

    from nightdesk.replay import replay
    from nightdesk.research_checks import evaluate_checks

    examples = Path(__file__).resolve().parents[1] / "examples"
    spec = json.loads((examples / "research-checks.json").read_text(encoding="utf-8"))
    revenue_band = [item for item in spec if item["reference_observation"] == "revenue_guidance_q4"]
    spec = [item for item in spec if item not in revenue_band]
    band_spec, = [item for item in spec if item.get("lower_band_bp_observation")]
    spec.remove(band_spec)
    micron_spec, = [item for item in spec if item["reference_case"] == "mu-fy26q4"]
    spec.remove(micron_spec)
    broadcom_q2_spec, = [item for item in spec if item["reference_case"] == "avgo-fy26q2"]
    spec.remove(broadcom_q2_spec)
    broadcom_q2 = replay(examples / "avgo-fy26q2.json")
    q2_check, = evaluate_checks([broadcom_q2_spec], {"avgo-fy26q2": broadcom_q2})
    assert q2_check["threshold"] == "22" and q2_check["triggered"] is True
    assert q2_check["outcome_evidence"]["value"] == "22.187"
    assert q2_check["reference_evidence"][0]["url"] == broadcom_q2["observations"]["revenue_guidance"]["url"]
    broadcom_specs = [item for item in spec if item["reference_case"] == "avgo-fy26q4"]
    broadcom_spec, = [item for item in broadcom_specs if item["outcome_case"] == "avgo-fy26q4"]
    spec = [item for item in spec if item not in broadcom_specs]
    broadcom = replay(examples / "avgo-fy26q4.json")
    broadcom_check, = evaluate_checks([broadcom_spec], {"avgo-fy26q4": broadcom})
    assert broadcom_check["threshold"] == "34.8" and broadcom_check["triggered"] is True
    assert broadcom_check["outcome_evidence"]["value"] == "35.442"
    prospective = evaluate_checks([item for item in broadcom_specs if item is not broadcom_spec],
                                  {"avgo-fy26q4": broadcom})
    assert [row["threshold"] for row in prospective] == ["26", "38.7", "66"]
    assert all(row["status"] == "pending" and "triggered" not in row for row in prospective)

    amd_specs = [item for item in spec if item["reference_case"] in ("amd-fy26q1", "amd-fy26q2")]
    amd_cases = {item["reference_case"]: replay(examples / f"{item['reference_case']}.json") for item in amd_specs}
    amd_checks = evaluate_checks(amd_specs, amd_cases)
    assert [(row["threshold"], row["outcome_evidence"]["value"], row["triggered"]) for row in amd_checks] == [
        ("10.1", "10.253", True), ("11.5", "11.536", True),
    ]
    spec = [item for item in spec if item not in amd_specs]
    micron = replay(examples / "mu-fy26q4.json")
    micron_check, = evaluate_checks([micron_spec], {"mu-fy26q4": micron})
    assert micron_check["threshold"] == "51" and micron_check["triggered"] is True
    assert micron_check["outcome_evidence"]["value"] == "54.23"
    with pytest.raises(ValueError, match="after the outcome cutoff"):
        evaluate_checks([{**micron_spec, "outcome_observation": "revenue_guidance"}], {"mu-fy26q4": micron})
    prior = replay(examples / "nvda-fy25q4.json")
    actual = replay(examples / "nvda-fy26q1.json")
    cases = {"nvda-fy25q4": prior, "nvda-fy26q1": actual}
    margin, = evaluate_checks([band_spec], cases)
    assert margin["threshold"] == "70.5" and margin["outcome_evidence"]["value"] == "61.0"
    assert margin["triggered"] is True
    with pytest.raises(ValueError, match="different accounting basis"):
        evaluate_checks([{**band_spec, "outcome_observation": "nvda_gross_margin_excluding_h20"}], cases)
    q3 = replay(examples / "nvda-fy27q3.json")
    avgo = replay(examples / "avgo-fy25q3.json")
    checks = evaluate_checks(spec, {"nvda-fy27q3": q3, "avgo-fy25q3": avgo})
    assert [(x["status"], x["threshold"]) for x in checks] == [
        ("above", "110.16"), ("pending", "72"), ("pending", "71"), ("pending", "75"), ("pending", "17.4"),
    ]
    assert checks[0]["outcome_evidence"]["value"] == "115.8"
    assert "outcome_evidence" not in checks[1]

    assert "triggered" not in checks[2]
    real_q4 = replay(examples / "avgo-fy25q4.json")
    result = evaluate_checks([spec[-1]], {"avgo-fy25q3": avgo, "avgo-fy25q4": real_q4})[0]
    assert result["status"] == "at_or_above" and not result["triggered"]
    assert result["outcome_evidence"]["value"] == "18.015"
    assert real_q4["metrics"]["close_to_close_return_pct"] == "-11.43"
    q4 = {**q3, "cutoff": "2027-02-25T16:00:00-05:00", "input_sha256": "q4",
          "observations": {"current_fy28_growth": {
              "value": "74", "unit": "%", "available": "2027-02-25T17:30:00-05:00",
          }}}
    nvidia_cases = {"nvda-fy27q3": q3, "nvda-fy27q4": q4}
    q4["observations"]["revenue"] = {
        "value": "126.09", "unit": "USD billions", "available": "2027-02-25T16:20:00-05:00",
    }
    floor, ceiling = evaluate_checks(revenue_band, nvidia_cases)
    assert (floor["threshold"], ceiling["threshold"]) == ("126.1", "133.9")
    assert floor["triggered"] and not ceiling["triggered"]
    q4["observations"]["revenue"]["value"] = "133.91"
    floor, ceiling = evaluate_checks(revenue_band, nvidia_cases)
    assert not floor["triggered"] and ceiling["triggered"]
    result, = evaluate_checks([spec[3]], nvidia_cases)
    assert result["triggered"] and result["status"] == "below"
    q4["observations"]["current_fy28_growth"]["value"] = "75"
    result, = evaluate_checks([spec[3]], nvidia_cases)
    assert not result["triggered"] and result["status"] == "at_or_above"
    q4["observations"]["gross_margin"] = {
        "value": "70.99", "unit": "%", "basis": "gaap-gross-margin", "available": "2027-02-25T16:20:00-05:00",
    }
    result, = evaluate_checks([spec[2]], nvidia_cases)
    assert result["triggered"] and result["status"] == "below"
    q4["observations"]["gross_margin"]["value"] = "71.00"
    result, = evaluate_checks([spec[2]], nvidia_cases)
    assert not result["triggered"] and result["status"] == "at_or_above"

    q3["observations"]["revenue_guidance"]["available"] = "2026-11-17T17:00:00-05:00"
    with pytest.raises(ValueError, match="before the outcome cutoff"):
        evaluate_checks(spec, {"nvda-fy27q3": q3, "avgo-fy25q3": avgo})


def test_review_indexes_verified_publisher_pages(tmp_path):
    import json

    from scripts.replay_bundle import transcript_coverage_section

    files = {
        "evidence-coverage.json": {"coverage": {"transcript": {
            "verified": 1, "cases": {"mu": ["call_qa", "current_call"], "avgo": []},
        }}},
        "replay-cases.json": [{"case": "mu", "replay": "replay.json"},
                              {"case": "avgo", "replay": "avgo-replay.json"}],
        "replay.json": [{"ticker": "MU", "quarter": "Q3 FY2026"}],
        "avgo-replay.json": [{"ticker": "AVGO", "quarter": "Q3 FY2026"}],
        "transcript-receipts.json": {"qa": {
            "case": "mu", "source_key": "call_qa",
            "receipt": {"page_url": "https://example.com/call.pdf#page=10", "page": 10},
        }, "remarks": {
            "case": "mu", "source_key": "current_call",
            "receipt": {"page_url": "https://example.com/Q3-Prepared-Remarks.pdf#page=3", "page": 3},
        }},
    }
    for name, body in files.items():
        (tmp_path / name).write_text(json.dumps(body), encoding="utf-8")
    html = transcript_coverage_section(tmp_path, 2)
    assert "Verified pages for 1 of 2 cases." in html
    assert "Questions and answers: 1 of 2" in html
    assert "Current call or prepared remarks: 1 of 2" in html
    assert ">Prepared remarks, page 3</a>" in html
    assert "MU Q3 FY2026" in html
    assert 'href="https://example.com/call.pdf#page=10">Questions and answers, page 10</a>' in html
    assert '<th scope="row">AVGO</th><td>1</td><td>0</td><td>0</td><td>0</td>' in html
    assert 'Cases awaiting publisher evidence (1)' in html
    assert 'href="market.html">AVGO Q3 FY2026</a>' in html

def test_review_shows_walk_forward_counts_and_scores_on_matched_events(tmp_path):
    import json
    from pathlib import Path

    from nightdesk.replay import replay
    from nightdesk.return_study import validate
    from scripts.replay_bundle import (
        study_availability_section, study_event_section, study_issuer_section, study_regime_section, study_score_section,
        threshold_study_section,
    )

    examples = Path(__file__).resolve().parents[1] / "examples"
    replays = [replay(path) for path in sorted(examples.glob("*-fy??q?.json"))]
    study = validate(replays)
    html = study_score_section(study)
    assert "52 eligible events" in html
    amd = next(fold for fold in study["folds"] if fold["ticker"] == "AMD" and fold["quarter"] == "Q3 FY2024")
    assert amd["realized_scenario"] == "meet_or_miss"
    micron = next(fold for fold in study["folds"] if fold["ticker"] == "MU" and fold["quarter"] == "Q1 FY2023")
    assert micron["realized_scenario"] == "meet_or_miss"
    micron_q4 = next(fold for fold in study["folds"] if fold["ticker"] == "MU" and fold["quarter"] == "Q4 FY2022")
    assert micron_q4["realized_scenario"] == "meet_or_miss"
    assert float(micron_q4["observed_stock_return_pct"]) > 0
    assert study["pooled_comparison"]["paired_folds"] == 2
    assert study["pooled_comparison"]["scores"]["pooled_baseline"]["interval_hits"] == 1
    assert study["pooled_comparison"]["scores"]["baseline"]["interval_hits"] == 1
    assert study["scores"]["baseline"]["interval_hits"] == 5
    assert study["scores"]["conditional"]["interval_hits"] == 5
    assert "Stock return (%)" in html and "Benchmark-relative return (pp)" in html
    assert "Issuer history by EPS outcome" in html
    assert html.count("5 of 11 (45.5%)") == 3
    assert "Events available for scoring by method" in html and "Observed coverage" in html
    assert "<td>11</td><td>2</td></tr>" in html
    assert "which becomes known at the release" in html
    assert "10 of 11 matched stock intervals differ" in html
    assert "10 of 11 matched benchmark-relative intervals differ" in html
    assert "Interval scores after removing events or an issuer" in html
    assert "Interval scores by issuer and with equal issuer weight" in html
    assert "Stock · Equal issuer weight" in html
    from decimal import Decimal

    weighted = study["issuer_weighted_comparison"]["stock"]
    assert {ticker: row["events"] for ticker, row in weighted["issuers"].items()} == {"AMD": 1, "MU": 9, "NVDA": 1}
    assert Decimal(weighted["conditional"]) == sum(
        Decimal(row["conditional"]) for row in weighted["issuers"].values()
    ) / 3
    assert weighted["conditional"] != study["stock_return_comparison"]["scores"]["conditional"]["mean_interval_score_pp"]
    assert "Scored benchmark-relative events by issuer are AMD (1), MU (9), NVDA (1)" in html
    assert "Stock return (%)" in html and "4 of 11" in html
    assert 'Stock · one event</th><td>3</td><td>8</td><td>0</td><td>-0.54 to +0.06' in html
    assert 'Benchmark-relative · one event</th><td>0</td><td>11</td><td>0</td><td>-0.67 to -0.08' in html
    market_pages = {fold["input_sha256"]: f'case-{i}/market.html' for i, fold in enumerate(study["folds"])}
    observations = {r["input_sha256"]: r["observations"] for r in replays}
    regimes = study_regime_section(study, market_pages, observations)
    assert "Observed market direction by EPS outcome" in regimes
    assert "Observed market direction by issuer and EPS outcome" in regimes
    assert "NVDA<br>Above EPS reference · Stock (%)</th><td>12</td><td>4</td><td>0</td><td>8</td>" in regimes
    assert "AMD<br>At or below EPS reference · Relative (pp)</th><td>2</td><td>0</td><td>0</td><td>2</td>" in regimes
    assert "NVDA<br>At or below EPS reference" not in regimes
    assert "Review events · Above EPS reference (47)" in regimes
    assert "Review events · At or below EPS reference (5)" in regimes
    assert "Matched EPS reference · Stock (%)</th><td>2</td><td>0</td><td>0</td><td>2</td>" in regimes
    assert "Below EPS reference · Stock (%)</th><td>3</td><td>2</td><td>0</td><td>1</td>" in regimes
    assert "Surprise +0.00 USD/share (+0.00%) · Matched EPS reference" in regimes
    nvda = next(fold for fold in study["folds"] if fold["ticker"] == "NVDA" and fold["quarter"] == "Q4 FY2025")
    target = market_pages[nvda["input_sha256"]]
    assert f'href="{target}#obs-study_eps_reference" aria-label="Reference EPS 0.83 US dollars per share">0.83</a>' in regimes
    assert f'href="{target}#obs-adjusted_eps" aria-label="Reported EPS 0.89 US dollars per share">0.89</a>' in regimes
    assert f'href="{target}#obs-adjusted_eps_reference"' not in regimes
    nvda_row = regimes.split(">NVDA Q4 FY2025</a>", 1)[1].split("</tr>", 1)[0]
    assert "Surprise +0.06 USD/share (+7.23%)" in nvda_row
    micron_loss_row = regimes.split(">MU Q3 FY2023</a>", 1)[1].split("</tr>", 1)[0]
    assert "Surprise +0.15 USD/share</td>" in micron_loss_row
    assert f'href="{market_pages[amd["input_sha256"]]}">AMD Q3 FY2024</a>' in regimes
    assert "AMD Q3 FY2024" not in regimes.split("Review events · At or below EPS reference", 1)[0]
    assert "Above EPS reference<br>Stock (%)</th><td>47</td><td>20</td><td>0</td><td>27</td><td>-2.44</td><td>-17.31 to +18.61</td>" in regimes
    assert "Above EPS reference<br>Relative (pp)</th><td>47</td><td>19</td><td>0</td><td>28</td><td>-1.96</td><td>-16.08 to +16.59</td>" in regimes
    assert "At or below EPS reference<br>Stock (%)</th><td>5</td><td>2</td><td>0</td><td>3</td>" in regimes
    assert "Newsquawk consensus<br>Above EPS reference · Stock (%)</th><td>29</td><td>12</td><td>0</td><td>17</td>" in regimes
    assert "Issuer guidance midpoint<br>Above EPS reference · Stock (%)</th><td>17</td><td>7</td><td>0</td><td>10</td>" in regimes
    assert "Zacks consensus<br>Above EPS reference · Stock (%)</th><td>1</td><td>1</td><td>0</td><td>0</td>" in regimes
    issuers = study_issuer_section(study)
    assert 'MU</th><td>20</td><td>9</td><td>9</td>' in issuers
    assert 'NVDA</th><td>12</td><td>1</td><td>1</td>' in issuers
    assert 'AMD</th><td>12</td><td>1</td><td>1</td>' in issuers
    assert 'AVGO</th><td>8</td><td>0</td><td>0</td>' in issuers

    cases = [{"input_sha256": row["input_sha256"], "replay": f'case-{i}/replay.json'}
             for i, row in enumerate(study["folds"] + study["excluded_input_cases"])]
    (tmp_path / "replay-cases.json").write_text(json.dumps(cases), encoding="utf-8")
    availability = study_availability_section(tmp_path, study)
    broadcom_q2 = availability.split("AVGO Q2 FY2026</a>", 1)[1].split("</tr>", 1)[0]
    assert "Observed -12.59%<br>Range unavailable" in broadcom_q2
    assert "Observed -12.50 pp<br>Range unavailable" in broadcom_q2
    assert "<summary>Evidence at cutoff</summary>" in broadcom_q2
    assert "AVGO Q1 FY2026</a>" in broadcom_q2
    assert "Excluded candidates across the study universe" in broadcom_q2
    assert "Outcome unavailable at cutoff" in broadcom_q2
    assert "AVGO Q3 FY2026" not in broadcom_q2
    events = study_event_section(tmp_path, study)
    assert "<td>-7.044</td><td>-8.909 to +2.511<br>Inside</td>" in events
    assert "<td>-7.042 to +2.974<br>Outside</td>" in events
    assert events.count("<br>Outside</td>") == 25
    assert events.count("<br>Inside</td>") == 19
    assert "MU Q3 FY2026" in events and "MU Q4 FY2026" in events
    assert events.count("Prior events used</summary>") == 11
    assert "MU Q1 FY2023</a> · Issuer history" in events
    assert "MU Q2 FY2023</a> · Issuer history" in events
    assert "MU Q1 FY2024</a> · Both ranges" in events
    assert "/market.html" in events
    assert "Observed returns and the comparable-issuer range" in events
    assert events.count("Inside peer range") == 2
    assert events.count("Peer events used (12)") == 1
    peer_details = events.split("Peer events used (12)", 1)[1].split("</details>", 1)[0]
    assert "AMD (8), AVGO (4)" in peer_details
    assert "AMD Q1 FY2024" in peer_details
    assert "AMD Q2 FY2024" in peer_details
    assert "AVGO (6), NVDA (9)" in events
    assert "NVDA" not in peer_details
    assert "Re-fit after removing one peer issuer" in events
    assert "AMD</th><td>1 · AVGO</td><td>4 stock, 4 relative</td><td>Unavailable</td>" in events
    assert "AVGO</th><td>1 · AMD</td><td>8 stock, 8 relative</td><td>Unavailable</td>" in events
    from nightdesk.return_study import threshold_sensitivity

    sensitivity = threshold_sensitivity([replay(path) for path in sorted(examples.glob("*-fy??q?.json"))])
    (tmp_path / "return-threshold-study.json").write_text(json.dumps(sensitivity), encoding="utf-8")
    at_ten = sensitivity["comparisons"][1]
    assert at_ten["threshold_pct"] == 10
    assert at_ten["excluded_nonpositive_references"] == 5
    assert at_ten["regimes"]["at_least_threshold"] == {
        "events": 9, "paired_relative": 0, "paired_stock": 0,
    }
    assert sensitivity["comparisons"][0]["regimes"]["at_least_threshold"]["paired_stock"] == 3
    html = threshold_study_section(tmp_path)
    assert "At or above +10%" in html
    assert "Interval scores against issuer history at each threshold" in html
    assert sensitivity["common_scored_events"] == {"stock": 1, "benchmark_relative": 1}
    assert [(row["ticker"], row["quarter"]) for row in at_ten["matched_scores"]["stock"]["events"]] == [("AMD", "Q2 FY2026"), ("MU", "Q4 FY2026")]
    events = sensitivity["comparisons"][0]["matched_scores"]["stock"]["events"]
    assert [(row["ticker"], row["quarter"]) for row in events] == [("MU", "Q2 FY2026"), ("MU", "Q3 FY2026"), ("MU", "Q4 FY2026")]
    assert "MU Q4 FY2026" in html
    assert [(row["ticker"], row["quarter"]) for row in sensitivity["comparisons"][2]["matched_scores"]["stock"]["events"]] == [("NVDA", "Q4 FY2026"), ("AMD", "Q1 FY2026"), ("AMD", "Q2 FY2026"), ("MU", "Q4 FY2026")]


def test_review_displays_unavailable_consensus_beside_verified_sec_and_market(tmp_path):
    import json
    from pathlib import Path

    from nightdesk.replay import replay
    from scripts.replay_bundle import core_coverage_section, verify_consensus_receipt

    report = {"case_count": 28, "coverage": {
        "sec": {"status": "complete", "verified": 28},
        "market": {"status": "complete", "verified": 28},
        "consensus": {"status": "partial", "verified": 27, "unavailable": ["nvda-fy26q1"]},
    }}
    (tmp_path / "evidence-coverage.json").write_text(json.dumps(report), encoding="utf-8")
    html = core_coverage_section(tmp_path, {"nvda-fy26q1": "nvda-fy26q1/index.html"})
    assert html.count(">28 of 28</td>") == 2
    assert '27 of 28<br>Unavailable for <a href="nvda-fy26q1/index.html">NVDA FY26Q1</a>' in html
    receipt = {"case": "nvda-fy26q1", "status": "unavailable", "reason": "no_verified_comparable_eps_reference"}
    examples = Path(__file__).resolve().parents[1] / "examples"
    verify_consensus_receipt(receipt, replay(examples / "nvda-fy26q1.json"))
    with pytest.raises(ValueError, match="unavailable status differs"):
        verify_consensus_receipt(receipt, replay(examples / "nvda-fy25q4.json"))


def test_micron_analyst_call_links_are_limited_to_cases_in_the_bundle():
    from scripts.replay_bundle import micron_analyst_calls

    assert micron_analyst_calls({}) == ""
    html = micron_analyst_calls({"mu-fy26q3": "mu-fy26q3/index.html"})
    assert 'href="mu-fy26q3/index.html">Micron Q3 FY2026 replay</a>' in html
    assert "Official analyst webcast page" in html and 'datetime="2026-06-24"' in html
    assert "Verification against the original webcast audio remains pending" in html
    assert "695617-q3-2026-post-call/" in html
    assert "events.q4inc.com/attendee/315432329" in html
    assert "Q3-FY26-Prepared-Remarks.pdf#page=10" in html
    assert "742832-q4-2026-post-call/" not in html
    both = micron_analyst_calls({f"mu-fy26q{q}": f"mu-fy26q{q}/index.html" for q in (3, 4)})
    assert "742832-q4-2026-post-call/" in both
    assert "Q4-FY26-Prepared-Remarks.pdf#page=5" in both
    assert "for Idaho ID1 at mid-2027 and ID2 at late 2028" in both
    assert "Q4 FY2026" not in html


def test_consensus_download_retries_transient_gateway_errors(monkeypatch, capsys):
    from io import BytesIO
    from urllib.error import HTTPError
    from scripts import check_consensus

    url = "https://www.newsquawk.com/research_sheets/39997/download"
    waits = []

    class Response(BytesIO):
        def geturl(self):
            return url

    responses = iter((502, 503, Response(b"%PDF-example"), 403, 502, 502, 502))

    def open_source(request, timeout):
        assert request.full_url == url and timeout == 20
        value = next(responses)
        if isinstance(value, int):
            raise HTTPError(url, value, "test response", None, None)
        return value

    monkeypatch.setattr(check_consensus, "urlopen", open_source)
    monkeypatch.setattr(check_consensus.time, "sleep", waits.append)
    assert check_consensus.download(url) == b"%PDF-example"
    assert waits == [1, 2]
    with pytest.raises(HTTPError) as permanent:
        check_consensus.download(url, context="nvda-fy25q4 primary EPS reference")
    assert "nvda-fy25q4 primary EPS reference returned HTTP 403" in capsys.readouterr().err
    assert permanent.value.code == 403 and waits == [1, 2]
    with pytest.raises(HTTPError) as exhausted:
        check_consensus.download(url)
    assert exhausted.value.code == 502 and waits == [1, 2, 1, 2]


def test_bundle_rejects_offline_links_without_a_destination(tmp_path):
    case = tmp_path / "case"
    case.mkdir()
    (tmp_path / "evidence.html").write_text('<p id="reported-eps">EPS</p>', encoding="utf-8")
    page = case / "index.html"
    page.write_text('<a href="../evidence.html#reported%2Deps">Evidence</a>', encoding="utf-8")
    create_manifest(tmp_path)
    verify_manifest(tmp_path)

    page.write_text('<a href="../evidence.html#missing">Evidence</a>'
                    '<a href="../missing.json">Receipt</a>', encoding="utf-8")
    create_manifest(tmp_path)
    with pytest.raises(ValueError, match=r"case/index.html: ../evidence.html#missing.*../missing.json"):
        verify_manifest(tmp_path)


def test_retained_consensus_extract_rederives_eps_with_source_and_timestamp():
    import json
    from copy import deepcopy
    from pathlib import Path

    from nightdesk.replay import replay
    from scripts.check_consensus import verify
    from scripts.replay_bundle import verify_consensus_receipt

    examples = Path(__file__).resolve().parents[1] / "examples"
    case_id = "amd-fy26q3"
    case = examples / f"{case_id}.json"
    retained = json.loads((examples / "retained-consensus-extracts.json").read_bytes())[case_id]
    receipt = verify(case, None, retained=retained)
    assert receipt["evidence_mode"] == "retained_extract" and receipt["eps_usd"] == "1.94"
    verify_consensus_receipt(receipt, replay(case))
    changed = deepcopy(receipt)
    changed["matched_text"] = changed["matched_text"].replace("1.94", "1.95")
    with pytest.raises(ValueError, match="retained extract differs"):
        verify_consensus_receipt(changed, replay(case))

    primary_case = examples / "nvda-fy25q4.json"
    extracts = json.loads((examples / "retained-consensus-extracts.json").read_bytes())
    primary = verify(primary_case, None, retained=extracts["nvda-fy25q4:primary"], primary=True)
    assert primary["timestamp_kind"] == "publisher_revision"
    assert primary["evidence_mode"] == "retained_extract" and primary["eps_usd"] == "0.85"
    verify_consensus_receipt(primary, replay(primary_case), primary=True)
    with pytest.raises(ValueError, match="invalid retained consensus extract"):
        verify_consensus_receipt(primary, replay(primary_case))
    altered = {**primary, "matched_text": primary["matched_text"].replace("$0.85", "$0.86")}
    with pytest.raises(ValueError, match="retained extract differs"):
        verify_consensus_receipt(altered, replay(primary_case), primary=True)

def test_micron_revenue_bridge_reconciles_units_with_consolidated_total(tmp_path):
    import json

    from nightdesk.revenue_bridge import UNITS, micron_revenue_bridge, verify_micron_revenue_bridge
    from scripts.replay_bundle import micron_revenue_section

    rows = ["Revenue $ 54,229 $ 41,456 $ 11,315 $ 54,229 $ 41,456 $ 11,315",
            "Quarterly Business Unit Financial Results", "FQ4-26 FQ3-26 FQ4-25"]
    for name, values in zip(UNITS, ("16,283 $ 13,769", "18,002 $ 11,524",
                                   "13,114 $ 11,521", "6,824 $ 4,634"), strict=True):
        rows.extend([name, "", "Revenue", f"$ {values} $ 1"])
    rows.append("Business Outlook")
    bridge = micron_revenue_bridge("\n".join(rows).encode())
    verify_micron_revenue_bridge(bridge)
    import copy

    tampered = copy.deepcopy(bridge)
    tampered["units"][0]["line_text"] = "$ 0 $ 0 $ 1"
    with pytest.raises(ValueError, match="differs from its hash"):
        verify_micron_revenue_bridge(tampered)
    tampered = copy.deepcopy(bridge)
    tampered["units"][0]["current"] += 1
    tampered["units"][0]["change"] += 1
    tampered["remainder"]["current"] -= 1
    tampered["remainder"]["change"] -= 1
    with pytest.raises(ValueError, match="differ from the retained SEC line"):
        verify_micron_revenue_bridge(tampered)
    with pytest.raises(ValueError, match="does not reconcile"):
        verify_micron_revenue_bridge({**bridge, "remainder": {"current": 0, "prior": 0, "change": 0}})
    assert bridge["total"]["change"] == 12773
    assert bridge["units"][1]["change"] == 6478 and bridge["units"][1]["line"] == 11
    assert bridge["remainder"] == {"current": 6, "prior": 8, "change": -2}
    assert sum(row["change"] for row in bridge["units"]) + bridge["remainder"]["change"] == 12773
    with pytest.raises(ValueError, match="quarter columns"):
        micron_revenue_bridge("\n".join(rows).replace("FQ4-26 FQ3-26", "FQ3-26 FQ4-26").encode())
    (tmp_path / "sec-exhibit-receipt.json").write_text(json.dumps({
        "mu-fy26q4": {"url": "https://www.sec.gov/example", "revenue_bridge": bridge},
    }), encoding="utf-8")
    html = micron_revenue_section(tmp_path)
    assert "Core Data Center Business Unit</th><td>11,524</td><td>18,002</td><td>+6,478</td>" in html
    assert "The guidance ceiling is a company-wide figure." in html
    assert "Read the retained SEC revenue lines" in html
    assert "$ 18,002 $ 11,524 $ 1" in html

def test_nvidia_split_receipt_cross_checks_original_share_basis():
    from pathlib import Path

    from nightdesk.replay import replay
    from scripts.replay_bundle import verify_nvidia_split

    example = Path(__file__).resolve().parents[1] / "examples" / "nvda-fy25q1.json"
    case = replay(example)
    receipts = {"fy25q2": {"accepted_at": "2024-08-28T16:20:00-04:00", "lines": 100,
                           "stock_split": {"effective_date": "2024-06-07", "new_shares_per_old_share": 10,
                                           "post_split_figures_retroactively_adjusted": True,
                                           "line": 28, "line_sha256": "a" * 64}}}
    verify_nvidia_split(receipts, {example.stem: case})
    case["observations"]["adjusted_eps_reference"]["share_basis"] = "Post-split shares"
    with pytest.raises(ValueError, match="share basis disagrees"):
        verify_nvidia_split(receipts, {example.stem: case})

def test_consensus_calendar_timestamp_requires_the_publisher_to_link_its_pdf():
    from scripts.check_consensus import linked_calendar_publication

    raw = (b'<time datetime="2026-05-01T20:29:00Z"></time>'
           b'<a href="https://newsquawk.com/research_sheets/41124/download">Report</a>')
    assert linked_calendar_publication(
        raw, "https://www.newsquawk.com/research_sheets/41124/download",
    ).isoformat() == "2026-05-01T20:29:00+00:00"
    with pytest.raises(ValueError, match="does not link this earnings calendar"):
        linked_calendar_publication(raw, "https://www.newsquawk.com/research_sheets/41834/download")


def test_micron_guidance_comparison_keeps_midpoint_and_band_separate():
    import json
    from pathlib import Path

    from nightdesk.replay import replay
    from scripts.replay_bundle import micron_guidance_comparison

    examples = Path(__file__).resolve().parents[1] / "examples"
    prior = replay(examples / "mu-fy26q4.json")
    reference = json.loads((examples / "upcoming/mu-fy27q1.json").read_bytes())["eps_reference"]

    assert "37.15 to 39.15 USD/share" in micron_guidance_comparison(reference, prior)
    for result, expected in (("37.14", "below"), ("37.15", "within"), ("38.14", "within"),
                             ("39.15", "within"), ("39.16", "above")):
        assert f"Reported EPS was {expected} this band." in micron_guidance_comparison(reference, prior, result)
    assert not micron_guidance_comparison({**reference, "value": "38.16"}, prior)



def test_tonight_links_latest_archived_replay_without_the_curated_case(tmp_path):
    import json

    from scripts.build_replays import ROOT, build_collection
    from scripts.replay_bundle import create_manifest, verify_manifest, write_review_page

    source = tmp_path / "inputs"
    source.mkdir()
    for name in ("amd-fy26q3.json", "mu-fy26q4.json"):
        (source / name).write_bytes((ROOT / "examples" / name).read_bytes())
    review = tmp_path / "review"
    assert build_collection(source, review) == 2
    write_review_page(review)
    create_manifest(review)
    verify_manifest(review)

    from scripts.review_workspaces import WORKSPACE_SCRIPT_NAME

    workspace_script = review / WORKSPACE_SCRIPT_NAME
    original_script = workspace_script.read_bytes()
    workspace_script.write_bytes(original_script + b"\n/* altered */\n")
    create_manifest(review)
    with pytest.raises(ValueError, match="Workspace script differs from the verified implementation"):
        verify_manifest(review)
    workspace_script.write_bytes(original_script)

    calendar = review / "calendar-mu-2026-12-17.ics"
    original = calendar.read_bytes()
    assert b"DTSTART:20261217T213000Z" in original
    calendar.write_bytes(original.replace(b"DTSTART:20261217T213000Z", b"DTSTART:20261217T220000Z"))
    create_manifest(review)
    with pytest.raises(ValueError, match="Earnings calendar download differs from the sourced feed"):
        verify_manifest(review)

    calendar.write_bytes(original)
    proof = review / "proof.html"
    original_proof = proof.read_bytes()
    comparison_cell = b"<td>0.964 s</td><td>0.774 s</td>"
    assert original_proof.count(comparison_cell) == 1
    proof.write_bytes(original_proof.replace(comparison_cell, b"<td>0.964 s</td><td>0.700 s</td>"))
    create_manifest(review)
    with pytest.raises(ValueError, match="Proof does not display the verified reader visibility repetition"):
        verify_manifest(review)
    proof.write_bytes(original_proof)

    week = review / "earnings-week.html"
    html = week.read_text(encoding="utf-8")
    assert "2026-12-17T16:30:00-05:00" in html
    week.write_text(html.replace("2026-12-17T16:30:00-05:00", "2026-12-17T17:30:00-05:00"), encoding="utf-8")
    create_manifest(review)
    with pytest.raises(ValueError, match="Earnings Week differs from the sourced calendar feed"):
        verify_manifest(review)

    week.write_text(html, encoding="utf-8", newline="\n")
    repeat_path = review / "archil-incremental-sweep-repeat.json"
    repeat = json.loads(repeat_path.read_bytes())
    repeat["samples"][0]["total_seconds"] += 0.1
    repeat_path.write_text(json.dumps(repeat), encoding="utf-8")
    create_manifest(review)
    with pytest.raises(ValueError, match="missing pinned Archil run provenance"):
        verify_manifest(review)

    html = (review / "review.html").read_text(encoding="utf-8")
    assert 'href="release.html" data-latest-replay>Latest archived replay · AMD · Q3 FY2026' in html
    assert "Featured replay · NVDA" not in html
