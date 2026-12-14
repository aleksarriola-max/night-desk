"""Measure what the Night Desk archive reader can display during recovery on Archil."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Event
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk import archil_io
from nightdesk.brief_archive import read_archive
from scripts.check_publish_recovery import COVERAGE_ID, stage_publication_fixture


def measure(disk):
    prefix, env, command = stage_publication_fixture(disk)

    def run(mode, expected=0):
        result = disk.exec(f"{command} {mode} {COVERAGE_ID}", env=env, stream=True, timeout_seconds=45).wait()
        if result.exit_code != expected:
            raise RuntimeError(f"Archil {mode} failed: exit {result.exit_code} {result.stderr[-1000:]}")
        return json.loads(result.stdout) if result.stdout.strip() else None

    def read(key):
        return archil_io.read_optional_object(disk, prefix + key)

    def api():
        snapshot = read_archive(read)
        if snapshot is None:
            return None
        brief = snapshot["brief"]
        return {"path": snapshot["path"], "attempt": snapshot["run"].get("attempt_id"),
                "sha256": sha256(brief).hexdigest(), "bytes": len(brief),
                "committed_paths": snapshot["committed_paths"]}

    readers = {"mounted": lambda: run("observe"), "api": api}
    evidence = {"schema": 1, "status": "passed", "region": os.getenv("ARCHIL_REGION", "aws-us-east-1"),
                "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                "origin": "recovery_dispatch", "poll_interval_seconds": 0.15,
                "fault": "process_exit_after_run_log_before_journal_removal", "readers": {}}

    def sample(reader, origin=None):
        started = monotonic()
        try:
            snapshot = reader()
            result = {"brief": snapshot}
        except (RuntimeError, ValueError, OSError) as error:
            result = {"error": type(error).__name__}
        finished = monotonic()
        if origin is not None:
            result.update(start_ms=round((started - origin) * 1000, 2),
                          result_ms=round((finished - origin) * 1000, 2))
        return result

    gate = Event()

    def observe_recovery(reader, timeline, old):
        if not gate.wait(5):
            raise RuntimeError("Recovery was not dispatched")
        for _ in range(10):
            result = sample(reader, timeline["dispatch"])
            samples = timeline.setdefault("samples", [])
            samples.append(result)
            digest = (result.get("brief") or {}).get("sha256")
            if digest and digest != old:
                break
            sleep(0.15)
        return samples

    run("seed")
    with ThreadPoolExecutor(max_workers=3) as pool:
        baseline = dict(zip(readers, pool.map(sample, readers.values()), strict=True))
        old = baseline["api"]["brief"]
        if not old or old["attempt"] != "0" * 32 or baseline["mounted"] != baseline["api"]:
            raise RuntimeError("Readers do not agree on the baseline")
        run("interrupt-only", expected=75)
        fault_exit = monotonic()
        journal = json.loads(read(".night-publish.json"))
        staged_paths = [path for path, size in journal["append_files"].items()
                        if path.startswith("briefs/") and path.endswith(".md") and size is None]
        if len(staged_paths) != 1:
            raise RuntimeError("The interrupted fixture did not stage exactly one brief")
        staged = read(staged_paths[0])
        evidence["staged_sha256"] = sha256(staged).hexdigest()
        failed = dict(zip(readers, pool.map(sample, readers.values()), strict=True))
        if failed != baseline:
            raise RuntimeError("A reader exposed changed output before recovery")

        timeline = {name: {} for name in readers}
        observers = {name: pool.submit(observe_recovery, reader, timeline[name], old["sha256"])
                     for name, reader in readers.items()}
        started = monotonic()
        for stream in timeline.values():
            stream["dispatch"] = started
        evidence["fault_hold_ms"] = round((started - fault_exit) * 1000, 2)
        gate.set()
        recovered = run("recover")
        evidence["recovery_response_ms"] = round((monotonic() - started) * 1000, 2)
        assert recovered["retry_published"]
        for name, observer in observers.items():
            evidence["readers"][name] = {"baseline": baseline[name], "during_failure": failed[name],
                                         "polls": observer.result()}
        new = api()
        if (not new or new["attempt"] != "2" * 32 or new["sha256"] == old["sha256"]
                or new["committed_paths"] != [old["path"], new["path"]]):
            raise RuntimeError("Recovery did not create exactly one new visible publication")
        evidence["briefs"] = {"previous": read(old["path"]).decode("utf-8"),
                              "recovered": read(new["path"]).decode("utf-8")}
        if run("repeat")["wrote"]:
            raise RuntimeError("Repeat published additional output")
        after_retry = dict(zip(readers, pool.map(sample, readers.values()), strict=True))
        for name, observation in evidence["readers"].items():
            observation["after_retry"] = after_retry[name]
            if after_retry[name]["brief"] != new:
                raise RuntimeError(f"{name} changed after the repeat")
            previous = None
            seen_new = False
            for row in observation["polls"]:
                seen = row.get("brief")
                if seen == old:
                    previous = row["start_ms"]
                elif seen == new:
                    observation["first_new_ms"] = row["result_ms"]
                    observation["last_old_probe_start_ms"] = previous
                    seen_new = True
                    break
                elif "error" not in row:
                    raise RuntimeError(f"{name} exposed an incomplete or uncommitted brief")
            if not seen_new or any("error" in row for row in observation["polls"]):
                raise RuntimeError(f"{name} did not complete observation cleanly")
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    backend = parser.add_mutually_exclusive_group(required=True)
    backend.add_argument("--disk", help="dedicated Archil experiment disk")
    backend.add_argument("--temporary-pilot-disk", action="store_true",
                         help="provision and remove an isolated disk for a single experiment")
    args = parser.parse_args()
    if args.temporary_pilot_disk:
        from scripts.measure_archil_incremental import temporary_pilot_disk

        with temporary_pilot_disk("reader") as disk_name:
            receipt = measure(archil_io.connect(disk_name, create=False))
        receipt["temporary_disk_deleted"] = True
    else:
        disk_name = args.disk.strip()
        if not disk_name or disk_name.casefold() == archil_io.DEFAULT_DISK.casefold():
            parser.error("--disk must identify a dedicated experiment disk")
        receipt = measure(archil_io.connect(disk_name, create=False))
    from scripts.replay_bundle import verify_reader_visibility

    verify_reader_visibility(receipt)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
