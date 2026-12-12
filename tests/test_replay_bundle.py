import pytest

from scripts.replay_bundle import create_manifest, verify_manifest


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


def test_review_page_links_available_evidence_before_sealing(tmp_path):
    from scripts.replay_bundle import write_review_page

    (tmp_path / "compare.html").write_text("<html></html>", encoding="utf-8")
    (tmp_path / "return-study.json").write_text('{"input_cases":6,"paired_folds":0}', encoding="utf-8")
    (tmp_path / "consensus-receipts.json").write_text("[]", encoding="utf-8")
    write_review_page(tmp_path)
    html = (tmp_path / "review.html").read_text(encoding="utf-8")
    assert 'href="compare.html">Compare 6 earnings events' in html
    assert 'href="consensus-receipts.json"' in html
    assert 'href="sec-exhibit-receipt.json"' not in html
    assert "no events with ranges from both methods" in html
    create_manifest(tmp_path)
    assert "review.html" in verify_manifest(tmp_path)["files"]


def test_collection_discovers_cases_and_uses_only_earlier_cutoffs(tmp_path):
    import json
    from pathlib import Path

    from scripts.build_replays import build_collection

    examples = Path(__file__).resolve().parents[1] / "examples"
    source, destination = tmp_path / "cases", tmp_path / "output"
    source.mkdir()
    for name in ("nvda-fy27q3.json", "avgo-fy25q3.json", "amd-fy25q3.json", "nvda-fy26q4.json"):
        (source / name).write_bytes((examples / name).read_bytes())
    (source / "nvda-market-close-receipt.json").write_text("{}", encoding="utf-8")

    assert build_collection(source, destination) == 4
    before = destination / "avgo-fy25q3/pre-release-scenarios.json"
    assert json.loads(before.read_text(encoding="utf-8"))["pooled_baseline"]["n"] == 0
    before = destination / "nvda-fy26q4/pre-release-scenarios.json"
    assert json.loads(before.read_text(encoding="utf-8"))["pooled_baseline"]["issuers"] == ["AMD", "AVGO"]
    assert (destination / "replay.json").is_file()
    assert json.loads((destination / "return-study.json").read_text(encoding="utf-8"))["input_cases"] == 4
