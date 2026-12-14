"""Execute warm replay plans and verify complete result bytes on a mounted disk."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import perf_counter

from replay import phases


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(raw):
    return sha256(raw).hexdigest()


def write_bytes(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".tmp")
    with pending.open("wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    pending.replace(path)


def get_json(path):
    return json.loads(path.read_bytes())


def main(action, scenario, attempt, index=0, count=1):
    root = Path(__file__).resolve().parent
    snapshot = root / "snapshots" / scenario
    baseline = root / "baseline"
    run = root / "attempts" / attempt
    engine = digest((root / "replay.py").read_bytes())

    if action == "seed":
        rows = {}
        for case in sorted(snapshot.iterdir()):
            raw = case.read_bytes()
            key = digest(raw)
            replay = encode(phases(raw))
            write_bytes(baseline / f"{engine}-{key}.json", replay)
            rows[case.name] = {"input": key, "result": digest(replay)}
        write_bytes(baseline / "index.json", encode({"engine": engine, "cases": rows}))
        return {"case_count": len(rows)}

    saved = {"engine": engine, "cases": {}} if scenario == "cold" else get_json(baseline / "index.json")
    prior = saved["cases"]
    if action == "plan":
        inputs = {case.name: digest(case.read_bytes()) for case in sorted(snapshot.iterdir())}
        clean = sorted(name for name, key in inputs.items()
                       if engine == saved["engine"] and name in prior and prior[name]["input"] == key)
        dirty = sorted(inputs.keys() - set(clean))
        plan = {"inputs": inputs, "clean": clean, "dirty": dirty, "engine": engine}
        write_bytes(run / "plan.json", encode(plan))
        return {"reused": len(clean), "reprocessed": len(dirty), "dirty": dirty,
                "input_sha256": digest(encode(inputs))}

    plan = get_json(run / "plan.json")
    if engine != plan["engine"]:
        raise ValueError("Replay engine changed after planning")
    dirty = plan["dirty"]
    if action == "worker":
        compute_seconds = 0.0
        write_seconds = 0.0
        rows = {}
        input_bytes = output_bytes = 0
        for name in dirty[index::count]:
            started = perf_counter()
            raw = (snapshot / name).read_bytes()
            if digest(raw) != plan["inputs"][name]:
                raise ValueError("Replay input changed after planning")
            replay = encode(phases(raw))
            input_bytes += len(raw)
            output_bytes += len(replay)
            rows[name] = digest(replay)
            compute_seconds += perf_counter() - started
            started = perf_counter()
            write_bytes(run / "changed" / name, replay)
            write_seconds += perf_counter() - started
        write_bytes(run / f"worker-{index}.json", encode(rows))
        return {"reprocessed": len(rows), "input_bytes": input_bytes, "output_bytes": output_bytes, "compute_seconds": round(compute_seconds, 6),
                "write_seconds": round(write_seconds, 6)}

    if action != "verify":
        raise ValueError("Unknown incremental replay action")
    changed = {}
    for index in range(count):
        rows = get_json(run / f"worker-{index}.json")
        if set(rows) != set(dirty[index::count]):
            raise ValueError("Worker output incomplete or in the wrong shard")
        changed.update(rows)
    output = {}
    for name in plan["clean"]:
        record = prior[name]
        raw = (baseline / f"{engine}-{record['input']}.json").read_bytes()
        if digest(raw) != record["result"]:
            raise ValueError("Cached replay was modified")
        output[name] = record["result"]
    for name, expected in changed.items():
        if digest((run / "changed" / name).read_bytes()) != expected:
            raise ValueError("Changed replay was modified")
        output[name] = expected
    if output.keys() != plan["inputs"].keys():
        raise ValueError("Incremental result did not cover the snapshot")
    result = encode(output)
    write_bytes(run / "verified.json", result)
    return {"result_sha256": digest(result), "case_count": len(output)}


if __name__ == "__main__":
    print(json.dumps(main(*sys.argv[1:4], *map(int, sys.argv[4:]))))
