from pathlib import Path
from shutil import copyfile

from scripts.build_replays import build_collection
from scripts.replay_bundle import create_manifest, verify_manifest, write_review_page


def test_research_views_still_build_when_amd_is_primary(tmp_path):
    source = tmp_path / "examples"
    source.mkdir()
    examples = Path(__file__).resolve().parents[1] / "examples"
    for name in ("amd-fy26q3.json", "mu-fy22q1.json"):
        copyfile(examples / name, source / name)
    root = tmp_path / "review"
    assert build_collection(source, root) == 2
    assert '"ticker": "AMD"' in (root / "replay.json").read_text(encoding="utf-8")
    write_review_page(root)
    create_manifest(root)
    verify_manifest(root)
    for name in ("review", "morning-brief", "earnings-week", "proof", "replays", "ask"):
        assert (root / f"{name}.html").is_file()
    assert "Choose a replay" in (root / "review.html").read_text(encoding="utf-8")
    assert "Explore NVDA replay" not in (root / "hero.html").read_text(encoding="utf-8")
    assert "curated NVIDIA case is unavailable" in (root / "earnings.html").read_text(encoding="utf-8")
    brief = (root / "morning-brief.html").read_text(encoding="utf-8")
    assert 'data-watch-row="AMD"' in brief and 'data-watch-row="MU"' in brief
