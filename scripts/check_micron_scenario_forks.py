"""Run above/below EPS branches from one Micron checkpoint on Archil."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter
from uuid import uuid4
from zipfile import ZipFile

from check_archil_checkpoint_forks import IMAGE, ROOT, SANDBOX_DIR, exec_checked

sys.path.insert(0, str(ROOT))
from nightdesk import archil_io
from nightdesk.micron_forks import BRANCH_OFFSETS, SEAL_FILE, verify_fork_receipt
from nightdesk.scenario_capture import encode, verify_seal


def run(output):
    import archil

    registry_dir = ROOT / "examples" / "upcoming"
    seal_raw = (registry_dir / SEAL_FILE).read_bytes()
    seal = json.loads(seal_raw)
    disk = archil_io.connect(create=False)
    archive = Path(verify_seal(seal, disk=disk)).stem
    if archive != json.loads((registry_dir / "verified-seals.json").read_bytes())[SEAL_FILE]:
        raise ValueError("Unexpected Micron seal in the pinned archive")
    reference = seal["packet"]["scenario"]["eps_reference"]
    tag = f"nd-micron-fork-{uuid4().hex[:10]}"
    report = {"schema": 1, "status": "failed", "region": os.getenv("ARCHIL_REGION", "aws-us-east-1"),
              "image": IMAGE, "archive_id": archive, "payload_sha256": seal["proof"]["payload_sha256"],
              "seal_file_sha256": sha256(seal_raw).hexdigest(), "eps_reference": reference,
              "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
              "forks": []}
    parent = None
    children = []
    step = "create_parent"
    try:
        parent = archil.create_sandbox(name=tag, base_image=IMAGE, vcpu_count=1, mem_size_mib=512,
                                       max_ttl_seconds=240, idle_ttl_seconds=90)
        prep = parent.exec(f"mkdir -p {SANDBOX_DIR}", timeout_seconds=15)
        if prep.exit_code:
            raise RuntimeError("Could not create the scratch workspace")
        step = "stage_verified_seal"
        with tempfile.TemporaryDirectory() as scratch:
            bundle = Path(scratch, "inputs.zip")
            with ZipFile(bundle, "w") as zipfile:
                zipfile.writestr(SEAL_FILE, seal_raw)
                for name in ("__init__.py", "micron_forks.py", "replay.py", "return_study.py", "scenario_capture.py"):
                    zipfile.write(ROOT / "nightdesk" / name, f"nightdesk/{name}")
            parent.files.upload_file(bundle, f"{SANDBOX_DIR}/inputs.zip")
        exec_checked(parent, "python -m zipfile -e inputs.zip .")
        step = "checkpoint"
        started = perf_counter()
        parent = parent.pause()
        report["pause_wall_seconds"] = round(perf_counter() - started, 6)
        checkpoint = parent.checkpoint
        if not checkpoint:
            raise RuntimeError("Archil did not report a checkpoint")
        checkpoint_hash = sha256(checkpoint.encode()).hexdigest()
        report["checkpoint_sha256"] = checkpoint_hash
        step = "run_forks"
        for name in BRANCH_OFFSETS:
            started = perf_counter()
            child = parent.fork(name=f"{tag}-{name}")
            boot = perf_counter() - started
            children.append(child)
            if parent.checkpoint != checkpoint:
                raise RuntimeError("Forks did not come from the same paused checkpoint")
            baseline = exec_checked(child, f"test ! -e result.json && sha256sum {SEAL_FILE}").split()[0]
            started = perf_counter()
            exec_checked(child, f"python -m nightdesk.micron_forks {name} {SEAL_FILE} result.json")
            work = perf_counter() - started
            result = json.loads(exec_checked(child, "cat result.json"))
            readback = exec_checked(child, "sha256sum result.json").split()[0]
            report["forks"].append({"result": result, "checkpoint_sha256": checkpoint_hash,
                                    "seal_sha256": baseline, "output_absent_before": True,
                                    "output_sha256": readback, "boot_wall_seconds": round(boot, 6),
                                    "analysis_wall_seconds": round(work, 6)})
        step = "verify_parent_and_siblings"
        for child, row in zip(children, report["forks"], strict=True):
            row["after_sibling_sha256"] = exec_checked(child, "sha256sum result.json").split()[0]
        parent = parent.resume()
        report["parent_seal_after_sha256"] = exec_checked(parent, f"test ! -e result.json && sha256sum {SEAL_FILE}").split()[0]
        report.update(status="passed", same_checkpoint=True, writes_isolated=True, parent_output_absent=True)
        verify_fork_receipt(report, seal_raw)
    except Exception as error:
        report.update(status="failed", failed_step=step, error_type=type(error).__name__)
        raise
    finally:
        for sandbox in [*children, parent]:
            if sandbox is not None:
                try:
                    if sandbox.refresh().status == "running":
                        sandbox.stop()
                except Exception:
                    report["cleanup_warning"] = "A scratch sandbox may stay active until its configured TTL."
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(encode(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
