"""Compare warm Night Desk replay on unchanged and partially revised corpora."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter
from uuid import uuid4

from measure_archil_replays import ENGINE, ROOT, encoded, file_corpus

WORKER = Path(__file__).with_name("incremental_replay_worker.py")


def fixture():
    original = {path.name: path.read_bytes() for path in file_corpus()}
    revised = original.copy()
    # Deterministic test revisions, never used as historical market observations.
    for name in sorted(original)[::7]:
        case = json.loads(original[name])
        close = case["observations"]["after_close"]
        close["value"] = str(Decimal(close["value"]) + Decimal("0.01"))
        revised[name] = encoded(case)
    return {"unchanged": original, "partial": revised}


def benchmark(output, disk_name, repetitions):
    sys.path.insert(0, str(ROOT))
    from nightdesk.replay import phases

    snapshots = fixture()
    inputs = {scenario: {name: sha256(raw).hexdigest() for name, raw in cases.items()}
              for scenario, cases in snapshots.items()}
    reference = {scenario: sha256(encoded({name: sha256(encoded(phases(raw))).hexdigest()
                                           for name, raw in cases.items()})).hexdigest()
                 for scenario, cases in snapshots.items()}
    changed = sorted(name for name in inputs["partial"] if inputs["partial"][name] != inputs["unchanged"][name])
    disk = None
    samples = []
    with tempfile.TemporaryDirectory(prefix="night-desk-incremental-") as local:
        if disk_name:
            from nightdesk import archil_io
            disk = archil_io.connect(disk_name, create=False)
            prefix = f"benchmarks/night-desk-incremental/{uuid4().hex}"
            remote = f"/mnt/archil/{prefix}"

        def stage(name, raw):
            if disk is not None:
                disk.put_object(f"{prefix}/{name}", raw, "application/octet-stream")
            else:
                path = Path(local, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)

        for scenario, cases in snapshots.items():
            for name, raw in cases.items():
                stage(f"snapshots/{scenario}/{name}", raw)
        stage("worker.py", WORKER.read_bytes())
        stage("replay.py", ENGINE.read_bytes())

        def invoke(*args):
            command = list(map(str, args))
            started = perf_counter()
            if disk is not None:
                result = disk.exec(f"python3 {remote}/worker.py {' '.join(command)}", timeout_seconds=60)
                if result.exit_code:
                    raise RuntimeError(f"Incremental replay {args[0]} failed: {result.stderr[-400:]}")
            else:
                result = subprocess.run([sys.executable, str(Path(local, "worker.py")), *command],
                                        capture_output=True, text=True, check=True, timeout=60)
            return {**json.loads(result.stdout), "wall_seconds": round(perf_counter() - started, 6)}

        seed = invoke("seed", "unchanged", "seed")
        for repeat in range(1, repetitions + 1):
            configurations = [(scenario, workers) for scenario in snapshots for workers in (1, 4)]
            for scenario, workers in configurations if repeat % 2 else reversed(configurations):
                attempt = f"{repeat}-{scenario}-{workers}"
                started = perf_counter()
                plan = invoke("plan", scenario, attempt)
                if (plan["input_sha256"] != sha256(encoded(inputs[scenario])).hexdigest()
                        or plan["dirty"] != (changed if scenario == "partial" else [])):
                    raise ValueError("Planner invalidation disagrees with independent fixture")
                active = min(workers, plan["reprocessed"])
                work = []
                dispatch_seconds = 0.0
                if active:
                    dispatched = perf_counter()
                    with ThreadPoolExecutor(max_workers=active) as pool:
                        work = list(pool.map(lambda index: invoke("worker", scenario, attempt, index, active),
                                             range(active)))
                    dispatch_seconds = perf_counter() - dispatched
                checked = invoke("verify", scenario, attempt, 0, active)
                if (checked["result_sha256"] != reference[scenario] or checked["case_count"] != seed["case_count"]
                        or sum(row["reprocessed"] for row in work) != plan["reprocessed"]):
                    raise ValueError("Incremental result differs from an independent full replay")
                samples.append({"scenario": scenario, "repeat": repeat, "configured_workers": workers,
                                "active_workers": active, "reused": plan["reused"], "reprocessed": plan["reprocessed"],
                                "detect_seconds": plan["wall_seconds"], "replay_seconds": round(dispatch_seconds, 6),
                                "verify_seconds": checked["wall_seconds"], "workers": work,
                                "total_seconds": round(perf_counter() - started, 6), "result_sha256": checked["result_sha256"]})
    receipt = {"schema": 1, "backend": "archil" if disk is not None else "local",
               "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
               "region": os.environ.get("ARCHIL_REGION", "aws-us-east-1") if disk is not None else None,
               "engine_sha256": sha256(ENGINE.read_bytes()).hexdigest(), "fixture": "synthetic_close_plus_0.01",
               "inputs": inputs, "changed_cases": changed, "reference_sha256": reference,
               "seed_seconds_not_timed": seed["wall_seconds"], "samples": samples,
               "default_exec_calls": 1 + sum(2 + s["active_workers"] for s in samples) if disk is not None else 0}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(encoded(receipt) + b"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--disk")
    parser.add_argument("--repetitions", type=int, choices=(1, 2, 3), default=3)
    args = parser.parse_args()
    benchmark(args.output, args.disk, args.repetitions)
