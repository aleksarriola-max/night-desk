"""Fetch and validate a real SEC earnings exhibit inside an isolated Archil exec."""
import hashlib
import io
import json
import os
import sys
import zipfile
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk import archil_io

REMOTE_CHECK = r"""
import json
import re
import sys
from pathlib import Path
from decimal import Decimal
from tempfile import TemporaryDirectory
import nd_common
import nd_filings

period = sys.argv[1]
accession, filing_date, description = {
    'fy26q2': ('0001045810-25-000207', '2025-08-27', 'second quarter ended July 27, 2025'),
    'fy26q3': ('0001045810-25-000228', '2025-11-19', 'third quarter ended October 26, 2025'),
    'q4': ('0001045810-26-000019', '2026-02-25', 'fourth quarter ended January 25, 2026'),
    'q1': ('0001045810-26-000051', '2026-05-20', 'first quarter ended April 26, 2026'),
    'q2': ('0001045810-26-000073', '2026-08-26', 'second quarter ended July 26, 2026'),
    'q3': ('0001045810-26-000088', '2026-11-17', 'third quarter ended October 25, 2026'),
}[period]
base = 'https://www.sec.gov/Archives/edgar/data/1045810/' + accession.replace('-', '')
entry = {'acc': accession, 'filed': filing_date,
         'url': f"{base}/nvda-{filing_date.replace('-', '')}.htm"}
with TemporaryDirectory() as root:
    nd_common.ROOT = root
    nd_filings.archive_earnings_exhibits('NVDA', entry)
    manifest = nd_common.jload(nd_common.p('corpus', 'NVDA', 'exhibits', accession + '.json'))
    fiscal_year = '26' if period in ('fy26q2', 'fy26q3', 'q4') else '27'
    release = next(row for row in manifest['exhibits'] if row['url'] == f'{base}/{period[-2:]}fy{fiscal_year}pr.htm')
    text = Path(nd_common.p(release['path'])).read_bytes()
    assert release['type'] == 'EX-99.1'
    assert release['sha256'] == nd_common.sha(text)
    # Match the issuer's prose, including metric order, rather than searching for bare values.
    patterns = {
        'revenue': (rf'reported (?:record )?revenue for the {re.escape(description)}, of \$([0-9.]+) billion', 1),
        'gaap_eps': (r'GAAP and non-GAAP earnings per diluted share were \$([0-9.]+) and \$([0-9.]+), respectively', 1),
        'adjusted_eps': (r'GAAP and non-GAAP earnings per diluted share were \$([0-9.]+) and \$([0-9.]+), respectively', 2),
    }
    if period == 'q4':
        # The same paragraph also reports the full-year EPS.
        for name in ('gaap_eps', 'adjusted_eps'):
            pattern, group = patterns[name]
            patterns[name] = ('For the quarter, ' + pattern, group)
    if period == 'fy26q3':
        equal_eps = (r'GAAP and non-GAAP earnings per diluted share were both \$([0-9]+\.[0-9]+)', 1)
        patterns.update(gaap_eps=equal_eps, adjusted_eps=equal_eps)
    observations = {}
    for name, (pattern, group) in patterns.items():
        matches = [(number, match.group(group), nd_common.sha(line))
                   for number, line in enumerate(text.decode('utf-8').splitlines(), start=1)
                   for match in re.finditer(pattern, line)]
        if len(matches) != 1:
            raise ValueError(f'{name}: expected one matching line in the SEC exhibit, got {len(matches)}')
        number, value, line_hash = matches[0]
        observations[name] = {'value': value, 'line': number, 'line_sha256': line_hash}
    observations['gaap_eps']['basis'] = 'gaap-diluted'
    observations['adjusted_eps']['basis'] = 'issuer-adjusted-diluted'
    if fiscal_year == '27':
        commentary = next(row for row in manifest['exhibits']
                          if row['url'] == f'{base}/{period}fy27cfocommentary.htm')
        cfo_text = Path(nd_common.p(commentary['path'])).read_bytes()
        assert commentary['type'] == 'EX-99.2'
        assert commentary['sha256'] == nd_common.sha(cfo_text)
        cfo_lines = cfo_text.decode('utf-8').splitlines()
        [(number, line, match)] = [
            (number, line, match)
            for number, line in enumerate(cfo_lines, start=1)
            if (match := re.match(r'^Hyperscale ([0-9,.]+) ([0-9,.]+)(?: |$)', line))
        ]
        for name, column in ([('hyperscale_revenue_reported', 1), ('hyperscale_prior_recast', 2)]
                             if period == 'q2' else [('hyperscale_revenue_reported', 1)]):
            value = Decimal(match.group(column).replace(',', ''))
            if period in ('q1', 'q2'):
                value /= 1000
            observations[name] = {'value': str(value), 'line': number,
                                  'line_sha256': nd_common.sha(line), 'url': commentary['url'],
                                  'document_sha256': commentary['sha256']}
        if period == 'q2':
            [(number, line)] = [(number, line) for number, line in enumerate(cfo_lines, start=1)
                                if 'reclassified a company' in line and 'recast' in line]
            observations['hyperscale_prior_recast']['classification_note'] = {
                'line': number, 'line_sha256': nd_common.sha(line),
            }
    check = nd_filings.verify_earnings_exhibits()
    assert check == {'verified': len(manifest['exhibits']), 'errors': []}
    def unexpected_request(url):
        raise RuntimeError('Archive retry unexpectedly fetched an already committed exhibit')
    nd_filings.get = unexpected_request
    nd_filings.archive_earnings_exhibits('NVDA', entry)
    print(json.dumps({'accession': accession, 'url': release['url'],
                      'sha256': release['sha256'], 'lines': release['lines'],
                      'archived_exhibits': len(manifest['exhibits']), 'retry_used_network': False,
                      'observations': observations}))
"""


def main():
    disk = archil_io.connect(create=False)
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        for name in ("nd_common.py", "nd_filings.py"):
            archive.write(ROOT / "remote" / name, name)
        archive.writestr("__main__.py", REMOTE_CHECK)
    raw = payload.getvalue()
    key = f"replays/smoke/{hashlib.sha256(raw).hexdigest()}.zip"
    disk.put_object(key, raw, "application/zip")
    env = {"PYTHONPATH": archil_io.PYLIB, "SEC_UA": "NightDesk-hackathon " + os.environ["SEC_CONTACT"]}
    checks = {}
    for period in ("fy26q2", "fy26q3", "q4", "q1", "q2", "q3"):
        result = disk.exec(f"python3 /mnt/archil/{key} {period}", env=env,
                           stream=True, timeout_seconds=150).wait()
        if result.exit_code:
            raise SystemExit(f"Live SEC exhibit validation failed for {period}: {result.stderr}")
        receipt = json.loads(result.stdout)
        fiscal_year = "26" if period == "q4" else "27"
        case_id = period if period.startswith("fy") else f"fy{fiscal_year}{period}"
        case = json.loads((ROOT / "examples" / f"nvda-{case_id}.json").read_text(encoding="utf-8-sig"))
        if receipt["url"] != case["sources"]["release"]["url"]:
            raise SystemExit(f"SEC exhibit source disagrees with the curated case for {period}")
        for name, extracted in receipt["observations"].items():
            expected = case["observations"][name]
            if extracted.get("url", receipt["url"]) != case["sources"][expected["source"]]["url"]:
                raise SystemExit(f"SEC exhibit source disagrees with the curated case for {period} {name}")
            if (Decimal(extracted["value"]) != Decimal(expected["value"])
                    or extracted.get("basis") != expected.get("basis")):
                raise SystemExit(f"SEC exhibit disagrees with the curated case on {period} {name}")
            extracted["unit"] = expected["unit"]
        checks[period] = receipt
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
