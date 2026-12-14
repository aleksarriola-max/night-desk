from datetime import datetime
from pathlib import Path

import pytest

from nightdesk.scenario_capture import encode, prepare


def test_capture_uses_only_sources_available_at_the_actual_cutoff():
    now = datetime.fromisoformat("2026-02-25T15:59:30-05:00")
    examples = Path(__file__).resolve().parents[1] / "examples"
    target = {
        "ticker": "NVDA", "quarter": "Q4 FY2026", "benchmark": "Nasdaq Composite",
        "scheduled_release": {"at": "2026-02-25T16:20:00-05:00", "url": "https://example.org/calendar"},
        "study_cohort": {
            "eps_basis": "issuer-adjusted-diluted",
            "eps_adjustment_policy": "excludes-stock-based-compensation",
            "estimate_method": "newsquawk-reported-consensus",
            "market_window": "regular-close-to-next-regular-close",
            "price_basis": "regular-close-split-adjusted",
        },
        "eps_reference": {"available": "2026-02-25T20:57:00Z", "value": "1.54",
                          "unit": "USD/share", "basis": "issuer-adjusted-diluted",
                          "url": "https://example.org/estimate", "locator": "Adjusted EPS consensus"},
        "adjusted_eps_result": "1.62",
    }
    history = [examples / "nvda-fy26q3.json", examples / "nvda-fy27q3.json"]
    packet = prepare(encode(target), history, now)
    scenario = packet["scenario"]
    assert scenario["cutoff"] == now.isoformat()
    assert scenario["scenarios"]["beat"]["n"] == 1
    assert b"adjusted_eps_result" not in encode(packet)
    with pytest.raises(ValueError, match="already started"):
        prepare(encode(target), [], datetime.fromisoformat("2026-02-25T16:20:00-05:00"))
    target["eps_reference"]["available"] = "2026-02-25T21:00:00Z"
    with pytest.raises(ValueError, match="not yet available"):
        prepare(encode(target), [], now)


def test_reconcile_keeps_the_sealed_reference_and_validates_the_timing(tmp_path):
    import hashlib
    import json
    from types import SimpleNamespace

    from nightdesk.scenario_capture import reconcile

    examples = Path(__file__).resolve().parents[1] / "examples"
    case = json.loads((examples / "nvda-fy26q4.json").read_bytes())
    actual_raw = encode(case)
    target = {
        "ticker": case["ticker"], "quarter": case["quarter"], "benchmark": case["benchmark"],
        "study_cohort": case["study_cohort"], "surprise_threshold_pct": "10",
        "scheduled_release": {"at": "2026-02-25T16:20:00-05:00", "url": "https://example.org/calendar"},
        "eps_reference": {
            "available": "2026-02-25T20:57:00Z", "value": "1.61", "unit": "USD/share",
            "basis": "issuer-adjusted-diluted", "url": "https://example.org/estimate",
            "locator": "Synthetic reference for timing test",
        },
    }
    now = datetime.fromisoformat("2026-02-25T15:59:30-05:00")
    packet = prepare(encode(target), [examples / "nvda-fy26q3.json"], now)
    digest = hashlib.sha256(encode(packet)).hexdigest()
    body = {
        "schema": 1, "packet": packet, "input_path": f"replays/scenario-inputs/{digest}.json",
        "proof": {"payload_sha256": digest, "observed_by_archil": "2026-02-25T20:59:32Z"},
    }
    seal_digest = hashlib.sha256(encode(body)).hexdigest()
    receipt = {**body, "archive_path": f"replays/scenario-seals/{seal_digest}.json"}
    files = {receipt["archive_path"]: encode(body), body["input_path"]: encode(packet)}
    disk = SimpleNamespace(get_object=files.__getitem__)
    from nightdesk.scenario_capture import read_seal

    assert read_seal(disk, seal_digest) == receipt
    result = reconcile(receipt, actual_raw, disk=disk)
    assert result["checked_on_archil"] is True
    assert result["sealed_eps_reference"]["value"] == "1.61"
    assert result["reported_adjusted_eps"]["value"] == "1.62"
    assert result["eps_surprise_usd_per_share"] == "0.01"
    assert float(result["eps_surprise_pct"]) == pytest.approx(0.621118)
    assert result["realized_scenario"] == "below_threshold"
    assert result["observed_equity_return_pct"] == "-5.46"
    assert result["interval_covered"] is None

    sec_case = {**case, "sources": {**case["sources"], "release": {
        **case["sources"]["release"], "timing_basis": "sec_filing_acceptance",
        "accession": "0001045810-26-000019",
    }}}
    sec_result = reconcile(receipt, encode(sec_case), disk=disk)
    assert sec_result["checked_on_archil"] is True
    assert not sec_result.get("checked_release_archive")
    assert sec_result["actual_release"]["accession"] == "0001045810-26-000019"
    assert sec_result["reported_adjusted_eps"] == result["reported_adjusted_eps"]

    case_at_release = {**case, "observations": {key: value for key, value in case["observations"].items()
                                               if key not in {"after_close", "benchmark_after_close"}}}
    case_at_release.pop("market_window")
    preview = reconcile(receipt, encode(case_at_release), disk=disk, release_only=True)
    assert preview["status"] == "market_not_evaluated"
    assert preview["reported_adjusted_eps"] == result["reported_adjusted_eps"]
    assert preview["realized_scenario"] == result["realized_scenario"]
    assert "interval_covered" not in preview and "observed_equity_return_pct" not in preview

    from scripts.restore_review_seals import reconcile_available, reconcile_release

    name = "sample-pre-release-seal.json"
    outcomes = tmp_path / "cases"
    outcomes.mkdir()
    reconcile_available(tmp_path, {name: receipt}, outcomes, disk)
    outcome_path = tmp_path / "sample-pre-release-outcome.json"
    assert not outcome_path.exists()
    (tmp_path / name).write_bytes(encode(receipt))
    from scripts.replay_bundle import create_manifest, sealed_scenarios_section, verify_manifest

    reconcile_release(tmp_path, {name: receipt}, encode(case_at_release), disk)
    release_path = tmp_path / "sample-pre-release-release-receipt.json"
    assert json.loads(release_path.read_bytes()) == preview
    html = sealed_scenarios_section(tmp_path)
    assert "Reported EPS 1.62 USD/share. Surprise +0.01 USD/share. Outcome: Below +10%" in html
    assert "Release reconciled · Awaiting market closes" in html
    assert "The threshold is met at 1.771 USD/share or higher." in html
    assert 'scope="row">At least +10%</th>' in html
    assert 'scope="row">Below +10%</th>' in html
    assert 'scope="col">Return versus Nasdaq Composite</th>' in html
    assert 'Range unavailable (' in html
    assert "Return scoring is pending" in html
    create_manifest(tmp_path)
    verify_manifest(tmp_path)
    release_path.write_bytes(encode({**preview, "realized_scenario": "at_least_threshold"}))
    create_manifest(tmp_path)
    with pytest.raises(ValueError, match="release receipt differs"):
        verify_manifest(tmp_path)
    release_path.write_bytes(encode(preview))
    (outcomes / "nvda-fy26q4.json").write_bytes(actual_raw)
    reconcile_available(tmp_path, {name: receipt}, outcomes, disk)
    assert json.loads(outcome_path.read_bytes()) == result

    from scripts.replay_bundle import verify_bundle_outcomes

    (tmp_path / name).write_bytes(encode(receipt))
    inputs = {("NVDA", case["quarter"]): actual_raw}
    verify_bundle_outcomes(tmp_path, inputs)
    with pytest.raises(ValueError, match="no matching seal and replay"):
        verify_bundle_outcomes(tmp_path, {})
    html = sealed_scenarios_section(tmp_path)
    assert "Market window reconciled" in html
    assert "1.61 USD/share" in html
    assert "Reported EPS 1.62 USD/share. Surprise +0.01 USD/share versus the sealed reference (+0.62%)" in html
    assert "From 2026-02-25 close to 2026-02-26 close, stock -5.46%" in html
    assert "Relative to Nasdaq Composite" in html
    assert "Outcome: Below +10%" in html
    assert "Open the official release" in html
    assert "Stock return interval unavailable for the realized scenario." in html
    result["sealed_stock_range_pct"] = ["-6.00", "-4.00"]
    result["stock_interval_covered"] = True
    result["sealed_range_pp"] = ["-2.00", "+2.00"]
    result["interval_covered"] = False
    outcome_path.write_bytes(encode(result))
    with pytest.raises(ValueError, match="outcome differs"):
        verify_bundle_outcomes(tmp_path, inputs)
    html = sealed_scenarios_section(tmp_path)
    assert "Stock return was inside the sealed interval (-6.00 to -4.00 %)." in html
    assert "Relative return was outside the sealed interval (-2.00 to +2.00 percentage points)." in html

    registry = tmp_path / "registry.json"
    registry.write_bytes(encode({name: seal_digest}))
    create_manifest(tmp_path)
    verify_manifest(tmp_path, seal_registry=registry)
    registry.write_bytes(encode({name: "a" * 64}))
    create_manifest(tmp_path)
    with pytest.raises(ValueError, match="pinned registry"):
        verify_manifest(tmp_path, seal_registry=registry)
    packet["scenario"]["eps_reference"]["value"] = "1.99"
    (tmp_path / name).write_bytes(encode(receipt))
    create_manifest(tmp_path)
    with pytest.raises(ValueError, match="invalid scenario seal"):
        verify_manifest(tmp_path)
    packet["scenario"]["eps_reference"]["value"] = "1.61"

    case["sources"]["release"]["available"] = "2026-02-25T15:59:31-05:00"
    with pytest.raises(ValueError, match="before the actual release"):
        reconcile(receipt, encode(case))
    packet["scenario"]["eps_reference"]["value"] = "1.62"
    with pytest.raises(ValueError, match="hashes do not match"):
        reconcile(receipt, actual_raw)


def test_micron_has_opposite_moves_after_large_guidance_beats():
    import json

    examples = Path(__file__).resolve().parents[1] / "examples"
    target = (examples / "upcoming/mu-fy27q1.json").read_bytes()
    history = sorted(examples.glob("mu-fy??q?.json"))
    now = datetime.fromisoformat("2026-12-12T08:30:00-05:00")
    scenarios = prepare(target, history, now)["scenario"]["scenarios"]
    high = scenarios["at_least_threshold"]
    assert high["stock_directions"] == {"up": 2, "flat": 0, "down": 4}
    assert high["stock_range_pct"] is None
    assert scenarios["below_threshold"]["stock_n"] == 9
    pinned = json.loads((examples / "upcoming/micron-pre-release-seal.json").read_bytes())
    assert pinned["packet"]["scenario"]["scenarios"]["below_threshold"]["stock_n"] == 4

    from nightdesk.replay import replay
    from nightdesk.return_study import validate

    study = validate([replay(case_path) for case_path in history])
    latest = study["folds"][-1]
    assert study["paired_folds"] == study["stock_return_comparison"]["paired_folds"] == 9
    assert latest["quarter"] == "Q4 FY2026"
    assert latest["scenarios"]["beat"]["stock_n"] == 16
    assert latest["scenarios"]["beat"]["stock_range_pct"] is not None


def test_prepare_micron_release_from_archived_sec_exhibit(monkeypatch, tmp_path, capsys):
    import hashlib
    import json
    from types import SimpleNamespace

    from nightdesk import cli
    from nightdesk.scenario_capture import reconcile

    examples = Path(__file__).resolve().parents[1] / "examples"
    target = json.loads((examples / "upcoming/mu-fy27q1-beat.json").read_bytes())
    target["quarter"] = "Q2 FY2023"
    target["scheduled_release"]["at"] = "2023-03-28T16:00:00-04:00"
    target["eps_reference"].update(value="-0.62", available="2022-12-21T16:00:43-05:00")
    now = datetime.fromisoformat("2023-03-28T15:59:30-04:00")
    packet = prepare(encode(target), [], now)
    digest = hashlib.sha256(encode(packet)).hexdigest()
    body = {"schema": 1, "packet": packet, "input_path": f"replays/scenario-inputs/{digest}.json",
            "proof": {"payload_sha256": digest, "observed_by_archil": now.isoformat()}}
    seal_path = f"replays/scenario-seals/{hashlib.sha256(encode(body)).hexdigest()}.json"
    receipt = {**body, "archive_path": seal_path}
    accession = "0000723125-23-000018"
    filename = "a2023q2ex991-pressrelease.htm"
    base = "https://www.sec.gov/Archives/edgar/data/723125/000072312523000018"
    archive = f"corpus/MU/exhibits/{accession}-{filename}.txt"
    raw = (b"Micron announced results for its second quarter of fiscal 2023, which ended March 2, 2023.\n"
           b"GAAP net loss of $2.31 billion, or $2.12 per diluted share\n"
           b"Non-GAAP net loss of $2.08 billion, or $1.91 per diluted share\n"
           b"Revenue of $3,690 million versus $4,090 million for the prior quarter.\n")
    exhibit = {"type": "EX-99.1", "url": f"{base}/{filename}", "path": archive,
               "sha256": hashlib.sha256(raw).hexdigest(), "lines": 4}
    manifest = {"acc": accession, "index_url": f"{base}/{accession}-index.htm",
                "accepted_eastern": "2023-03-28T16:01:45", "exhibits": [exhibit]}
    objects = {seal_path: encode(body), body["input_path"]: encode(packet),
               f"corpus/MU/exhibits/{accession}.json": encode(manifest), archive: raw}
    disk = SimpleNamespace(get_object=objects.__getitem__, list_objects=lambda prefix: SimpleNamespace(
        objects=[SimpleNamespace(key=key) for key in objects if key.startswith(prefix)]))
    seal_file, output = tmp_path / "seal.json", tmp_path / "release.json"
    seal_file.write_bytes(encode(receipt))
    monkeypatch.setattr(cli.A, "connect", lambda *args, **kwargs: disk)
    args = SimpleNamespace(disk="isolated", seal=seal_file, accession=accession, output=output)
    cli.cmd_prepare_micron_release(args)
    explicit = output.read_bytes()
    args.accession = None
    cli.cmd_prepare_micron_release(args)
    assert output.read_bytes() == explicit
    duplicate = "0000723125-23-000019"
    extra = f"corpus/MU/exhibits/{duplicate}-{filename}.txt"
    objects[extra] = raw
    cli.cmd_prepare_micron_release(args)
    objects[f"corpus/MU/exhibits/{duplicate}.json"] = b"{}"
    with pytest.raises(SystemExit, match="Multiple archived exhibits"):
        cli.cmd_prepare_micron_release(args)
    assert output.read_bytes() == explicit
    del objects[f"corpus/MU/exhibits/{duplicate}.json"]
    original = objects.pop(archive)
    with pytest.raises(SystemExit, match="No committed SEC exhibit found for Micron"):
        cli.cmd_prepare_micron_release(args)
    objects[archive] = original

    from nightdesk.scenario_capture import micron_release_from_archive

    manifest_key = f"corpus/MU/exhibits/{accession}.json"
    renamed = f"corpus/MU/exhibits/{accession}-earnings-release.html.txt"
    objects[renamed] = objects.pop(archive)
    objects[manifest_key] = encode({**manifest, "exhibits": [
        {**exhibit, "path": renamed, "url": f"{base}/earnings-release.html"},
    ]})
    discovered = json.loads(micron_release_from_archive(receipt, None, disk))
    assert discovered["sources"]["release"]["archive_path"] == renamed
    assert discovered["observations"]["adjusted_eps"]["value"] == "-1.91"
    objects[archive] = objects.pop(renamed)
    objects[manifest_key] = encode(manifest)
    outcome = reconcile(receipt, output.read_bytes(), disk=disk, release_only=True)
    assert outcome["reported_adjusted_eps"]["value"] == "-1.91"
    assert outcome["reported_adjusted_eps"]["locator"] == f"{archive}:L3"
    assert outcome["reported_gaap_eps"]["value"] == "-2.12"
    assert outcome["reported_gaap_eps"]["locator"] == f"{archive}:L2"
    assert outcome["reported_revenue"]["value"] == "3.69"
    assert outcome["reported_revenue"]["unit"] == "USD billions"
    assert outcome["reported_revenue"]["locator"] == f"{archive}:L4"
    assert outcome["actual_release"]["timing_basis"] == "sec_filing_acceptance"
    assert outcome["actual_release"]["available"] == "2023-03-28T16:01:45-04:00"
    assert outcome["eps_surprise_usd_per_share"] == "-1.29"
    assert outcome["status"] == "market_not_evaluated"
    assert outcome["checked_release_archive"]
    changed = json.loads(output.read_bytes())
    changed["observations"]["adjusted_eps"]["value"] = "-1.92"
    with pytest.raises(ValueError, match="differs from the archived SEC exhibit"):
        reconcile(receipt, encode(changed), disk=disk, release_only=True)
    changed = json.loads(output.read_bytes())
    changed["observations"]["gaap_eps"]["value"] = "-1.91"
    with pytest.raises(ValueError, match="differs from the archived SEC exhibit"):
        reconcile(receipt, encode(changed), disk=disk, release_only=True)

    historical = json.loads((examples / "mu-fy23q2.json").read_bytes())
    captured = json.loads((examples / "nvda-market-close-receipt.json").read_bytes())["windows"]["mu-fy23q2"]
    market = {**captured, "ticker": "MU", "benchmark": historical["benchmark"],
              "captured_at": "2023-03-29T16:10:00-04:00",
              "window": historical["market_window"],
              "sources": {"equity": historical["sources"]["prices"], "benchmark": historical["sources"]["benchmark"]}}
    market_file, complete_file = tmp_path / "market.json", tmp_path / "complete.json"
    market_file.write_bytes(encode(market))
    cli.cmd_complete_market_replay(SimpleNamespace(release=output, market=market_file, output=complete_file))
    completed = reconcile(receipt, complete_file.read_bytes(), disk=disk)
    assert completed["observed_equity_return_pct"] == "7.19"
    assert round(float(completed["observed_relative_return_pp"]), 2) == 5.39
    assert json.loads(complete_file.read_bytes())["seal_cutoff"] == now.isoformat()
    assert completed["checked_release_archive"]
    assert completed["market_evidence"]["closes"]["after_close"]["value"] == "63.54"
    assert completed["market_evidence"]["documents"]["benchmark_close"]["url"] == historical["sources"]["benchmark"]["url"]
    market["benchmark"] = "Different benchmark"
    market_file.write_bytes(encode(market))
    with pytest.raises(ValueError, match="issuer or benchmark differs"):
        cli.cmd_complete_market_replay(SimpleNamespace(release=output, market=market_file, output=complete_file))

    from nightdesk.market_capture import CALENDAR, MarketClosesPending, capture

    def fetch(url):
        if url == CALENDAR:
            document = (b"<table><tr><th>Holiday</th><th>Date</th><th>Market Status</th></tr>"
                        b"<tr><td>Good Friday</td><td>April 07, 2023</td><td>Closed</td></tr></table>")
        elif "fred.stlouisfed.org" in url:
            document = b"observation_date,NASDAQCOM\n2023-03-28,11716.080\n2023-03-29,11926.240\n"
        else:
            document = (b"<table><tr><th>Date</th><th>Close</th></tr><tr><th>Mar 28</th><td>59.28</td></tr>"
                        b"<tr><th>Mar 29</th><td>63.54</td></tr></table>")
        (tmp_path / hashlib.sha256(document).hexdigest()).write_bytes(document)
        return document

    verified = capture(json.loads(output.read_bytes()), now=datetime.fromisoformat(market["captured_at"]), fetch=fetch)
    market_file.write_bytes(encode(verified))
    cli_args = SimpleNamespace(release=output, market=market_file, output=complete_file, market_documents=tmp_path)
    cli.cmd_complete_market_replay(cli_args)
    accepted = complete_file.read_bytes()
    assert reconcile(receipt, accepted, disk=disk)["observed_equity_return_pct"] == "7.19"
    reconcile_args = SimpleNamespace(disk="isolated", seal=seal_file, outcome=complete_file,
                                     verify_on_disk=True, release_only=False,
                                     market_receipt=market_file, market_documents=tmp_path)
    capsys.readouterr()
    cli.cmd_reconcile_scenario(reconcile_args)
    verified_result = json.loads(capsys.readouterr().out)
    assert verified_result["checked_market_documents"]
    assert verified_result["checked_release_archive"]
    altered = json.loads(accepted)
    altered["observations"]["after_close"]["value"] = "63.55"
    complete_file.write_bytes(encode(altered))
    with pytest.raises(SystemExit, match="Completed replay differs"):
        cli.cmd_reconcile_scenario(reconcile_args)
    assert not capsys.readouterr().out
    complete_file.write_bytes(accepted)

    threshold_target = {**target, "surprise_threshold_pct": "10",
                        "eps_reference": {**target["eps_reference"], "value": "0.62"}}
    threshold_packet = prepare(encode(threshold_target), [], now)
    threshold_digest = hashlib.sha256(encode(threshold_packet)).hexdigest()
    threshold_body = {"schema": 1, "packet": threshold_packet,
                      "input_path": f"replays/scenario-inputs/{threshold_digest}.json",
                      "proof": {"payload_sha256": threshold_digest, "observed_by_archil": now.isoformat()}}
    threshold_path = f"replays/scenario-seals/{hashlib.sha256(encode(threshold_body)).hexdigest()}.json"
    objects[threshold_path] = encode(threshold_body)
    objects[threshold_body["input_path"]] = encode(threshold_packet)
    threshold_file = tmp_path / "threshold-seal.json"
    threshold_file.write_bytes(encode({**threshold_body, "archive_path": threshold_path}))
    reconcile_args.additional_seal = [threshold_file]
    cli.cmd_reconcile_scenario(reconcile_args)
    baseline, threshold = json.loads(capsys.readouterr().out)
    assert baseline["realized_scenario"] == "meet_or_miss"
    assert threshold["realized_scenario"] == "below_threshold"
    assert all(result["checked_market_documents"] and result["checked_on_archil"] for result in (baseline, threshold))
    assert baseline["outcome_input_sha256"] == threshold["outcome_input_sha256"]
    from scripts.replay_bundle import create_manifest, sealed_scenarios_section, verify_manifest
    from scripts.restore_review_seals import reconcile_market

    review = tmp_path / "review"
    review.mkdir()
    first_name, second_name = "any-beat-pre-release-seal.json", "threshold-pre-release-seal.json"
    review_seals = {first_name: receipt, second_name: json.loads(threshold_file.read_bytes())}
    for name, seal in review_seals.items():
        (review / name).write_bytes(encode(seal))
    reconcile_market(review, review_seals, output.read_bytes(), verified, tmp_path, disk)
    create_manifest(review)
    verify_manifest(review)
    html = sealed_scenarios_section(review)
    assert html.count("stock +7.19%") == 2 and "Return scoring is pending" not in html
    assert html.count("Issuer guidance midpoint:") == 2
    assert html.count("Adjusted diluted EPS") == 2
    assert html.count("Market window: regular close to the next regular close.") == 2
    assert html.count("Read the archived SEC exhibit") == 2
    from scripts.advance_micron_review import build_review, review_status

    registry = tmp_path / "seal-registry.json"
    registry.write_bytes(encode({name: Path(seal["archive_path"]).stem for name, seal in review_seals.items()}))
    assert review_status(disk, registry=registry, now=now)["status"] == "awaiting_scheduled_release"
    before_acceptance = datetime.fromisoformat("2023-03-28T16:01:44-04:00")
    assert review_status(disk, registry=registry, now=before_acceptance)["status"] == "awaiting_sec_archive"
    after_acceptance = datetime.fromisoformat("2023-03-28T16:01:45-04:00")
    status = review_status(disk, registry=registry, now=after_acceptance)
    assert status["status"] == "release_verified" and status["seals_checked"] == 2
    sealed_release = json.loads(output.read_bytes())
    issuer = sealed_release["sources"]["release"]
    candidate = {"accession": issuer["accession"], "edgar_exhibit": issuer["url"],
                 "edgar_accepted_at": "2023-03-28T20:01:45+00:00",
                 "fiscal_period_end": sealed_release["quarter_end"],
                 "exhibit_text_sha256": issuer["archive_sha256"]}
    with monkeypatch.context() as patch:
        patch.setattr("scripts.advance_micron_review.find_micron_edgar_release",
                      lambda *args, fetch: fetch())
        status_options = {"registry": registry, "now": after_acceptance}
        assert review_status(disk, edgar_fetch=lambda: None, **status_options)["edgar_corroboration"] == "awaiting_edgar_release"
        confirmed = review_status(disk, edgar_fetch=lambda: candidate, **status_options)
        assert confirmed["edgar_corroboration"] == "confirmed" and confirmed["edgar"] == candidate
        with pytest.raises(ValueError, match="Public EDGAR release differs"):
            review_status(disk, edgar_fetch=lambda: {**candidate, "fiscal_period_end": "2023-01-01"}, **status_options)
        with pytest.raises(ValueError, match="Public EDGAR release differs"):
            review_status(disk, edgar_fetch=lambda: {**candidate, "exhibit_text_sha256": "0" * 64}, **status_options)
    exhibit_bytes = objects.pop(archive)
    assert review_status(disk, registry=registry, now=now)["status"] == "awaiting_scheduled_release"
    after_schedule = datetime.fromisoformat("2023-03-28T17:00:00-04:00")
    assert review_status(disk, registry=registry, now=after_schedule)["status"] == "awaiting_sec_archive"
    objects[archive] = exhibit_bytes
    release_review = tmp_path / "release-review"
    market_review = tmp_path / "market-review"
    result = build_review(release_review, disk, stage="release", registry=registry)
    assert result["seals_checked"] == 2
    assert build_review(release_review, None, stage="release", registry=registry) == {**result, "reused": True}
    with pytest.raises(ValueError, match="different stage"):
        build_review(release_review, None, stage="market", registry=registry)
    with pytest.raises(ValueError, match="different EDGAR accession"):
        build_review(release_review, None, stage="release", registry=registry, accession="0000723125-99-000001")
    from scripts.replay_bundle import PUBLIC_EXHIBIT, create_manifest

    def public_fetch(url):
        assert url == exhibit["url"]
        return b"<pre>" + exhibit_bytes + b"</pre>"

    with pytest.raises(ValueError, match="lacks the public SEC exhibit"):
        build_review(release_review, None, stage="release", registry=registry, edgar_fetch=public_fetch)
    corroborated = tmp_path / "corroborated-review"
    with pytest.raises(ValueError, match="Public SEC exhibit text differs"):
        build_review(corroborated, disk, stage="release", registry=registry, edgar_fetch=lambda url: b"<p>Wrong text</p>")
    assert not corroborated.exists()
    result = build_review(corroborated, disk, stage="release", registry=registry, edgar_fetch=public_fetch)
    assert result["public_exhibit_checked"] is True
    evidence = corroborated / "sealed-release-evidence.html"
    assert "Download the original SEC response" in evidence.read_text(encoding="utf-8")
    assert build_review(corroborated, None, stage="release", registry=registry, edgar_fetch=public_fetch)["reused"]
    (corroborated / PUBLIC_EXHIBIT).write_bytes(b"<p>Changed raw public exhibit</p>")
    create_manifest(corroborated)
    with pytest.raises(ValueError, match="Public SEC exhibit text differs"):
        build_review(corroborated, None, stage="release", registry=registry)

    initial_release_page = (release_review / "review.html").read_bytes()

    def incomplete_market(url):
        if "fred.stlouisfed.org" in url:
            return b"observation_date,NASDAQCOM\n2023-03-28,11716.080\n"
        return fetch(url)

    with pytest.raises(MarketClosesPending, match="Awaiting the next published"):
        build_review(market_review, disk, stage="market", registry=registry, fetch=incomplete_market)
    assert not market_review.exists()
    assert (release_review / "review.html").read_bytes() == initial_release_page
    bad_calendar = tmp_path / "wrong-calendar.html"
    bad_calendar.write_text("different calendar", encoding="utf-8")
    good_calendar = tmp_path / "nasdaq-calendar.html"
    good_calendar.write_bytes(fetch(CALENDAR))

    def fetch_without_calendar(url):
        assert not url.startswith(CALENDAR.partition("?")[0])
        return fetch(url)

    with pytest.raises(ValueError, match="Nasdaq calendar download failed"):
        build_review(market_review, disk, stage="market", registry=registry, fetch=fetch_without_calendar,
                     calendar_document=bad_calendar)
    assert not market_review.exists()
    result = build_review(market_review, disk, stage="market", registry=registry, fetch=fetch_without_calendar,
                          calendar_document=good_calendar, edgar_fetch=public_fetch)
    assert result["seals_checked"] == 2 and result["public_exhibit_checked"] is True
    assert build_review(market_review, None, stage="market", registry=registry) == {**result, "reused": True}
    with pytest.raises(ValueError, match="different stage"):
        build_review(market_review, None, stage="release", registry=registry)
    with pytest.raises(ValueError, match="different Nasdaq calendar"):
        build_review(market_review, None, stage="market", registry=registry, calendar_document=bad_calendar)
    market_input = json.loads((market_review / "sealed-market/market.json").read_bytes())
    assert market_input["sources"]["calendar"]["sha256"] == hashlib.sha256(fetch(CALENDAR)).hexdigest()
    assert (release_review / "sealed.html").read_text(encoding="utf-8").count("Return scoring is pending") == 2
    assert (market_review / "sealed.html").read_text(encoding="utf-8").count("stock +7.19%") == 2
    market_page = market_review / "review.html"
    original_page = market_page.read_bytes()
    market_page.write_bytes(original_page + b" ")
    with pytest.raises(ValueError, match="Replay bundle files changed: review.html"):
        build_review(market_review, None, stage="market", registry=registry)
    assert market_page.read_bytes() == original_page + b" "
    market_page.write_bytes(original_page)

    assert html.count("GAAP diluted EPS -2.12 USD/share") == 2
    assert html.count("Reported revenue 3.69 USD billions") == 2
    assert html.count('href="sealed-release-evidence.html#reported_adjusted_eps"') == 2
    evidence_page = review / "sealed-release-evidence.html"
    evidence_text = evidence_page.read_text(encoding="utf-8")
    assert 'id="reported_adjusted_eps" tabindex="-1"' in evidence_text
    assert "Non-GAAP net loss of $2.08 billion, or $1.91 per diluted share" in evidence_text
    evidence_page.write_text(evidence_text.replace("$1.91", "$1.92"), encoding="utf-8")
    create_manifest(review)
    with pytest.raises(ValueError, match="Rendered release evidence differs"):
        verify_manifest(review)
    evidence_page.write_text(evidence_text, encoding="utf-8")
    bundled_exhibit = review / "sealed-release" / Path(archive).name
    saved_exhibit = bundled_exhibit.read_bytes()
    bundled_exhibit.write_bytes(saved_exhibit.replace(b"1.91", b"1.92"))
    create_manifest(review)
    with pytest.raises(ValueError, match="bundled SEC exhibit failed verification"):
        verify_manifest(review)
    bundled_exhibit.write_bytes(saved_exhibit)
    second_market = review / "threshold-pre-release-market-receipt.json"
    saved = second_market.read_bytes()
    second_market.unlink()
    create_manifest(review)
    with pytest.raises(ValueError, match="cover every seal"):
        verify_manifest(review)
    second_market.write_bytes(saved)
    quote_receipt = review / "sealed-market/market.json"
    altered_market = json.loads(quote_receipt.read_bytes())
    altered_market["source_rows"]["after_close"] = "63.55"
    quote_receipt.write_bytes(encode(altered_market))
    create_manifest(review)
    with pytest.raises(ValueError, match="Market receipt differs"):
        verify_manifest(review)

    reconcile_args.additional_seal = [seal_file]
    with pytest.raises(SystemExit, match="same scenario seal"):
        cli.cmd_reconcile_scenario(reconcile_args)
    assert not capsys.readouterr().out

    verified["source_rows"]["after_close"] = "63.55"
    market_file.write_bytes(encode(verified))
    with pytest.raises(SystemExit, match="Market evidence verification failed"):
        cli.cmd_complete_market_replay(cli_args)
    assert complete_file.read_bytes() == accepted

    objects[archive] = raw.replace(b"1.91", b"1.92")
    with pytest.raises(SystemExit, match="integrity check"):
        cli.cmd_prepare_micron_release(args)



def test_micron_fourth_quarter_archive_excludes_full_year_highlights():
    import hashlib
    import json
    from types import SimpleNamespace

    from nightdesk.scenario_capture import micron_release_from_archive

    case = json.loads((Path(__file__).resolve().parents[1] / "examples/mu-fy23q4.json").read_bytes())
    seen = datetime.fromisoformat("2023-09-27T15:59:30-04:00")
    reference = case["observations"]["adjusted_eps_reference"]
    target = {**case, "scheduled_release": {"at": case["cutoff"], "url": case["sources"]["release"]["url"]},
              "eps_reference": {**reference, **case["sources"]["prior"]}}
    packet = prepare(encode(target), [], seen)
    digest = hashlib.sha256(encode(packet)).hexdigest()
    body = {"schema": 1, "packet": packet, "input_path": f"replays/scenario-inputs/{digest}.json",
            "proof": {"payload_sha256": digest, "observed_by_archil": seen.isoformat()}}
    seal_path = f"replays/scenario-seals/{hashlib.sha256(encode(body)).hexdigest()}.json"
    accession = "0000723125-23-000051"
    archive = f"corpus/MU/exhibits/{accession}-a2023q4ex991-pressrelease.htm.txt"
    exhibit = (b"Micron announced results for its fourth quarter and full year of fiscal 2023, which ended August 31, 2023.\n"
               b"Fiscal Q4 2023 highlights\nRevenue of $4.01 billion\nNon-GAAP net loss of $1.18 billion, or $1.07 per diluted share\n"
               b"Fiscal 2023 highlights\nRevenue of $15.54 billion\nNon-GAAP net loss of $4.86 billion, or $4.45 per diluted share\n")
    url = case["sources"]["release"]["url"]
    manifest = {"acc": accession, "index_url": url.rsplit("/", 1)[0] + f"/{accession}-index.htm",
                "accepted_eastern": "2023-09-27T16:00:28", "exhibits": [{"type": "EX-99.1", "url": url,
                "path": archive, "sha256": hashlib.sha256(exhibit).hexdigest(), "lines": exhibit.count(b"\n")}]}
    objects = {seal_path: encode(body), body["input_path"]: encode(packet), archive: exhibit,
               f"corpus/MU/exhibits/{accession}.json": encode(manifest)}
    released = json.loads(micron_release_from_archive({**body, "archive_path": seal_path}, accession,
                                                     SimpleNamespace(get_object=objects.__getitem__)))
    assert released["observations"]["adjusted_eps"]["value"] == "-1.07"
    assert released["observations"]["adjusted_eps"]["locator"] == f"{archive}:L4"
    assert released["observations"]["revenue"]["value"] == "4.01"


def test_micron_capture_waits_for_the_next_session_and_both_stock_closes(tmp_path):
    from hashlib import sha256
    from nightdesk.market_capture import CALENDAR, capture, verify_documents
    from scripts.advance_micron_review import market_status

    release = {"ticker": "MU", "benchmark": "Nasdaq Composite",
               "sources": {"release": {"available": "2024-06-18T16:02:00-04:00"}}}
    now = datetime.fromisoformat("2024-06-20T17:00:00-04:00")
    fred = b"observation_date,NASDAQCOM\n2024-06-18,17000\n2024-06-19,.\n2024-06-20,17100\n"
    equity = (b"<table><tr><th>Date</th><th>Close</th></tr>"
              b"<tr><th>Jun 18</th><td>101.25</td></tr><tr><th>Jun 20</th><td>105.00</td></tr></table>")
    calendar = (b"<table><tr><th>Holiday</th><th>Date</th><th>Market Status</th></tr>"
                b"<tr><td>Juneteenth</td><td>June 19, 2024</td><td>Closed</td></tr></table>")

    def fetch(url):
        if url == CALENDAR:
            return calendar
        return fred if "fred.stlouisfed.org" in url else equity

    def calendar_only(url):
        assert url == CALENDAR
        return calendar

    release_at = release["sources"]["release"]["available"]
    from urllib.error import HTTPError

    def calendar_forbidden(url):
        assert url in (CALENDAR, CALENDAR.partition("?")[0])
        raise HTTPError(url, 403, "Forbidden", None, None)

    with pytest.raises(ValueError, match="Nasdaq calendar download failed.*--calendar-document"):
        market_status(release_at, now, fetch=calendar_forbidden)

    before_close = datetime.fromisoformat("2024-06-20T15:59:59-04:00")
    pending = market_status(release_at, before_close, fetch=calendar_only)
    assert pending["status"] == "awaiting_next_regular_close"
    assert pending["after_close"] == "2024-06-20T16:00:00-04:00"
    assert "source_rows" not in pending
    ready = market_status(release_at, now, fetch=fetch)
    assert ready["status"] == "market_inputs_available"
    assert ready["source_rows"]["after_close"] == "105.00"
    receipt = capture(release, now=now, fetch=fetch)
    assert receipt["window"]["after_close"] == "2024-06-20T16:00:00-04:00"
    assert receipt["intervening_closed_weekdays"] == {"2024-06-19": "."}
    assert receipt["sources"]["calendar"]["confirmed_closed_dates"] == ["2024-06-19"]
    assert receipt["source_rows"]["after_close"] == "105.00"
    for document in (calendar, fred, equity):
        (tmp_path / sha256(document).hexdigest()).write_bytes(document)
    verify_documents(release, receipt, tmp_path)
    fred = fred.replace(b"2024-06-19,.\n", b"")
    assert capture(release, now=now, fetch=fetch)["intervening_closed_weekdays"] == {"2024-06-19": ""}
    published_calendar = calendar
    calendar = calendar.replace(b"Closed", b"1:00 p.m.")
    with pytest.raises(ValueError, match="Nasdaq calendar does not confirm closure on 2024-06-19"):
        capture(release, now=now, fetch=fetch)
    calendar = published_calendar
    early = b"<tr><td>Early Close</td><td>June 20, 2024</td><td>1:00 p.m. ET</td></tr>"
    calendar = calendar.replace(b"</table>", early + b"</table>")
    assert capture(release, now=now, fetch=fetch)["window"]["after_close"] == "2024-06-20T13:00:00-04:00"
    with pytest.raises(ValueError, match="Requested close differs from the Nasdaq calendar on 2024-06-20"):
        capture(release, now=now, fetch=fetch, next_close=datetime.strptime("16:00", "%H:%M").time())
    equity = equity.replace(b"<tr><th>Jun 20</th><td>105.00</td></tr>", b"")
    delayed_equity = market_status(release_at, now, fetch=fetch)
    assert delayed_equity["status"] == "awaiting_market_closes"
    assert delayed_equity["missing_closes"] == {"after_close": "2024-06-20"}
    # A later benchmark row must not replace the scheduled session just because its price is missing.
    full_index = fred
    fred = b"observation_date,NASDAQCOM\n2024-06-18,17000\n2024-06-21,17200\n"
    delayed_both = market_status(release_at, now, fetch=fetch)
    assert delayed_both["missing_closes"] == {"after_close": "2024-06-20",
                                              "benchmark_after_close": "2024-06-20"}
    fred = full_index
    with pytest.raises(ValueError, match="Awaiting Micron stock closes"):
        capture(release, now=now, fetch=fetch)
    fred = fred.split(b"2024-06-20")[0]
    with pytest.raises(ValueError, match="Awaiting the next published Nasdaq Composite close"):
        capture(release, now=now, fetch=fetch)



def test_micron_market_download_retries_temporary_timeout(monkeypatch):
    from nightdesk import market_capture as market

    responses = iter([TimeoutError("first response timed out"), b"source bytes"])
    delays = []

    def download(_):
        response = next(responses)
        if isinstance(response, TimeoutError):
            raise response
        return response

    monkeypatch.setattr(market, "download", download)
    monkeypatch.setattr(market, "sleep", delays.append)
    assert market.fetch_market_document("https://example.org/quotes") == b"source bytes"
    assert delays == [1]


@pytest.mark.parametrize("forbidden", [True, False])
def test_micron_calendar_falls_back_to_official_canonical_url(forbidden):
    from urllib.error import HTTPError
    from nightdesk.market_capture import CALENDAR, CALENDAR_CANONICAL, read_nasdaq_calendar

    official = (
        b"<table><tr><th>Holiday</th><th>Date</th><th>Market Status</th></tr>"
        b"<tr><td>Christmas Day</td><td>December 25, 2026</td><td>Closed</td></tr></table>"
    )
    requested = []

    def fetch(url):
        requested.append(url)
        if url == CALENDAR:
            if forbidden:
                raise HTTPError(url, 403, "Forbidden", None, None)
            return b"<html>Access denied</html>"
        assert url == CALENDAR_CANONICAL
        return official

    assert read_nasdaq_calendar(fetch, year=2026) == official
    assert requested == [CALENDAR, CALENDAR_CANONICAL]
    with pytest.raises(ValueError, match="no session exceptions for 2027"):
        read_nasdaq_calendar(fetch, year=2027)


def test_micron_market_falls_back_to_fred_table_with_explicit_closure():
    from datetime import date
    from nightdesk.market_capture import BENCHMARK_TABLE, benchmark_closes

    document = b"<pre>\n  #2024-06-17|18.200\n  #2024-06-18|19.100\n  #2024-06-19|       .\n  #2024-06-20|20.200\n</pre>"

    def fetch(url):
        if url != BENCHMARK_TABLE:
            raise TimeoutError("FRED CSV timed out")
        return document

    rows, url, raw = benchmark_closes(date(2024, 6, 18), fetch)
    assert rows == {"2024-06-18": "19.100", "2024-06-19": ".", "2024-06-20": "20.200"}
    assert (url, raw) == (BENCHMARK_TABLE, document)


def test_micron_market_verifies_retained_documents_and_rejects_changed_prices(tmp_path):
    from datetime import datetime
    from hashlib import sha256
    from nightdesk.market_capture import BENCHMARK_TABLE, capture, verify_documents
    from urllib.error import URLError

    case = {"ticker": "MU", "benchmark": "Nasdaq Composite",
            "sources": {"release": {"available": "2023-03-28T16:05:00-04:00"}}}
    equity = (b"<table><tr><th>Date</th><th>Close</th></tr><tr><th>Mar 28</th><td>59.28</td></tr>"
              b"<tr><th>Mar 29</th><td>63.54</td></tr></table>")
    benchmark = b"#2023-03-28|11716.080\n#2023-03-29|11926.240\n"

    def fetch(url):
        if "/graph/" in url:
            raise URLError("CSV unavailable")
        raw = benchmark if url == BENCHMARK_TABLE else equity
        (tmp_path / sha256(raw).hexdigest()).write_bytes(raw)
        return raw

    receipt = capture(case, now=datetime.fromisoformat("2023-03-29T17:00:00-04:00"), fetch=fetch)
    verify_documents(case, receipt, tmp_path)
    receipt["source_rows"]["after_close"] = "63.55"
    with pytest.raises(ValueError, match="receipt differs"):
        verify_documents(case, receipt, tmp_path)
    (tmp_path / sha256(equity).hexdigest()).write_bytes(equity + b"\n")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_documents(case, receipt, tmp_path)


def test_micron_edgar_lookup_checks_period_and_cutoff_before_archive():
    import hashlib
    import json

    from scripts.advance_micron_review import find_micron_edgar_release

    accession = "0000723125-26-000018"
    start = datetime.fromisoformat("2026-09-30T16:00:00-04:00")
    accepted = "2026-09-30T20:02:22+00:00"
    end = datetime.fromisoformat(accepted)
    submissions = {"filings": {"recent": {
        "accessionNumber": [accession], "form": ["8-K"], "items": ["2.02, 9.01"],
        "acceptanceDateTime": [accepted],
    }}}
    folder = "/Archives/edgar/data/723125/000072312526000018"
    path = f"{folder}/a2026q4ex991-pressrelease.htm"
    html = f'<table><tr><td>2</td><td>Release</td><td><a href="{path}">PDF</a></td><td>EX-99.1</td></tr></table>'
    index = f"https://www.sec.gov{folder}/{accession}-index.htm"
    body = b"<p>Micron announced results for its fourth quarter of fiscal 2026, which ended September 3, 2026.</p>"
    sources = {"https://data.sec.gov/submissions/CIK0000723125.json": json.dumps(submissions).encode(),
               index: html.encode(), f"https://www.sec.gov{path}": body}
    match = find_micron_edgar_release("Q4 FY2026", start, end, fetch=sources.__getitem__)
    assert match["accession"] == accession and match["edgar_exhibit"] == "https://www.sec.gov" + path
    assert match["edgar_accepted_at"] == accepted
    assert match["exhibit_sha256"] == hashlib.sha256(body).hexdigest()
    expected_text = b"Micron announced results for its fourth quarter of fiscal 2026, which ended September 3, 2026.\n"
    assert match["exhibit_text_sha256"] == hashlib.sha256(expected_text).hexdigest()
    assert match["fiscal_period_end"] == "2026-09-03"
    assert find_micron_edgar_release("Q1 FY2027", start, end, fetch=sources.__getitem__) is None
    assert find_micron_edgar_release("Q4 FY2026", start, start, fetch=sources.__getitem__) is None
    sources[f"https://www.sec.gov{path}"] = body.replace(b"fourth quarter", b"third quarter")
    assert find_micron_edgar_release("Q4 FY2026", start, end, fetch=sources.__getitem__) is None
    alternate = f"{folder}/earnings-release.html"
    extra_row = html[html.index("<tr>"):html.index("</table>")].replace(path, alternate)
    sources[index] = html.replace("</table>", extra_row + "</table>").encode()
    sources[f"https://www.sec.gov{alternate}"] = body
    match = find_micron_edgar_release("Q4 FY2026", start, end, fetch=sources.__getitem__)
    assert match["edgar_exhibit"] == "https://www.sec.gov" + alternate
    sources[f"https://www.sec.gov{path}"] = body
    with pytest.raises(ValueError, match="Multiple EDGAR exhibits match"):
        find_micron_edgar_release("Q4 FY2026", start, end, fetch=sources.__getitem__)
    sources[f"https://www.sec.gov{path}"] = b"<p>Unrelated canonical filename.</p>"
    sources[f"https://www.sec.gov{alternate}"] = b"<p>A differently named exhibit for a different event.</p>"
    assert find_micron_edgar_release("Q4 FY2026", start, end, fetch=sources.__getitem__) is None


def test_public_micron_status_never_claims_archil_verification(monkeypatch):
    from scripts import advance_micron_review as review

    def edgar_lookup(quarter, scheduled, observed, *, fetch):
        assert quarter == "Q1 FY2027"
        assert scheduled <= observed
        return fetch()

    monkeypatch.setattr(review, "find_micron_edgar_release", edgar_lookup)
    before = datetime.fromisoformat("2026-12-17T15:59:59-05:00")
    cutoff = datetime.fromisoformat("2026-12-17T16:00:00-05:00")
    calendar = b"""<table><tr><th>Holiday</th><th>Date</th><th>Market Status</th></tr>
    <tr><td>Christmas Day</td><td>December 25, 2026</td><td>Closed</td></tr></table>"""

    def calendar_only(url):
        assert url == review.CALENDAR
        return calendar

    early = review.public_status(now=before, edgar_fetch=lambda: pytest.fail("EDGAR queried before cutoff"),
                                 market_fetch=calendar_only)
    assert early["market"]["status"] == "awaiting_release_acceptance"
    assert early["market"]["basis"] == "assumes_release_after_scheduled_close"
    assert early["market"]["before_close"] == "2026-12-17T16:00:00-05:00"
    assert early["market"]["after_close"] == "2026-12-18T16:00:00-05:00"
    assert "source_rows" not in early["market"]
    missing = review.public_status(now=cutoff, edgar_fetch=lambda: None)
    found = review.public_status(now=cutoff, edgar_fetch=lambda: {"accession": "example"})
    assert early["status"] == "awaiting_scheduled_release"
    assert missing["status"] == "awaiting_edgar_release"
    assert found["status"] == "edgar_release_found"
    assert found["accession"] == "example"
    for result in (early, missing, found):
        assert result["archive_status"] == "unchecked"
        assert result["seals_checked"] == 0


def test_micron_public_status_keeps_edgar_result_when_nasdaq_is_unavailable(monkeypatch):
    from urllib.error import HTTPError
    from scripts import advance_micron_review as review

    def forbidden(url):
        raise HTTPError(url, 403, "Forbidden", None, None)

    cutoff = datetime.fromisoformat("2026-12-17T16:00:00-05:00")
    monkeypatch.setattr(review, "find_micron_edgar_release", lambda *_args, **_kw: {
        "accession": "example", "edgar_accepted_at": "2026-12-17T16:05:00-05:00"
    })
    release = review.public_status(now=cutoff, market_fetch=forbidden)
    assert release["status"] == "edgar_release_found"
    assert release["accession"] == "example"
    assert release["market"]["status"] == "calendar_unavailable"
    assert "before_close" not in release["market"]
    assert "after_close" not in release["market"]
    assert "403" in release["market"]["detail"]


def test_pinned_seals_rederive_ranges_from_their_exact_training_versions():
    import json

    from nightdesk.replay import replay
    from nightdesk.scenario_capture import verify_training_history
    from scripts.replay_bundle import archived_training_replays

    examples = Path(__file__).resolve().parents[1] / "examples"
    replays = {result["input_sha256"]: result
               for result in (replay(path) for path in examples.glob("mu-fy*.json"))}
    replays.update(archived_training_replays(examples / "upcoming"))
    for name in ("micron-pre-release-seal.json", "micron-any-beat-pre-release-seal.json"):
        scenario = json.loads((examples / "upcoming" / name).read_bytes())["packet"]["scenario"]
        assert set(scenario["training_inputs"]) <= replays.keys()
        verify_training_history(scenario, replays, require_training=True)
        first = scenario["training_inputs"][0]
        with pytest.raises(ValueError, match=f"Missing sealed training versions: {first}"):
            verify_training_history(scenario, {key: value for key, value in replays.items() if key != first},
                                    require_training=True)
        scenario["baseline"]["stock_n"] += 1
        with pytest.raises(ValueError, match="Sealed ranges differ"):
            verify_training_history(scenario, replays)
