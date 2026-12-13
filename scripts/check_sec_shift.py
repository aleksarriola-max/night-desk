"""Replay a live-source EDGAR night shift in an isolated Archil directory."""
import argparse
import datetime as dt
import io
import json
import os
import sys
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk import archil_io
from nightdesk.public_nightly import public_snapshot, write_public_artifact

PROGRAM = """
import json
import sys
from pathlib import Path
import nd_common as common
import nd_engine as engine
import nd_filings

day = common.today()
mode = sys.argv[1]
public_mode = len(sys.argv) > 2
issuer = {'cik': 1045810, 'name': 'NVIDIA'}
skipped = ['earnings', 'insiders']
failed = {'NVDA': 'filings: simulated refresh interruption after the verified retry'} if mode == 'partial' else {}
coverage = json.dumps({'failed': failed, 'skipped_sources': skipped}, sort_keys=True).encode()
coverage_id = common.sha(coverage)
coverage_path = Path(common.p('coverage', coverage_id + '.json'))
coverage_path.parent.mkdir(exist_ok=True)
coverage_path.write_bytes(coverage)
# Model an overlapping run replacing the old shared preview snapshot.
common.jsave(common.p('coverage.json'), {'failed': {'OTHER': 'snapshot from a different run'}})
if mode == 'seed':
    common.jsave(common.p('watchlist.json'), {'tickers': {'NVDA': issuer}})
acc = '0001045810-26-000088'
fetched = ({'new': []} if mode == 'partial' else
           nd_filings.fetch_one('NVDA', issuer, day, lookback_days=2, max_new=12, keep_periodic=1))
archive = Path(common.p('briefs'))
before = {file.name: common.sha(file.read_bytes()) for file in archive.glob('*') if file.is_file()}
result = engine.night(coverage_id=coverage_id, attempt_id=sys.argv[2] if public_mode else None)
after = {file.name: common.sha(file.read_bytes()) for file in archive.glob('*') if file.is_file()}
if mode in ('retry', 'partial'):
    assert before and after == before
assert result['notes']['skipped_sources'] == skipped
assert result['notes']['failed'] == failed
assert 'Sources skipped for this run: earnings, insiders.' in result['brief']
run_log = list(common.jl_read(common.p('runs.jsonl')))[-1][1]
assert run_log['skipped_sources'] == skipped
assert run_log['failed'] == sorted(failed)
assert run_log['coverage_sha256'] == coverage_id
if mode == 'seed':
    assert acc not in nd_filings.load_index('NVDA')
elif mode == 'report':
    assert result['wrote'] and result['changes'] > 0
    assert any(c['data'].get('acc') == acc or acc in c['data'].get('accs', [])
               for c in result['claims'])
    assert any(m['acc'] == acc for m in engine.packet('NVDA')['earnings_exhibits'])
else:
    assert fetched['new'] == [] and not result['wrote'] and result['changes'] == 0
    assert '**No verified changes.**' in result['brief']
    if mode == 'partial':
        assert 'COVERAGE GAP' in result['brief']
        assert 'all 1 tickers refreshed' not in result['brief']
verification = engine.verify_all()
assert verification['ok']
assert verification['run_coverage']['verified_runs'] == len(common.jl_read(common.p('runs.jsonl')))
summary = {'cutoff': day.isoformat(), 'filings_added': len(fetched['new']),
                  'published': result['wrote'], 'changes': result['changes'],
                  'verified_claims': verification['verified'],
                  'verified_exhibits': verification['earnings_exhibits']['verified'],
                  'skipped_sources': run_log['skipped_sources'], 'failed_tickers': run_log['failed'],
                  'coverage_gap': 'COVERAGE GAP' in result['brief'], 'archive_unchanged': before == after, 'coverage_sha256': coverage_id,
                  'verified_coverage_runs': verification['run_coverage']['verified_runs']}
if public_mode and mode == 'report':
    summary['public_input'] = {
        'attempt_id': sys.argv[2], 'coverage_sha256': coverage_id, 'dry_run': False,
        'publication_withheld': False, 'run': result['run_ts'], 'published': result['wrote'],
        'stages': {'publish': {'status': 'confirmed'}}, 'ticker_count': len(result['names']),
        'tickers_confirmed_for_attempted_sources': len(result['names']) - len(failed),
        'verified_changes': result['changes'], 'skipped_sources': skipped,
        'source_failures': {'filings': failed, 'earnings': {}, 'insiders': {}},
        'public_filing_changes': result.get('public_filing_changes', []),
    }
print(json.dumps(summary))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-artifact", type=Path,
                        help="export sanitized evidence from the isolated historical report stage")
    args = parser.parse_args()
    disk = archil_io.connect(create=False)
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        for path in (ROOT / "remote").glob("*.py"):
            archive.write(path, path.name)
        archive.writestr("__main__.py", PROGRAM)

    prefix = f"replays/smoke/sec-night-{uuid.uuid4().hex}"
    key = f"{prefix}/runner.zip"
    disk.put_object(key, payload.getvalue(), "application/zip")
    env = {"ND_ROOT": f"/mnt/archil/{prefix}", "PYTHONPATH": archil_io.PYLIB,
           "SEC_UA": "NightDesk-hackathon " + os.environ["SEC_CONTACT"]}
    receipt = {}
    dates = {"seed": dt.date(2026, 11, 16), "report": dt.date(2026, 11, 18),
             "retry": dt.date(2026, 11, 18), "partial": dt.date(2026, 11, 18)}
    for mode, day in dates.items():
        command = f"python3 /mnt/archil/{key} {mode}"
        attempt = uuid.uuid4().hex
        if args.public_artifact:
            command += f" {attempt}"
        process = disk.exec(command, env={**env, "ND_TODAY": day.isoformat()},
                            stream=True, timeout_seconds=120)
        result = process.wait()
        if result.exit_code:
            raise SystemExit(f"EDGAR replay {mode} failed: {result.stderr}")
        row = json.loads(result.stdout)
        if candidate := row.pop("public_input", None):
            repo, commit = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SHA"]
            run_id, run_attempt = os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"]
            candidate["workflow"] = {"commit": commit, "attempt": run_attempt,
                                     "run": f"https://github.com/{repo}/actions/runs/{run_id}"}
            snapshot = public_snapshot(candidate, repository=repo, commit=commit,
                                       run_id=run_id, run_attempt=run_attempt)
            assert snapshot["coverage"]["status"] == "partial"
            assert any(filing["ticker"] == "NVDA" and filing["accession"] == "0001045810-26-000088"
                       for filing in snapshot["filing_observations"]), snapshot
            write_public_artifact(snapshot, args.public_artifact)
        receipt[mode] = row
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
