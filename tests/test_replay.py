import json
from pathlib import Path

import pytest

from nightdesk.replay import replay


CASE = Path(__file__).resolve().parents[1] / "examples" / "nvda-fy27q3.json"


def test_observation_bounds_survive_the_replay_without_becoming_exact(tmp_path):
    from nightdesk.replay_site import observation_value

    path = CASE.with_name("amd-fy24q4.json")
    key = "amd_fy24_instinct_accelerator_revenue_lower_bound"
    release = replay(path)["observations"][key]
    assert release["value_relation"] == "greater_than"
    assert observation_value(release) == "More than 5"

    case = json.loads(path.read_bytes())
    case["observations"]["adjusted_eps"]["value_relation"] = "greater_than"
    invalid = tmp_path / "bounded-eps.json"
    invalid.write_text(json.dumps(case), encoding="utf-8")
    with pytest.raises(ValueError, match="Expected an exact observation for adjusted_eps"):
        replay(invalid)


def test_replay_reveals_reporting_and_market_data_in_order():
    before = replay(CASE, "2026-11-17T16:00:00-05:00")
    assert set(before["observations"]) == {
        "revenue_guidance", "guidance_band_pct", "prior_gaap_eps", "adjusted_eps_reference", "study_eps_reference", "prior_fy28_growth", "before_close", "benchmark_before_close",
    }
    after_release = replay(CASE, "2026-11-17T16:20:51-05:00")
    assert after_release["metrics"]["revenue_vs_guidance_midpoint_pct"] == "7.22"
    assert "close_to_close_return_pct" not in after_release["metrics"]
    final = replay(CASE)
    assert final["metrics"]["close_to_close_return_pct"] == "-2.89"
    assert final["metrics"]["adjusted_eps_vs_estimate_pct"] == "9.39"
    assert final["metrics"]["benchmark_return_pct"] == "0.42"
    assert final["metrics"]["return_vs_benchmark_pp"] == "-3.31"
    assert final["metrics"]["return_vs_benchmark_unrounded_pp"].startswith("-3.311843")
    assert final["metrics"]["fy28_guidance_delta_pp"] == "5.00"
    assert final["metrics"]["gaap_eps_qoq_pct"] == "9.76"
    assert before["input_sha256"] == final["input_sha256"]


def test_replay_rejects_guidance_first_observed_after_cutoff(tmp_path):
    import json

    import pytest

    case = json.loads(CASE.read_text(encoding="utf-8-sig"))
    case["observations"]["revenue_guidance"]["available"] = "2026-11-17T16:01:00-05:00"
    path = tmp_path / "late-guidance.json"
    path.write_text(json.dumps(case), encoding="utf-8")
    with pytest.raises(ValueError, match="revenue_guidance was unavailable"):
        replay(path)


def test_site_renders_phase_specific_evidence(tmp_path):
    from nightdesk.replay_site import build_replay_site

    index = build_replay_site(CASE, tmp_path)
    before = index.read_text(encoding="utf-8")
    release = (tmp_path / "release.html").read_text(encoding="utf-8")
    market = (tmp_path / "market.html").read_text(encoding="utf-8")
    assert '<a href="index.html" aria-current=step>' in before
    assert "$105.84B to $110.16B" in before
    assert "q3fy27pr.htm" not in before
    assert "+7.22%" in release and "q3fy27pr.htm" in release
    assert 'href="#obs-revenue_guidance">Prior guidance</a>' in release
    assert 'href="#obs-adjusted_eps">Reported EPS</a>' in release
    assert 'href="#obs-adjusted_eps_reference">Argus estimate</a>' in release
    assert 'href="#obs-study_eps_reference">Newsquawk consensus</a>' in release
    assert "The study assumes an adjusted basis." in before and "The study assumes an adjusted basis." in release
    assert "+9.39%" in release and "+8.50%" in release
    assert 'USD/share<br><a href="#obs-adjusted_eps">Reported EPS</a>' in release
    assert "-2.89%" not in release and "150.96" not in release
    assert "-2.89%" in market and "150.96" in market
    assert "Nasdaq Composite" in market and "-3.31 pp" in market
    for anchor in ("obs-benchmark_before_close", "obs-benchmark_after_close", "return-method"):
        assert f'href="#{anchor}"' in market and f'id="{anchor}"' in market
        assert f'href="#{anchor}"' not in release
    assert "percentage points" in market
    assert "24429.88" not in release
    assert "FY2028 growth outlook revision" not in market
    call = (tmp_path / "call.html").read_text(encoding="utf-8")
    assert "+5 pp" in call and "answer on demand and supply" in call
    assert '<h3>Questions and answers</h3><ul><li><a href="#obs-current_fy28_growth">' in call
    assert '<h3>Prior call</h3><ul><li><a href="#obs-prior_fy28_growth">' in call



def test_pinned_replay_reopens_in_fresh_process(tmp_path):
    import subprocess
    import sys
    from types import SimpleNamespace

    from nightdesk import archil_io
    from nightdesk.replay import phases

    class MountedDisk:
        def put_object(self, key, content, content_type):
            path = tmp_path / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

        def exec(self, command, timeout_seconds):
            executable, engine, case, digest = command.split()
            assert executable == "python3"
            proc = subprocess.run(
                [sys.executable, tmp_path / engine.removeprefix("/mnt/archil/"),
                 tmp_path / case.removeprefix("/mnt/archil/"), digest],
                capture_output=True, text=True, timeout=timeout_seconds,
            )
            return SimpleNamespace(exit_code=proc.returncode, stdout=proc.stdout)

    raw = CASE.read_bytes()
    digest = archil_io.store_replay(MountedDisk(), raw)
    assert digest == archil_io.store_replay(MountedDisk(), raw)
    expected = list(phases(raw))
    assert archil_io.run_replay(MountedDisk(), digest) == expected
    assert archil_io.run_replay(MountedDisk(), digest) == expected
    (tmp_path / f"replays/cases/{digest}.json").write_bytes(raw + b" ")

    import pytest

    with pytest.raises(ValueError, match="could not replay"):
        archil_io.run_replay(MountedDisk(), digest)


def test_published_replay_verifies_and_rejects_altered_metric(tmp_path):
    import json

    import pytest

    from nightdesk.replay import verify_phases
    from nightdesk.replay_site import build_replay_site

    build_replay_site(CASE, tmp_path)
    published = json.loads((tmp_path / "replay.json").read_text(encoding="utf-8"))
    exported_input = (tmp_path / "input.json").read_bytes()
    assert exported_input == CASE.read_bytes()
    assert verify_phases(exported_input, published) == published[0]["input_sha256"]
    assert 'href="input.json"' not in (tmp_path / "index.html").read_text(encoding="utf-8")
    final_html = (tmp_path / "call.html").read_text(encoding="utf-8")
    assert 'href="input.json" download' in final_html
    assert 'href="replay.json" download' in final_html
    assert "$105.84B to $110.16B" in final_html
    assert '<a href="#obs-guidance_band_pct">Prior band</a>' in final_html
    assert '<a href="#obs-revenue">Reported revenue</a> · $5.64B above the upper bound' in final_html
    assert "above the upper bound" not in (tmp_path / "index.html").read_text(encoding="utf-8")
    published[-1]["metrics"]["return_vs_benchmark_unrounded_pp"] = "3.31"
    with pytest.raises(ValueError, match="stage 4"):
        verify_phases(CASE.read_bytes(), published)
    del published[-1]["metrics"]["return_vs_benchmark_unrounded_pp"]
    assert verify_phases(CASE.read_bytes(), published) == published[0]["input_sha256"]
    published[-1]["metrics"]["return_vs_benchmark_pp"] = "3.31"
    with pytest.raises(ValueError, match="stage 4"):
        verify_phases(CASE.read_bytes(), published)


def test_replay_does_not_accept_a_report_dated_before_release(tmp_path):
    import json

    import pytest

    case = json.loads(CASE.read_text(encoding="utf-8-sig"))
    case["observations"]["adjusted_eps"]["source"] = "prior"
    path = tmp_path / "premature-report.json"
    path.write_text(json.dumps(case), encoding="utf-8")
    with pytest.raises(ValueError, match="adjusted_eps predates the report"):
        replay(path)


def test_research_notes_follow_the_evidence_timeline():
    pre = replay(CASE, "2026-11-17T16:00:00-05:00")
    release = replay(CASE, "2026-11-17T16:20:51-05:00")
    final = replay(CASE)
    assert pre["research_notes"] == []
    assert [note["kind"] for note in release["research_notes"]] == ["Counterpoint"]
    assert [note["kind"] for note in final["research_notes"]] == [
        "Interpretation", "Counterpoint", "What management cited", "What would change the view",
    ]


def test_research_notes_render_cited_issuer_specific_observations(tmp_path):
    import json

    from nightdesk.replay_site import build_replay_site

    case = json.loads(CASE.read_bytes())
    case["observations"]["issuer_specific_outlook"] = {
        **case["observations"]["current_fy28_growth"],
        "label": "Issuer growth outlook",
    }
    case["research_notes"][-1]["evidence"].append("issuer_specific_outlook")
    path = tmp_path / "issuer-outlook.json"
    path.write_text(json.dumps(case), encoding="utf-8")
    site = tmp_path / "site"
    build_replay_site(path, site)

    release = (site / "release.html").read_text(encoding="utf-8")
    call = (site / "call.html").read_text(encoding="utf-8")
    assert "issuer_specific_outlook" not in release
    assert '<a href="#obs-issuer_specific_outlook">Issuer growth outlook</a>' in call
    assert '<tr id="obs-issuer_specific_outlook" tabindex="-1"><th scope="row">Issuer growth outlook</th>' in call
    assert call.index("Analyst notes") < call.index("Available observations and sources")


def test_transcript_receipts_are_timed_and_bound_to_the_source(tmp_path):
    import json

    import pytest

    before = replay(CASE, "2026-11-17T16:00:00-05:00")
    assert before["observations"]["prior_fy28_growth"]["source_receipt"]["page"] == 7
    assert "current_fy28_growth" not in before["observations"]
    assert replay(CASE)["observations"]["current_fy28_growth"]["source_receipt"]["page"] == 8

    case = json.loads(CASE.read_text(encoding="utf-8"))
    case["sources"]["current_call"]["receipt"]["page_url"] = "https://example.org/different.pdf#page=8"
    path = tmp_path / "mismatched-receipt.json"
    path.write_text(json.dumps(case), encoding="utf-8")
    with pytest.raises(ValueError, match="Transcript receipt does not match"):
        replay(path)


def test_second_nvidia_event_replays_with_dated_consensus(tmp_path):
    from nightdesk.replay_site import build_replay_site

    q2 = CASE.with_name("nvda-fy27q2.json")
    result = replay(q2)
    assert result["metrics"]["revenue_vs_guidance_midpoint_pct"] == "5.71"
    assert result["metrics"]["close_to_close_return_pct"] == "8.74"
    assert result["metrics"]["return_vs_benchmark_pp"] == "7.16"
    assert result["metrics"]["adjusted_eps_vs_estimate_pct"] == "6.22"
    build_replay_site(q2, tmp_path)
    assert sorted(p.name for p in tmp_path.glob("*.html")) == ["call.html", "index.html", "market.html", "release.html"]
    assert "preliminary_fy28_growth" not in replay(q2, as_of="2026-08-27T16:00:00-04:00")["observations"]
    assert result["observations"]["preliminary_fy28_growth"]["value"] == "70"
    assert "Preliminary FY2028 revenue growth outlook" in (tmp_path / "call.html").read_text(encoding="utf-8")


def test_two_verified_replays_are_linked_in_comparison(tmp_path):
    from nightdesk.replay_site import build_replay_site, write_replay_comparison

    build_replay_site(CASE.with_name("nvda-fy27q2.json"), tmp_path / "q2")
    build_replay_site(CASE, tmp_path / "q3")
    output = write_replay_comparison(
        [tmp_path / "q2/replay.json", tmp_path / "q3/replay.json"], tmp_path / "compare.html",
    ).read_text(encoding="utf-8")
    assert 'href="q2/index.html"' in output and 'href="q3/index.html"' in output
    assert "+5.71" in output and "+8.74" in output
    assert "+7.22" in output and "-2.89" in output
    assert "Prior quarter recast" in output and "43.050" in output
    assert "48.710" in output and "60.1" in output
    assert "Pre-release estimate" in output and "Newsquawk consensus" in output
    assert ">2.09</a>" in output and ">2.47</a>" in output
    assert ">2.68</a>" in output and "+8.50%</td>" in output


def test_replay_site_explains_scenario_abstention_before_release(tmp_path):
    from nightdesk.replay_site import build_replay_site

    before = build_replay_site(CASE, tmp_path, [CASE.with_name("nvda-fy27q2.json")]).read_text(encoding="utf-8")
    release = (tmp_path / "release.html").read_text(encoding="utf-8")
    assert "Pre-release scenarios" in before and "Insufficient comparable events" in before
    assert "Pre-release scenarios" not in release
    assert (tmp_path / "pre-release-scenarios.json").exists()


def test_eps_with_same_units_and_wrong_accounting_basis_is_rejected(tmp_path):
    import json

    import pytest

    case = json.loads(CASE.read_text(encoding="utf-8"))
    case["observations"]["adjusted_eps_reference"]["basis"] = "gaap-diluted"
    path = tmp_path / "wrong-basis.json"
    path.write_text(json.dumps(case), encoding="utf-8")
    with pytest.raises(ValueError, match="Incompatible EPS basis or unit for adjusted_eps_reference"):
        replay(path)
    del case["observations"]["adjusted_eps_reference"]["basis"]
    path.write_text(json.dumps(case), encoding="utf-8")
    with pytest.raises(ValueError, match="Incompatible EPS basis or unit"):
        replay(path)

    case["observations"]["adjusted_eps_reference"].update(basis="issuer-adjusted-diluted", value="NaN")
    path.write_text(json.dumps(case), encoding="utf-8")
    with pytest.raises(ValueError, match="EPS must be finite for adjusted_eps_reference"):
        replay(path)


@pytest.mark.parametrize(("filename", "observation", "message"), (
    ("avgo-fy25q3.json", "avgo_next_revenue_guidance", "predates the report"),
    ("amd-fy24q3.json", "amd_data_center_gpu_outlook_floor", "must follow the report"),
))
def test_replay_rejects_early_issuer_guidance_and_call_observations(filename, observation, message):
    from nightdesk.replay import evaluate

    case = json.loads(CASE.with_name(filename).read_bytes())
    row = case["observations"][observation]
    source = case["sources"][row["source"]]
    early = {"url": source["url"], "available": case["cutoff"]}
    case["sources"]["incorrect_early_copy"] = early
    row.update(source="incorrect_early_copy", available=case["cutoff"])
    with pytest.raises(ValueError, match=f"{observation} {message}"):
        evaluate(json.dumps(case).encode(), case["cutoff"])


def test_market_window_validates_session_and_normalizes_a_raw_split(tmp_path):
    import json

    import pytest

    case = json.loads(CASE.read_text(encoding="utf-8"))
    path = tmp_path / "market-window.json"
    case["market_window"]["timing"] = "before_open"
    path.write_text(json.dumps(case), encoding="utf-8")
    with pytest.raises(ValueError, match="Release timing"):
        replay(path)

    case["market_window"]["timing"] = "after_close"
    case["market_window"]["split_factor"] = "2"
    case["market_window"]["split_source"] = "https://example.org/synthetic-split"
    case["observations"]["after_close"]["value"] = "75.48"
    path.write_text(json.dumps(case), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate split adjustment"):
        replay(path)
    case["market_window"]["quote_basis"] = "raw-close"
    path.write_text(json.dumps(case), encoding="utf-8")
    assert replay(path)["metrics"]["close_to_close_return_pct"] == "-2.89"


def test_before_open_window_uses_the_release_days_regular_close():
    from nightdesk.replay import timestamp, validate_market_window

    window = {
        "timing": "before_open",
        "before_close": "2026-11-17T16:00:00-05:00",
        "after_close": "2026-11-18T16:00:00-05:00",
        "release_session_open": "2026-11-18T09:30:00-05:00",
        "release_session_close": "2026-11-18T16:00:00-05:00",
        "quote_basis": "split-adjusted-close",
        "split_factor": "1",
    }
    release = timestamp("2026-11-18T08:00:00-05:00")
    assert validate_market_window(window, {}, release) == 1


def test_before_open_market_page_labels_the_observed_sessions(tmp_path):
    from nightdesk.replay import phases
    from nightdesk.replay_site import write_replay_site

    # Reuse a complete replay to isolate the display contract for a validated pre-open window.
    results = phases(CASE.read_bytes())
    for result in results:
        if result["market_window"]:
            result["market_window"]["timing"] = "before_open"
    write_replay_site(results, tmp_path)
    market = (tmp_path / "market.html").read_text(encoding="utf-8")
    assert "<h2>Release session closed</h2>" in market
    assert "Prior-session regular close" in market
    assert "Release-session regular close" in market
    assert "Benchmark · release-session close" in market
    assert 'href="#obs-before_close">Start close</a>' in market
    assert 'href="#obs-after_close">End close</a>' in market
    assert "Split-adjusted closes. Equity split factor: 1." in market


def test_q4_replay_shows_why_two_real_peer_events_yield_no_range(tmp_path):
    from nightdesk.replay_site import build_replay_site

    target = CASE.with_name("nvda-fy26q4.json")
    history = [CASE.with_name(name) for name in (
        "nvda-fy26q2.json", "nvda-fy26q3.json", "amd-fy25q3.json", "avgo-fy25q3.json",
    )]
    html = build_replay_site(target, tmp_path, history).read_text(encoding="utf-8")
    assert '>Peer history</th><td>2</td><td>Insufficient comparable events' in html
    assert "2 of 8 required" in html
    assert "Peer history includes 2 issuers (AMD, AVGO)." in html
    assert "Each range requires at least 8 comparable events." in html
    assert "A peer range requires at least 2 distinct issuers." in html
    assert "Historical events used for this preview" in html
    assert "Comparable issuers (2)" in html
    assert "AMD Q3 FY2025 · EPS surprise" in html
    assert "AVGO Q3 FY2025 · EPS surprise" in html


def test_scenario_table_distinguishes_peer_diversity_and_missing_stock_returns():
    from nightdesk.replay_site import scenario_table

    sample = {"n": 10, "range_pp": None, "stock_n": 7, "stock_range_pct": None,
              "stock_directions": {"up": 3, "flat": 1, "down": 3}}
    html = scenario_table((("Peer history", sample),), 8)
    assert ">Insufficient distinct peer issuers</td>" in html
    assert "7 of 8 required" in html and "7 with stock returns" in html


def test_market_receipt_checks_intervening_sessions_and_holidays():
    import pytest

    from scripts.check_market_closes import closed_weekdays_between

    # June 19 is a weekday closure in the source series.
    assert closed_weekdays_between("2025-06-18", "2025-06-20", {"2025-06-19": "."}) == {
        "2025-06-19": ".",
    }
    assert closed_weekdays_between("2025-06-20", "2025-06-23", {}) == {}
    with pytest.raises(ValueError, match="skips a Nasdaq session"):
        closed_weekdays_between("2025-06-18", "2025-06-20", {"2025-06-19": "21821.34"})
    with pytest.raises(ValueError, match="Missing Nasdaq schedule evidence"):
        closed_weekdays_between("2025-06-18", "2025-06-20", {})


def test_replay_threshold_panels_use_the_same_point_in_time_history(tmp_path):
    import json

    from nightdesk.replay_site import build_replay_site

    history = [CASE.with_name(f"nvda-fy27q{i}.json") for i in (1, 2)]
    before = build_replay_site(CASE, tmp_path, history).read_text(encoding="utf-8")
    study = json.loads((tmp_path / "pre-release-scenarios.json").read_text(encoding="utf-8"))
    alternatives = {row["surprise_threshold_pct"]: row for row in study["threshold_alternatives"]}
    assert "EPS surprise of at least +10%" in before
    assert alternatives["5"]["scenarios"]["at_least_threshold"]["stock_directions"] == {
        "up": 1, "flat": 0, "down": 1,
    }
    assert alternatives["10"]["scenarios"]["at_least_threshold"]["n"] == 0
    assert alternatives["20"]["scenarios"]["at_least_threshold"]["stock_range_pct"] is None
    assert all(row["training_inputs"] == study["training_inputs"] for row in alternatives.values())
    assert "Reported EPS above reference" in before
    assert f'>{study["eps_reference"]["value"]}</a> USD per share' in before
    released = (tmp_path / "release.html").read_text(encoding="utf-8")
    assert "Other surprise thresholds" not in released
    assert "Observed return versus the pre-release ranges" not in before
    assert "Observed return versus the pre-release ranges" not in released
    market = (tmp_path / "market.html").read_text(encoding="utf-8")
    assert "Observed return versus the pre-release ranges" in market
    assert '<th scope="row">Any beat</th><td>Range unavailable (2 comparable events)' in market
    assert '<th scope="row">Below +10% EPS surprise</th>' in market


def test_micron_call_precedes_the_next_session_close(tmp_path):
    from nightdesk.replay_site import build_replay_site

    path = CASE.with_name("mu-fy26q4.json")
    intro = build_replay_site(path, tmp_path)
    assert intro.is_file()
    assert "Net capital expenditures" not in intro.read_text(encoding="utf-8")
    release = (tmp_path / "release.html").read_text(encoding="utf-8")
    assert '$10.77 billion' in release
    assert "What would change the view" not in release
    call = (tmp_path / "call.html").read_text(encoding="utf-8")
    assert "What would change the view" in call
    assert 'href="#obs-next_quarter_adjusted_eps_guidance_low"' in call
    assert "Next-quarter adjusted EPS guidance midpoint" in call
    assert "<h2>Call review</h2>" in call
    market = (tmp_path / "market.html").read_text(encoding="utf-8")
    assert "<h2>Next session closed</h2>" in market
    assert 'class="next" href="market.html"' in call
    assert replay(path)["market_window"]
    q3_call = replay(path.with_name("mu-fy26q3.json"), as_of="2026-06-24T16:30:00-04:00")
    guidance = q3_call["observations"]["next_quarter_adjusted_eps_guidance"]
    q4_reference = replay(path, as_of="2026-09-30T16:00:00-04:00")["observations"]["adjusted_eps_reference"]
    assert guidance["value"] == q4_reference["value"] == "31.00"
    assert guidance["basis"] == q4_reference["basis"] == "issuer-adjusted-diluted"
    assert "after_close" not in q3_call["observations"]

def test_amd_call_evidence_is_only_available_after_its_verified_capture(tmp_path):
    from nightdesk.replay_site import build_replay_site
    path = CASE.with_name("amd-fy25q3.json")
    historical = replay(path, as_of="2025-11-05T16:00:00-05:00")
    assert "amd_data_center_growth" not in historical["observations"]
    observed = replay(path)
    assert observed["observations"]["amd_data_center_growth"]["value"] == "22"
    mi308 = observed["observations"]["amd_mi308_revenue_in_guidance"]
    assert mi308["value"] == "0" and mi308["source_receipt"]["page"] == 14
    assert mi308["source_timing"]["basis"] == "first_verified"
    build_replay_site(path, tmp_path)
    html = (tmp_path / "call.html").read_text(encoding="utf-8")
    assert "Official call date</a>: 2025-11-04. PDF first verified 2026-12-12." in html


def test_eps_comparison_pairs_stock_reaction_with_both_kinds_of_beat(tmp_path):
    from nightdesk.replay_site import build_replay_site, write_replay_comparison

    cases = ("avgo-fy25q4", "mu-fy24q2")
    for case in cases:
        build_replay_site(CASE.with_name(case + ".json"), tmp_path / case)
    output = write_replay_comparison(
        [tmp_path / case / "replay.json" for case in cases], tmp_path / "compare.html",
    ).read_text(encoding="utf-8")
    assert 'data-eps="beat" data-move="down"' in output
    assert 'data-eps="beat" data-move="up"' in output
    assert 'data-issuer="AVGO" data-year="2025"' in output
    assert 'data-issuer="MU" data-year="2024"' in output
    assert 'href="mu-fy24q2/release.html">Results</a>' in output
    assert 'href="mu-fy24q2/market.html">Market</a>' in output
    assert 'Beat<br>+0.08 USD/share<br>+4.28%' in output
    assert 'href="avgo-fy25q4/market.html">-11.43%</a>' in output
    assert 'Beat<br>+0.70 USD/share</td>' in output
    assert 'href="mu-fy24q2/market.html">+14.13%</a>' in output
    assert output.count('class="plot-point"') == 4
    assert output.count('class="eps-missing-lane"') == 2
    assert 'MU Q2 FY2024, EPS surprise percentage unavailable, stock return +14.13%' in output
    assert 'aria-label="AVGO Q4 FY2025, EPS surprise +4.28%, stock return -11.43%"' in output
    assert 'aria-label="EPS surprise and return vs. nasdaq composite chart" hidden' in output
    assert '<option value="relative">Vs. Nasdaq Composite</option>' in output
    assert '<option value="10">+10% or more</option>' in output
    assert 'The “no %” lane shows events with an observed return and no percentage surprise.' in output
    assert 'data-outcome="beat" data-direction="up"><span>1</span>' in output
    assert 'data-outcome="beat" data-direction="down"><span>1</span>' in output
    assert 'data-outcome="beat" data-direction="flat"><span>0</span>' in output
    from bs4 import BeautifulSoup

    rows = BeautifulSoup(output, "html.parser").select("tr[data-export]")
    assert [row["data-surprise-threshold"] for row in rows] == ["0", "0"]
    exported = [json.loads(row["data-export"]) for row in rows]
    assert exported[0]["market_replay_path"] == "avgo-fy25q4/market.html"
    assert exported[0]["case_replay_path"] == "avgo-fy25q4/index.html"
    assert exported[0]["reference_available_at"] < exported[0]["release_available_at"]
    assert exported[0]["reference_eps_basis"] == exported[0]["reported_eps_basis"] == "issuer-adjusted-diluted"
    assert exported[0]["market_window_start"] == "2025-12-11T16:00:00-05:00"
    assert exported[0]["market_window_end"] == "2025-12-12T16:00:00-05:00"
    assert exported[0]["market_release_timing"] == "after_close"
    assert exported[0]["equity_quote_basis"] == "split-adjusted-close"
    assert '<th scope="row"><a href="avgo-fy25q4/index.html">AVGO Q4 FY2025</a></th>' in output
    assert exported[0]["eps_surprise_usd_per_share"] == "0.08"
    assert exported[0]["reference_label"] == "Newsquawk consensus"
    assert exported[0]["estimate_method"] == "newsquawk-reported-consensus"
    assert 'data-reference="Newsquawk consensus"' in output
    assert '<option>Newsquawk consensus</option>' in output

    assert 'class="relative-return">Vs. index ' in output
    html = BeautifulSoup(output, "html.parser")
    assert html.select_one('#eps-comparison a[href^="https://www.newsquawk.com/"]') is not None
    assert exported[1]["eps_surprise_pct"] is None
    assert exported[1]["reference_eps_usd_per_share"].startswith("-")
    assert len(exported[1]["replay_sha256"]) == 64
    from decimal import Decimal

    for row in exported:
        for field in ("stock_before_close", "stock_after_close", "benchmark_before_close", "benchmark_after_close"):
            assert row[f"{field}_source_url"].startswith("https://")
            assert row[f"{field}_source_locator"]
        stock = Decimal(row["stock_return_pct"])
        benchmark = Decimal(row["benchmark_return_pct"])
        assert stock - benchmark == Decimal(row["benchmark_relative_pp"])


def test_minimum_surprise_uses_unrounded_values_at_the_boundary(tmp_path):
    from bs4 import BeautifulSoup

    from nightdesk.replay import phases
    from nightdesk.replay_site import write_replay_comparison, write_replay_site

    source = json.loads(CASE.with_name("avgo-fy25q4.json").read_bytes())
    source["observations"]["adjusted_eps_reference"]["value"] = "200"
    bundles = []
    for name, reported in (("below", "219.99"), ("exact", "220")):
        source["observations"]["adjusted_eps"]["value"] = reported
        raw = json.dumps(source).encode()
        directory = tmp_path / name
        write_replay_site(phases(raw), directory, case_input=raw)
        bundles.append(directory / "replay.json")

    page = write_replay_comparison(bundles, tmp_path / "compare.html")
    table = BeautifulSoup(page.read_text(encoding="utf-8"), "html.parser")
    rows = table.select("#eps-comparison tr[data-export]")
    assert [row["data-surprise-threshold"] for row in rows] == ["5", "10"]
    assert all("+10.00%" in row.get_text() for row in rows)


def test_nvidia_fy25q4_releases_written_cfo_evidence_after_cutoff(tmp_path):
    from nightdesk.replay_site import build_replay_site

    build_replay_site(CASE.with_name("nvda-fy25q4.json"), tmp_path)
    before = (tmp_path / "index.html").read_text(encoding="utf-8")
    report = (tmp_path / "release.html").read_text(encoding="utf-8")
    assert "nvda_blackwell_revenue" not in before
    assert ">11.0 <span>USD billions</span>" in report
    assert '<a href="#obs-nvda_prior_adjusted_gross_margin_recap">' in report
    assert "70.5% lower bound" in report
    assert 'href="https://www.sec.gov/Archives/edgar/data/1045810/000104581025000021/q4fy25cfocommentary.htm"' in report



def test_micron_replay_shows_absolute_eps_difference_for_negative_guidance(tmp_path):
    from nightdesk.replay_site import build_replay_site

    path = CASE.with_name("mu-fy23q2.json")
    build_replay_site(path, tmp_path)
    release = (tmp_path / "release.html").read_text(encoding="utf-8")
    assert "-1.29 USD/share" in release
    assert 'href="#obs-adjusted_eps_reference">Issuer non-GAAP guidance midpoint</a>' in release
    assert "adjusted_eps_vs_estimate_pct" not in replay(path)["metrics"]
    assert replay(path)["metrics"]["close_to_close_return_pct"] == "7.19"



def test_amd_q3_2024_distinguishes_prepared_remarks_from_qa(tmp_path):
    from nightdesk.replay import phases
    from nightdesk.replay_site import write_replay_site

    before, release, market, call = phases(CASE.with_name("amd-fy24q3.json").read_bytes())
    assert all("amd_gpu_inference_emphasis" not in state["observations"] for state in (before, release, market))
    outlook = call["observations"]["amd_data_center_gpu_outlook_floor"]
    answer = call["observations"]["amd_gpu_inference_emphasis"]
    assert outlook["source_receipt"]["page"] == 4
    assert answer["source_receipt"]["page"] == 13
    assert outlook["source_receipt"]["pdf_sha256"] == answer["source_receipt"]["pdf_sha256"]
    assert outlook["source_timing"]["basis"] == "first_verified"
    write_replay_site([before, release, market, call], tmp_path)
    html = (tmp_path / "call.html").read_text(encoding="utf-8")
    assert '<h3>Prepared remarks</h3><ul><li><a href="#obs-amd_data_center_gpu_outlook_floor">' in html
    assert '<h3>Questions and answers</h3><ul><li><a href="#obs-amd_gpu_inference_emphasis">' in html
    assert 'data center GPU revenue outlook · above this level</a> · page 4' in html
    assert 'Primary use behind early GPU adoption</a> · page 13' in html
    assert "Threshold +0.50 billion USD" in html
    assert 'href="#obs-amd_data_center_gpu_prior_outlook">July outlook cited in October · $4.5B' in html
    assert 'href="#obs-amd_data_center_gpu_outlook_floor">October outlook · above $5.0B' in html
    market_html = (tmp_path / "market.html").read_text(encoding="utf-8")
    assert "Call evidence by section" not in market_html and "Threshold +0.50 billion USD" not in market_html


def test_replay_requires_a_common_split_basis_for_eps_comparison():
    from nightdesk.replay import evaluate

    case = json.loads(CASE.with_name("nvda-fy25q1.json").read_bytes())
    assert evaluate(json.dumps(case).encode())["metrics"]["adjusted_eps_vs_estimate_pct"] == "9.68"
    case["observations"]["adjusted_eps_reference"]["share_basis"] = "Post-split shares"
    with pytest.raises(ValueError, match="different share bases"):
        evaluate(json.dumps(case).encode())


def test_legacy_eps_can_omit_basis_but_requires_finite_usd_per_share():
    from nightdesk.replay import evaluate

    case = json.loads(CASE.with_name("nvda-fy25q1.json").read_bytes())
    case["schema"] = 1
    reference = case["observations"]["adjusted_eps_reference"]
    reported = case["observations"]["adjusted_eps"]
    reference.pop("basis")
    reported.pop("basis")
    assert evaluate(json.dumps(case).encode())["metrics"]["adjusted_eps_vs_estimate_pct"] == "9.68"

    original_value = reference["value"]
    for invalid in ("Infinity", "NaN", "unknown"):
        reference["value"] = invalid
        with pytest.raises(ValueError, match="EPS must be finite for adjusted_eps_reference"):
            evaluate(json.dumps(case).encode())
    reference["value"] = original_value
    reference["unit"] = reported["unit"] = "USD millions"
    with pytest.raises(ValueError, match="Incompatible EPS basis or unit"):
        evaluate(json.dumps(case).encode())


def test_amd_q4_call_distinguishes_revenue_reported_and_discussed_in_qa(tmp_path):
    from nightdesk.replay import replay
    from nightdesk.replay_site import build_replay_site

    case = CASE.with_name("amd-fy25q4.json")
    market = replay(case, as_of="2026-02-04T16:00:00-05:00")
    assert "amd_mi308_q4_china_revenue" not in market["observations"]
    call = replay(case)
    actual = call["observations"]["amd_mi308_q4_china_revenue"]
    outlook = call["observations"]["amd_mi308_q1_china_guidance"]
    assert actual["value"] == "390" and actual["source_receipt"]["page"] == 5
    assert outlook["value"] == "100" and outlook["source_receipt"]["page"] == 8
    assert actual["source_timing"]["basis"] == "first_verified"
    build_replay_site(case, tmp_path)
    html = (tmp_path / "call.html").read_text(encoding="utf-8")
    assert '<h3>Prepared remarks</h3>' in html and '<h3>Questions and answers</h3>' in html
    assert 'href="#obs-amd_mi308_q4_china_revenue"' in html
    assert 'href="#obs-amd_mi308_q1_china_guidance"' in html
