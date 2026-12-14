"""Evaluate two hypothetical Micron outcomes against an immutable pre-release seal."""

from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys

from .return_study import scenario_bucket
from .scenario_capture import encode, verify_seal

SEAL_FILE = "micron-any-beat-pre-release-seal.json"
RECEIPT_FILE = "micron-scenario-forks.json"
RECOVERY_FILE = "micron-fork-recovery.json"
BRANCH_OFFSETS = {"above": Decimal("1.00"), "below": Decimal("-1.00")}


def evaluate_fork(seal, branch):
    verify_seal(seal)
    scenario = seal["packet"]["scenario"]
    if (scenario["ticker"] != "MU" or scenario["quarter"] != "Q1 FY2027"
            or scenario["surprise_threshold_pct"] is not None):
        raise ValueError("Expected Micron's pinned any-beat seal")
    reference = Decimal(scenario["eps_reference"]["value"])
    hypothetical = reference + BRANCH_OFFSETS[branch]
    bucket = scenario_bucket(hypothetical, reference, None)
    history = scenario["scenarios"][bucket]
    return {
        "branch": branch,
        "hypothetical_eps": str(hypothetical),
        "surprise_pct": str((100 * (hypothetical - reference) / reference).quantize(Decimal("0.01"))),
        "bucket": bucket,
        "historical_observations": history["stock_n"],
        "historical_stock_range_pct": history["stock_range_pct"],
        "historical_stock_median_pct": history["stock_median_pct"],
        "historical_stock_directions": history["stock_directions"],
        "historical_relative_observations": history["n"],
        "historical_relative_range_pp": history["range_pp"],
    }


def verify_fork_receipt(receipt, seal_raw):
    seal = json.loads(seal_raw)
    archive = verify_seal(seal)
    seal_hash = sha256(seal_raw).hexdigest()
    if (receipt["schema"] != 1 or receipt["status"] != "passed"
            or receipt["archive_id"] != Path(archive).stem
            or receipt["payload_sha256"] != seal["proof"]["payload_sha256"]
            or receipt["seal_file_sha256"] != seal_hash
            or receipt["parent_seal_after_sha256"] != seal_hash
            or not receipt["parent_output_absent"]
            or receipt["eps_reference"] != seal["packet"]["scenario"]["eps_reference"]
            or not receipt["same_checkpoint"] or not receipt["writes_isolated"]):
        raise ValueError("Micron fork receipt does not match the sealed starting state")
    forks = receipt["forks"]
    if len(forks) != 2 or {row["result"]["branch"] for row in forks} != set(BRANCH_OFFSETS):
        raise ValueError("Expected one above and one below Micron fork")
    for row in forks:
        expected = evaluate_fork(seal, row["result"]["branch"])
        result_hash = sha256(encode(expected)).hexdigest()
        if (row["seal_sha256"] != seal_hash or not row["output_absent_before"]
                or row["checkpoint_sha256"] != receipt["checkpoint_sha256"]
                or row["result"] != expected or row["output_sha256"] != result_hash
                or row["after_sibling_sha256"] != result_hash):
            raise ValueError("Micron fork output does not match the sealed scenario")

    if "recovery" in receipt:
        recovery = receipt["recovery"]
        by_branch = {row["result"]["branch"]: row for row in forks}
        if (recovery["method"] != "stop-and-refork"
                or recovery["interrupted_branch"] != "above" or recovery["sibling_branch"] != "below"
                or recovery["stopped_status"] not in {"stopped", "terminated", "expired"}
                or recovery["checkpoint_sha256"] != receipt["checkpoint_sha256"]
                or recovery["restored_seal_sha256"] != seal_hash
                or recovery["restored_output_absent_before"] is not True
                or recovery["restored_output_sha256"] != by_branch["above"]["output_sha256"]
                or recovery["sibling_during_sha256"] != by_branch["below"]["output_sha256"]
                or recovery["sibling_after_sha256"] != by_branch["below"]["output_sha256"]):
            raise ValueError("Micron recovery receipt does not prove isolated reconstruction")
        for key in ("stop_wall_seconds", "restored_boot_wall_seconds", "restored_analysis_wall_seconds"):
            duration = Decimal(str(recovery[key]))
            if not duration.is_finite() or duration < 0:
                raise ValueError("Micron recovery time must be finite and nonnegative")


if __name__ == "__main__":
    branch, seal_path, output = sys.argv[1:]
    with Path(output).open("xb") as stream:
        stream.write(encode(evaluate_fork(json.loads(Path(seal_path).read_bytes()), branch)))
