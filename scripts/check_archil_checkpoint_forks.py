"""Verify two isolated Night Desk sandbox forks from one paused root checkpoint."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import monotonic, perf_counter, sleep
from uuid import uuid4
from zipfile import ZipFile

from measure_archil_replays import ENGINE, WORKER, encoded, file_corpus

ROOT = Path(__file__).resolve().parents[1]
SANDBOX_DIR = "/root/night-desk-fork"
IMAGE = "python:3.13"


def exec_checked(sandbox, command):
    result = sandbox.exec(command, cwd=SANDBOX_DIR, timeout_seconds=30)
    if result.exit_code:
        raise RuntimeError(f"Scratch sandbox command exited {result.exit_code}")
    return result.stdout.strip()


def clean_experiment_sandboxes(tag, sandboxes, *, pause=sleep, clock=monotonic):
    """Release only the scratch handles created by this experiment."""
    from archil import ArchilError

    outcomes = []
    for sandbox in sandboxes:
        if sandbox is None:
            continue
        row = {"name": sandbox.name, "deleted": False}
        outcomes.append(row)
        if sandbox.name != tag and not sandbox.name.startswith(tag + "-"):
            row["error_type"] = "unexpected_sandbox_name"
            continue

        try:
            current = sandbox.refresh()
            if current.status == "running":
                current = current.stop()
            if current.status not in {"deleting", "deleted"}:
                current.delete()
            deadline = clock() + 15
            while current.status != "deleted" and clock() < deadline:
                current = current.refresh()
                if current.status != "deleted":
                    pause(.5)
            row["deleted"] = current.status == "deleted"
            if not row["deleted"]:
                row["error_type"] = "deletion_unconfirmed"
        except ArchilError as error:
            if error.status == 404:
                row["deleted"] = True
            else:
                row["error_type"] = type(error).__name__
        except Exception as error:
            row["error_type"] = type(error).__name__
    return outcomes


def run(output):
    sys.path.insert(0, str(ROOT))
    from nightdesk import archil_io
    from nightdesk.replay import phases
    import archil

    archil_io.load_env()
    region = os.environ.get("ARCHIL_REGION", "aws-us-east-1")
    archil.configure(api_key=os.environ["ARCHIL_API_KEY"], region=region)
    tag = f"nd-proof-fork-{uuid4().hex[:10]}"
    cases = file_corpus()
    files = {f"cases/{case.name}": case.read_bytes() for case in cases}
    inputs = {case.name: sha256(files[f"cases/{case.name}"]).hexdigest() for case in cases}
    reference = sha256(encoded({name: sha256(encoded(phases(files[f"cases/{name}"]))).hexdigest()
                                for name in inputs})).hexdigest()
    files.update({"inputs.json": encoded(inputs), "worker.py": WORKER.read_bytes(), "replay.py": ENGINE.read_bytes()})
    report = {"schema": 1, "status": "failed", "region": region, "image": IMAGE, "input_count": len(inputs),
              "corpus_sha256": sha256(files["inputs.json"]).hexdigest(), "expected_result_sha256": reference,
              "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
              "forks": []}
    children = []
    parent = None
    step = "create_parent"
    try:
        parent = archil.create_sandbox(name=tag, base_image=IMAGE, vcpu_count=1, mem_size_mib=512,
                                       max_ttl_seconds=240, idle_ttl_seconds=90)
        parent.exec(f"mkdir -p {SANDBOX_DIR}", timeout_seconds=15)
        step = "stage_corpus"
        with tempfile.TemporaryDirectory() as scratch:
            bundle = Path(scratch, "inputs.zip")
            with ZipFile(bundle, "w") as zipfile:
                for name, data in files.items():
                    zipfile.writestr(name, data)
            parent.files.upload_file(bundle, f"{SANDBOX_DIR}/inputs.zip")
        exec_checked(parent, "python -m zipfile -e inputs.zip .")
        step = "pause_parent"
        start = perf_counter()
        parent = parent.pause()
        report["pause_wall_seconds"] = round(perf_counter() - start, 6)
        if not parent.checkpoint:
            raise RuntimeError("Paused sandbox did not report its checkpoint")
        checkpoint = parent.checkpoint
        step = "fork_and_replay"
        for name, workers in (("serial", 1), ("parallel", 4)):
            start = perf_counter()
            child = parent.fork(name=f"{tag}-{name}")
            children.append(child)
            boot = perf_counter() - start
            if parent.checkpoint != checkpoint:
                raise RuntimeError("Source checkpoint changed between forks")
            before = exec_checked(child, "sha256sum inputs.json && test ! -e selection.txt").split()[0]
            if before != report["corpus_sha256"]:
                raise RuntimeError("Fork did not start from the expected corpus")
            shell = ("python worker.py worker trial 1 0" if workers == 1 else
                     "for i in 0 1 2 3; do python worker.py worker trial 4 $i & done; wait")
            start = perf_counter()
            result = json.loads(exec_checked(child, f"{{ {shell}; }} >/dev/null && python worker.py verify trial {workers}"))
            if result["result_sha256"] != reference or result["case_count"] != len(inputs):
                raise RuntimeError("Fork did not match the reference result")
            exec_checked(child, f"printf %s {name} > selection.txt")
            report["forks"].append({"name": name, "workers": workers, "boot_wall_seconds": round(boot, 6),
                                    "replay_wall_seconds": round(perf_counter()-start, 6), "result": result})
        step = "verify_isolation"
        for child, measurement in zip(children, report["forks"], strict=True):
            if exec_checked(child, "cat selection.txt") != measurement["name"]:
                raise RuntimeError("Sibling writes were not isolated")
        parent = parent.resume()
        if exec_checked(parent, "test ! -e selection.txt && sha256sum inputs.json").split()[0] != report["corpus_sha256"]:
            raise RuntimeError("Fork writes changed the baseline")
        report.update(status="passed", same_checkpoint=True, writes_isolated=True, parent_unchanged=True)
    except Exception as error:
        report.update(failed_step=step, error_type=type(error).__name__)
        raise
    finally:
        report["sandbox_cleanup"] = clean_experiment_sandboxes(tag, [*children, parent])
        cleanup_failed = any(not resource["deleted"] for resource in report["sandbox_cleanup"])
        completed = report["status"] == "passed"
        if cleanup_failed and completed:
            report.update(status="failed", failed_step="cleanup")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(encoded(report) + b"\n")
        if completed and cleanup_failed:
            raise RuntimeError("Could not confirm deletion of all experiment sandboxes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
