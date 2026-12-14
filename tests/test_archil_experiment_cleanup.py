import json
from types import SimpleNamespace

import pytest

from nightdesk import archil_io
from scripts.measure_archil_replays import clean_scratch_prefix, run_benchmark


def test_fan_out_cleans_only_its_prefix_when_staging_fails(monkeypatch, tmp_path):
    class FailedStageDisk:
        def put_object(self, name, contents, content_type):
            self.prefix = name.split("/cases/")[0]
            raise OSError("staging interrupted")

        def exec(self, command, timeout_seconds):
            assert f"/mnt/archil/{self.prefix}" in command
            assert "assert not p.exists()" in command
            assert timeout_seconds == 20
            self.cleaned = True
            return SimpleNamespace(exit_code=0)

    disk = FailedStageDisk()
    monkeypatch.setattr(archil_io, "connect", lambda _name, *, create: disk)
    output = tmp_path / "receipt.json"
    with pytest.raises(OSError, match="staging interrupted"):
        run_benchmark(output, "scratch-disk", 1)
    assert disk.cleaned
    assert not output.exists()
    diagnostic = json.loads((tmp_path / "receipt-diagnostics.json").read_bytes())
    assert diagnostic["status"] == "failed"
    assert diagnostic["scratch_prefix"] == disk.prefix
    assert diagnostic["scratch_cleanup_verified"] is True


@pytest.mark.parametrize("prefix", ["benchmarks/night-desk", "benchmarks/../production", "briefs/2026-12-12.md"])
def test_fan_out_refuses_cleanup_outside_an_experiment_prefix(prefix):
    with pytest.raises(ValueError, match="unrecognized benchmark prefix"):
        clean_scratch_prefix(object(), prefix)



def test_fork_cleanup_handles_running_child_and_paused_parent(monkeypatch):
    from pathlib import Path

    from archil import ArchilError

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from check_archil_checkpoint_forks import clean_experiment_sandboxes

    actions = []
    tag = "nd-micron-fork-test"

    class Sandbox:
        def __init__(self, name, status, unavailable=False):
            self.name, self.status, self.unavailable = name, status, unavailable

        def refresh(self):
            if self.status == "deleted":
                raise ArchilError("gone", status=404)
            return self

        def stop(self):
            actions.append((self.name, "stop"))
            self.status = "stopped"
            return self

        def delete(self):
            actions.append((self.name, "delete"))
            if self.unavailable:
                raise ArchilError("unavailable", status=503)
            self.status = "deleted"

    running = Sandbox(tag + "-above", "running")
    paused = Sandbox(tag, "paused")
    unrelated = Sandbox("production", "running")
    failed = Sandbox(tag + "-below", "stopped", unavailable=True)
    result = clean_experiment_sandboxes(tag, [running, failed, paused, unrelated])
    assert actions == [(running.name, "stop"), (running.name, "delete"), (failed.name, "delete"), (paused.name, "delete")]
    assert [row["deleted"] for row in result] == [True, False, True, False]
    assert result[1]["error_type"] == "ArchilError"
    assert result[3]["error_type"] == "unexpected_sandbox_name"
