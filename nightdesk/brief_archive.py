"""Read a consistent, committed archive snapshot through any byte reader."""
from hashlib import sha256
import json
import re

JOURNAL = ".night-publish.json"
CLAIMS = "briefs/claims.jsonl"
RUNS = "runs.jsonl"
BRIEF_PATH = re.compile(r"briefs/[\w.-]+\.md", re.ASCII)


def lines(raw):
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def committed_bytes(raw, journal, key):
    if journal is None:
        return raw
    size = journal["append_files"][key]
    if size is None:
        return b""
    if type(size) is not int or not 0 <= size <= len(raw):
        raise ValueError("Publication journal refers to unreadable archive bytes")
    return raw[:size]


def read_archive(read, wanted=None):
    """Return the selected Markdown and the matching claim/run snapshot.

    During publication, only the byte ranges committed before the journal are
    eligible for display. The optional archived result binds newer briefs to
    the exact Markdown recorded by the publishing attempt. When that result
    cannot be verified, continue to an earlier committed brief.
    """
    for _ in range(3):
        before = read(JOURNAL)
        ledger = read(CLAIMS) or b""
        history = read(RUNS) or b""
        if before != read(JOURNAL):
            continue
        journal = json.loads(before) if before is not None else None
        claims = lines(committed_bytes(ledger, journal, CLAIMS))
        runs = lines(committed_bytes(history, journal, RUNS))
        paths = dict.fromkeys(claim.get("brief") for claim in reversed(claims))
        selected = None
        for path in paths:
            if not isinstance(path, str) or not BRIEF_PATH.fullmatch(path) or (wanted and path != wanted):
                continue
            brief = read(path)
            if not brief:
                continue
            associated = [claim for claim in claims if claim["brief"] == path]
            published = [run for run in runs if run.get("brief") == path]
            if len(published) > 1:
                raise ValueError("Duplicate publication records for the same brief")
            legacy = [run for run in runs if "brief" not in run and run.get("ts") == associated[0].get("run")
                      and run.get("wrote", True)]
            run = published[0] if published else legacy[0] if len(legacy) == 1 else {}
            if run.get("result_sha256"):
                attempt = run.get("attempt_id", "")
                if not re.fullmatch(r"[a-f0-9]{32}", attempt):
                    raise ValueError("Invalid archived attempt identifier")
                result = read(f"attempts/completed/{attempt}.json")
                if result is None or sha256(result).hexdigest() != run["result_sha256"]:
                    continue
                if json.loads(result)["brief"].encode("utf-8") != brief:
                    continue
            selected = {"path": path, "brief": brief, "claims": associated, "run": run,
                        "committed_paths": [row["brief"] for row in runs if row.get("brief")]}
            break

        after_ledger = read(CLAIMS) or b""
        after_history = read(RUNS) or b""
        if before == read(JOURNAL):
            old = (committed_bytes(ledger, journal, CLAIMS), committed_bytes(history, journal, RUNS))
            new = (committed_bytes(after_ledger, journal, CLAIMS), committed_bytes(after_history, journal, RUNS))
            if old == new:
                return selected
    raise RuntimeError("Archive changed while being read")
