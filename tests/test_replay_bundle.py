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
