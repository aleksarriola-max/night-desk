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
from nightdesk.replay import timestamp

REMOTE_CHECK = r"""
import json
import re
import sys
from pathlib import Path
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo
from tempfile import TemporaryDirectory
import nd_common
import nd_filings

def acceptance(manifest):
    return datetime.fromisoformat(manifest['accepted_eastern']).replace(tzinfo=ZoneInfo('America/New_York')).isoformat()


period = sys.argv[1]
accession, filing_date, description = {
    'mu-fy23q2': ('0000723125-23-000018', '2023-03-28', 'second quarter'),
    'mu-fy23q3': ('0000723125-23-000038', '2023-06-28', 'third quarter'),
    'mu-fy23q4': ('0000723125-23-000051', '2023-09-27', 'fourth quarter'),
    'mu-fy22q1': ('0000723125-21-000086', '2021-12-20', 'first quarter'),
    'mu-fy22q2': ('0000723125-22-000012', '2022-03-29', 'second quarter'),
    'mu-fy22q3': ('0000723125-22-000034', '2022-06-30', 'third quarter'),
    'mu-fy22q4': ('0000723125-22-000044', '2022-09-29', 'fourth quarter'),
    'mu-fy23q1': ('0000723125-22-000070', '2022-12-21', 'first quarter'),
    'mu-fy24q1': ('0000723125-23-000071', '2023-12-20', 'first quarter'),
    'mu-fy24q2': ('0000723125-24-000004', '2024-03-20', 'second quarter'),
    'mu-fy24q3': ('0000723125-24-000016', '2024-06-26', 'third quarter'),
    'mu-fy24q4': ('0000723125-24-000023', '2024-09-25', 'fourth quarter'),
    'mu-fy25q1': ('0000723125-24-000046', '2024-12-18', 'first quarter'),
    'mu-fy25q2': ('0000723125-25-000006', '2025-03-20', 'second quarter'),
    'mu-fy25q3': ('0000723125-25-000019', '2025-06-25', 'third quarter'),
    'mu-fy25q4': ('0000723125-25-000024', '2025-09-23', 'fourth quarter'),
    'mu-fy26q1': ('0000723125-25-000044', '2025-12-17', 'first quarter'),
    'mu-fy26q2': ('0000723125-26-000004', '2026-03-18', 'second quarter'),
    'mu-fy26q3': ('0000723125-26-000013', '2026-06-24', 'third quarter'),
    'mu-fy26q4': ('0000723125-26-000018', '2026-09-30', 'fourth quarter'),
    'avgo-fy26q1': ('0001730168-26-000011', '2026-03-04', 'first quarter'),
    'avgo-fy26q2': ('0001730168-26-000051', '2026-06-03', 'second quarter'),
    'avgo-fy26q3': ('0001730168-26-000076', '2026-09-02', 'third quarter'),
    'avgo-fy26q4': ('0001730168-26-000089', '2026-12-09', 'fourth quarter'),
    'avgo-fy25q1': ('0001730168-25-000009', '2025-03-06', 'first quarter'),
    'avgo-fy25q2': ('0001730168-25-000061', '2025-06-05', 'second quarter'),
    'avgo-fy25q4': ('0001730168-25-000116', '2025-12-11', 'fourth quarter'),
    'avgo-fy25q3': ('0001730168-25-000094', '2025-09-04', 'third quarter of 2025'),
    'amd-fy24q3': ('0000002488-24-000161', '2024-10-29', 'third quarter of 2024'),
    'amd-fy26q1': ('0000002488-26-000072', '2026-05-05', 'first quarter of 2026'),
    'amd-fy26q2': ('0000002488-26-000121', '2026-08-04', 'second quarter of 2026'),
    'amd-fy23q4': ('0000002488-24-000009', '2024-01-30', 'fourth quarter of 2023'),
    'amd-fy24q1': ('0000002488-24-000054', '2024-04-30', 'first quarter of 2024'),
    'amd-fy24q2': ('0000002488-24-000121', '2024-07-30', 'second quarter of 2024'),
    'amd-fy24q4': ('0000002488-25-000009', '2025-02-04', 'fourth quarter of 2024'),
    'amd-fy25q1': ('0000002488-25-000045', '2025-05-06', 'first quarter of 2025'),
    'amd-fy25q2': ('0000002488-25-000106', '2025-08-05', 'second quarter of 2025'),
    'amd-fy25q4': ('0000002488-26-000014', '2026-02-03', 'fourth quarter of 2025'),
    'amd-fy25q3': ('0000002488-25-000163', '2025-11-04', 'third quarter of 2025'),
    'amd-fy26q3': ('0000002488-26-000188', '2026-11-03', 'third quarter of 2026'),
    'fy24q3': ('0001045810-23-000225', '2023-11-21', 'third quarter ended October 29, 2023'),
    'fy24q4': ('0001045810-24-000028', '2024-02-21', 'fourth quarter ended January 28, 2024'),
    'fy25q1': ('0001045810-24-000113', '2024-05-22', 'first quarter ended April 28, 2024'),
    'fy25q2': ('0001045810-24-000262', '2024-08-28', 'second quarter ended July 28, 2024'),
    'fy25q3': ('0001045810-24-000315', '2024-11-20', 'third quarter ended October 27, 2024'),
    'fy25q4': ('0001045810-25-000021', '2025-02-26', 'fourth quarter ended January 26, 2025'),
    'fy26q1': ('0001045810-25-000115', '2025-05-28', 'first quarter ended April 27, 2025'),
    'fy26q2': ('0001045810-25-000207', '2025-08-27', 'second quarter ended July 27, 2025'),
    'fy26q3': ('0001045810-25-000228', '2025-11-19', 'third quarter ended October 26, 2025'),
    'q4': ('0001045810-26-000019', '2026-02-25', 'fourth quarter ended January 25, 2026'),
    'q1': ('0001045810-26-000051', '2026-05-20', 'first quarter ended April 26, 2026'),
    'q2': ('0001045810-26-000073', '2026-08-26', 'second quarter ended July 26, 2026'),
    'q3': ('0001045810-26-000088', '2026-11-17', 'third quarter ended October 25, 2026'),
}[period]
ticker, cik = {
    'amd-fy24q3': ('AMD', '2488'),
    'amd-fy25q3': ('AMD', '2488'),
    'amd-fy23q4': ('AMD', '2488'),
    'amd-fy24q1': ('AMD', '2488'),
    'amd-fy24q2': ('AMD', '2488'),
    'amd-fy24q4': ('AMD', '2488'),
    'amd-fy25q1': ('AMD', '2488'),
    'amd-fy25q2': ('AMD', '2488'),
    'amd-fy25q4': ('AMD', '2488'),
    'amd-fy26q1': ('AMD', '2488'),
    'amd-fy26q2': ('AMD', '2488'),
    'amd-fy26q3': ('AMD', '2488'),
    'avgo-fy25q4': ('AVGO', '1730168'),
    'avgo-fy26q1': ('AVGO', '1730168'),
    'avgo-fy26q2': ('AVGO', '1730168'),
    'avgo-fy26q3': ('AVGO', '1730168'),
    'avgo-fy26q4': ('AVGO', '1730168'),
    'avgo-fy25q1': ('AVGO', '1730168'),
    'avgo-fy25q2': ('AVGO', '1730168'),
    'avgo-fy25q3': ('AVGO', '1730168'),
    'mu-fy26q4': ('MU', '723125'),
    'mu-fy26q3': ('MU', '723125'),
    'mu-fy23q2': ('MU', '723125'),
    'mu-fy23q3': ('MU', '723125'),
    'mu-fy23q4': ('MU', '723125'),
    'mu-fy22q1': ('MU', '723125'),
    'mu-fy22q2': ('MU', '723125'),
    'mu-fy22q3': ('MU', '723125'),
    'mu-fy22q4': ('MU', '723125'),
    'mu-fy23q1': ('MU', '723125'),
    'mu-fy24q1': ('MU', '723125'),
    'mu-fy24q2': ('MU', '723125'),
    'mu-fy24q3': ('MU', '723125'),
    'mu-fy24q4': ('MU', '723125'),
    'mu-fy25q1': ('MU', '723125'),
    'mu-fy25q2': ('MU', '723125'),
    'mu-fy25q3': ('MU', '723125'),
    'mu-fy25q4': ('MU', '723125'),
    'mu-fy26q1': ('MU', '723125'),
    'mu-fy26q2': ('MU', '723125'),
}.get(period, ('NVDA', '1045810'))
base = f'https://www.sec.gov/Archives/edgar/data/{cik}/' + accession.replace('-', '')
entry = {'acc': accession, 'filed': filing_date,
         'url': f"{base}/{ticker.lower()}-{filing_date.replace('-', '')}.htm"}
with TemporaryDirectory() as root:
    nd_common.ROOT = root
    nd_filings.archive_earnings_exhibits(ticker, entry)
    manifest = nd_common.jload(nd_common.p('corpus', ticker, 'exhibits', accession + '.json'))
    fiscal_year = period[2:4] if period.startswith('fy') else ('26' if period == 'q4' else '27')
    avgo_exhibits = {
        'avgo-fy25q1': 'avgo-02022025x8kxex99.htm', 'avgo-fy25q2': 'avgo-05042025x8kxex99.htm',
        'avgo-fy26q1': 'avgo-02012026x8kxex99.htm', 'avgo-fy26q2': 'avgo-05032026x8kxex99.htm',
        'avgo-fy26q3': 'avgo-08022026x8kxex99.htm', 'avgo-fy26q4': 'avgo-11012026x8kxex99.htm',
        'avgo-fy25q3': 'avgo-08032025x8kxex99.htm', 'avgo-fy25q4': 'avgo-11022025x8kxex99.htm',
    }
    filename = {'AMD': f'{period[-2:]}20{period[6:8]}991.htm', 'AVGO': avgo_exhibits.get(period),
                'MU': f'a20{period[-4:]}ex991-pressrelease.htm'}.get(
        ticker, f'{period[-2:]}fy{fiscal_year}pr.htm')
    if period == 'amd-fy23q4':
        filename = 'q42023991final.htm'
    release = next(row for row in manifest['exhibits'] if row['url'] == f'{base}/{filename}')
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
    if period == 'fy24q3':
        patterns.update(gaap_eps=(r'GAAP earnings per diluted share for the quarter were \$([0-9.]+),', 1),
                        adjusted_eps=(r'Non-GAAP earnings per diluted share were \$([0-9.]+),', 1))
    if period in ('fy24q3', 'fy24q4', 'fy25q1', 'fy25q2', 'fy25q3', 'fy25q4'):
        metric_line = r'For the quarter, GAAP earnings per diluted share was \$([0-9.]+), .*?Non-GAAP earnings per diluted share was \$([0-9.]+),'
        guidance_line = r'GAAP and non-GAAP gross margins are expected to be [0-9.]+% and ([0-9.]+)%, respectively, plus or minus ([0-9]+) basis points'
        if period != 'fy24q3':
            patterns.update(gaap_eps=(metric_line, 1), adjusted_eps=(metric_line, 2))
        patterns.update(nvda_next_adjusted_gross_margin_guide=(guidance_line, 1),
                        nvda_next_gross_margin_guide_band=(guidance_line, 2))
    if period == 'fy26q1':
        patterns.update(
            nvda_adjusted_gross_margin=(r'GAAP and non-GAAP gross margins were [0-9.]+% and ([0-9.]+)%, respectively', 1),
            nvda_gross_margin_excluding_h20=(r'first quarter non-GAAP gross margin would have been ([0-9.]+)%', 1),
            nvda_h20_charge=(r'NVIDIA incurred a \$([0-9.]+) billion charge in the first quarter of fiscal 2026 associated with H20 excess inventory', 1),
        )
    if period == 'fy26q3':
        equal_eps = (r'GAAP and non-GAAP earnings per diluted share were both \$([0-9]+\.[0-9]+)', 1)
        patterns.update(gaap_eps=equal_eps, adjusted_eps=equal_eps)
    if ticker == 'AMD':
        patterns = {
            'revenue': (r'Third quarter revenue was a record \$([0-9.]+) billion', 1),
            'gaap_eps': (r'net income was \$1\.2 billion and diluted earnings per share was \$([0-9]+\.[0-9]+)', 1),
            'adjusted_eps': (r'net income was \$2 billion and diluted earnings per share was \$([0-9]+\.[0-9]+)', 1),
        }
    if period in ('amd-fy23q4', 'amd-fy24q2', 'amd-fy24q4', 'amd-fy25q1', 'amd-fy25q2'):
        lead, gaap_income, adjusted_income = {
            'amd-fy23q4': ('announced revenue for the fourth quarter of 2023 of', '667 million', '1.2 billion'),
            'amd-fy24q2': ('announced revenue for the second quarter of 2024 of', '265 million', '1.1 billion'),
            'amd-fy24q4': ('Fourth quarter revenue was a record', '482 million', '1.8 billion'),
            'amd-fy25q1': ('First quarter revenue was', '709 million', '1.6 billion'),
            'amd-fy25q2': ('Second quarter revenue was a record', '872 million', '781 million'),
        }[period]
        patterns = {
            'revenue': (rf'{lead} [$]([0-9.]+) billion', 1),
            'gaap_eps': (rf'net income (?:was|of) [$]\s*{re.escape(gaap_income)} and diluted earnings per share (?:was|of) [$]([0-9]+[.][0-9]+)', 1),
            'adjusted_eps': (rf'net income was (?:a record )?[$]{re.escape(adjusted_income)} and diluted earnings per share was [$]([0-9]+[.][0-9]+)', 1),
        }
    if period == 'amd-fy24q1':
        patterns = {
            'revenue': (r'^Net revenue\s+[$]\s*([0-9,]+)\s+[$]\s*[0-9,]+\s+[$]\s*[0-9,]+\s+Cost of sales', 1),
            'gaap_eps': (r'net income of [$]123 million and diluted earnings per share of [$]([0-9.]+)[.]', 1),
            'adjusted_eps': (r'net income was [$]1[.]0 billion and diluted earnings per share was [$]([0-9.]+)[.]', 1),
        }
    if period == 'amd-fy25q4':
        patterns = {
            'revenue': (r'Fourth quarter revenue was a record \$([0-9.]+) billion', 1),
            'gaap_eps': (r'net income was \$1\.5 billion and diluted earnings per share was \$([0-9]+\.[0-9]+)', 1),
            'adjusted_eps': (r'net income was a record \$2\.5 billion and diluted earnings per share was a record \$([0-9]+\.[0-9]+)', 1),
        }
    if period in ('amd-fy26q1', 'amd-fy26q2'):
        gaap_income, adjusted_income = ('1.4', '2.3') if period.endswith('q1') else ('2.3', '2.8')
        patterns = {
            'revenue': (r'^Net revenue [$] ([0-9,]+) [$]', 1),
            'gaap_eps': (rf'net income was [$]{re.escape(gaap_income)} billion and diluted earnings per share was [$]([0-9]+[.][0-9]+)', 1),
            'adjusted_eps': (rf'net income was [$]{re.escape(adjusted_income)} billion and diluted earnings per share was [$]([0-9]+[.][0-9]+)', 1),
        }
    if period == 'amd-fy26q3':
        patterns = {
            'revenue': (r'Third quarter revenue was [$]([0-9.]+) billion', 1),
            'gaap_eps': (r'net income was [$]2[.]4 billion and diluted earnings per share was [$]([0-9]+[.][0-9]+)', 1),
            'adjusted_eps': (r'net income was [$]3[.]5 billion and diluted earnings per share was [$]([0-9]+[.][0-9]+)', 1),
            'amd_next_revenue_guidance': (r'For the fourth quarter of 2026, AMD expects revenue to be approximately [$]([0-9.]+) billion', 1),
        }
    if period == 'amd-fy24q3':
        patterns = {
            'revenue': (r'announced revenue for the third quarter of 2024 of \$([0-9.]+) billion', 1),
            'gaap_eps': (r'net income of \$771 million and diluted earnings per share of \$([0-9]+\.[0-9]+)', 1),
            'adjusted_eps': (r'net income was \$1\.5 billion and diluted earnings per share was \$([0-9]+\.[0-9]+)', 1),
        }
    if ticker == 'AVGO':
        patterns = {
            'revenue': (r'Revenue of \$([0-9,]+) million for the third quarter', 1),
            'gaap_eps': (r'GAAP diluted EPS of \$([0-9]+\.[0-9]+) for the third quarter;', 1),
            'adjusted_eps': (r'Non-GAAP diluted EPS of \$([0-9]+\.[0-9]+) for the third quarter', 1),
            'avgo_ai_revenue': (r'Q3 AI revenue growth accelerated to [0-9]+% year-over-year to \$([0-9]+\.[0-9]+) billion', 1),
            'avgo_ai_revenue_growth': (r'Q3 AI revenue growth accelerated to ([0-9]+)% year-over-year', 1),
            'avgo_next_revenue_guidance': (r'Fourth quarter fiscal year 2025 revenue guidance of approximately \$([0-9]+\.[0-9]+) billion', 1),
        }
        if period in ('avgo-fy26q1', 'avgo-fy26q2'):
            label = 'first' if period.endswith('q1') else 'second'
            patterns = {name: (pattern.replace('third quarter', f'{label} quarter'), group)
                        for name, (pattern, group) in patterns.items() if name in ('gaap_eps', 'adjusted_eps')}
            patterns['revenue'] = (r'^Net revenue [$] ([0-9,]+) [$] [0-9,]+ [+][0-9]+ % [$] [0-9,]+ [$] [0-9,]+ [+][0-9]+ %$', 1)
            if period.endswith('q1'):
                patterns['revenue_guidance'] = (r'Second quarter fiscal year 2026 revenue guidance of approximately [$]([0-9.]+) billion', 1)
        if period in ('avgo-fy26q3', 'avgo-fy26q4'):
            label = 'third' if period.endswith('q3') else 'fourth'
            patterns = {name: (pattern.replace('third quarter', f'{label} quarter'), group)
                        for name, (pattern, group) in patterns.items() if name in ('gaap_eps', 'adjusted_eps')}
            patterns['revenue'] = (r'^(?:Net revenue|Revenue) [$] ([0-9,]+)(?: [$] [0-9,]+){4}$', 1)
            if period.endswith('q3'):
                patterns['revenue_guidance'] = (r'Fourth quarter fiscal year 2026 revenue guidance of approximately [$]([0-9.]+) billion', 1)
            else:
                patterns.update(
                    avgo_ai_revenue=(r'In Q4, AI semiconductor revenue of [$]([0-9.]+) billion increased', 1),
                    avgo_next_ai_revenue=(r'we expect AI semiconductor revenue of [$]([0-9.]+) billion', 1),
                    avgo_next_revenue_guidance=(r'First quarter fiscal year 2027 revenue guidance of approximately [$]([0-9.]+) billion', 1),
                    avgo_next_operating_margin=(r'we expect to maintain our non-GAAP operating margin at ([0-9.]+)%', 1),
                )
        if period in ('avgo-fy25q1', 'avgo-fy25q2'):
            label = 'first' if period.endswith('q1') else 'second'
            patterns = {name: (pattern.replace('third quarter', f'{label} quarter'), group)
                        for name, (pattern, group) in patterns.items() if name in ('revenue', 'gaap_eps', 'adjusted_eps')}
            if period.endswith('q1'):
                patterns['revenue_guidance'] = (r'Second quarter fiscal year 2025 revenue guidance of approximately [$]([0-9.]+) billion', 1)
        if period == 'avgo-fy25q4':
            patterns = {name: (pattern.replace('third quarter', 'fourth quarter'), group)
                        for name, (pattern, group) in patterns.items()
                        if name in ('revenue', 'gaap_eps', 'adjusted_eps')}
            patterns['avgo_ai_semi_growth'] = (r'AI semiconductor revenue increasing ([0-9]+)% year-over-year', 1)
    guidance = None
    prior_observations = {}
    if ticker == 'MU':
        net_result = 'loss' if period in ('mu-fy23q1', 'mu-fy23q2', 'mu-fy23q3', 'mu-fy23q4', 'mu-fy24q1') else 'income'
        year, quarter = period[-4:-2], period[-1]
        prior_acc, prior_filed, prior_period, gaap_income, adjusted_income = {
            '22q1': ('0000723125-21-000060', '2021-09-28', '2021q4', '2.31', '2.47'),
            '22q2': ('0000723125-21-000086', '2021-12-20', '2022q1', '2.26', '2.44'),
            '22q3': ('0000723125-22-000012', '2022-03-29', '2022q2', '2.63', '2.94'),
            '22q4': ('0000723125-22-000034', '2022-06-30', '2022q3', '1.49', '1.62'),
            '23q4': ('0000723125-23-000038', '2023-06-28', '2023q3', '1.43', '1.18'),
            '23q3': ('0000723125-23-000018', '2023-03-28', '2023q2', '1.90', '1.57'),
            '23q2': ('0000723125-22-000070', '2022-12-21', '2023q1', '2.31', '2.08'),
            '23q1': ('0000723125-22-000044', '2022-09-29', '2022q4', '195', '39'),
            '24q1': ('0000723125-23-000051', '2023-09-27', '2023q4', '1.23', '1.05'),
            '24q2': ('0000723125-23-000071', '2023-12-20', '2024q1', '793', '476'),
            '24q3': ('0000723125-24-000004', '2024-03-20', '2024q2', '332', '702'),
            '24q4': ('0000723125-24-000016', '2024-06-26', '2024q3', '887', '1.34'),
            '25q1': ('0000723125-24-000023', '2024-09-25', '2024q4', '1.87', '2.04'),
            '25q2': ('0000723125-24-000046', '2024-12-18', '2025q1', '1.58', '1.78'),
            '25q3': ('0000723125-25-000006', '2025-03-20', '2025q2', '1.89', '2.18'),
            '25q4': ('0000723125-25-000019', '2025-06-25', '2025q3', '3.20', '3.47'),
            '26q1': ('0000723125-25-000024', '2025-09-23', '2025q4', '5.24', '5.48'),
            '26q2': ('0000723125-25-000044', '2025-12-17', '2026q1', '13.79', '14.02'),
            '26q3': ('0000723125-26-000004', '2026-03-18', '2026q2', '28.24', '28.86'),
            '26q4': ('0000723125-26-000013', '2026-06-24', '2026q3', '37.70', '38.40'),
        }[period[-4:]]
        patterns = {
            'revenue': (r'Revenue of \$([0-9]+\.[0-9]+) billion versus \$[0-9]+\.[0-9]+ billion for the prior quarter', 1),
            'gaap_eps': (rf'^.?GAAP net {net_result} of \${re.escape(gaap_income)} (?:million|billion), or \$([0-9]+\.[0-9]+) per diluted share', 1),
            'adjusted_eps': (rf'Non-GAAP net {net_result} of \${re.escape(adjusted_income)} (?:million|billion), or \$([0-9]+\.[0-9]+) per diluted share', 1),
        }
        prior_base = f'https://www.sec.gov/Archives/edgar/data/{cik}/' + prior_acc.replace('-', '')
        prior_filename = f"mu-{prior_filed.replace('-', '')}.htm"
        nd_filings.archive_earnings_exhibits(ticker, {
            'acc': prior_acc, 'filed': prior_filed, 'url': f'{prior_base}/{prior_filename}',
        })
        prior = nd_common.jload(nd_common.p('corpus', ticker, 'exhibits', prior_acc + '.json'))
        exhibit = next(row for row in prior['exhibits'] if row['url'].endswith(f'a{prior_period}ex991-pressrelease.htm'))
        prior_bytes = Path(nd_common.p(exhibit['path'])).read_bytes()
        # Read the column layout from the issuer's original HTML table.
        from bs4 import BeautifulSoup

        html = BeautifulSoup(nd_filings.get(exhibit['url']), 'html.parser')
        guidance_rows = []
        revenue_rows = []
        for table in html.find_all('table'):
            if f'FQ{quarter}-{year}' not in table.get_text(' ', strip=True):
                continue
            rows = [[cell.get_text(' ', strip=True) for cell in tr.find_all(['td', 'th'], recursive=False)]
                    for tr in table.find_all('tr')]
            if not any('Non-GAAP' in ' '.join(cells) and 'Outlook' in ' '.join(cells) for cells in rows):
                continue
            for cells in rows:
                if period == 'mu-fy26q4' and cells and cells[0] == 'Revenue':
                    amounts = [cell for cell in cells[1:] if cell]
                    if len(amounts) == 2:
                        revenue_rows.append(' '.join(amounts))
                if not any(cell.startswith(('Diluted earnings per share', 'Diluted earnings (loss) per share')) for cell in cells):
                    continue
                amounts = re.findall(r'(\()?\s*\$\s*([0-9]+\.[0-9]+)', ' '.join(cells))
                if len(amounts) == 4:
                    negative, midpoint = amounts[2]
                    guidance_rows.append((('-' if negative else '') + midpoint, ' '.join(cells)))
        [(value, guidance_row)] = guidance_rows
        line, row = next((number, row) for number, row in enumerate(prior_bytes.decode('utf-8').splitlines(), 1)
                         if re.search(r'\$\s*' + re.escape(value.lstrip('-')), row))
        guidance = {'url': exhibit['url'], 'value': value, 'line': line,
                    'accepted_at': acceptance(prior), 'sec_index_url': prior['index_url'],
                    'sec_index_sha256': prior['index_sha256'],
                    'body_sha256': exhibit['sha256'], 'matched_evidence_sha256': nd_common.sha(guidance_row),
                    'line_sha256': nd_common.sha(row)}
        if period == 'mu-fy26q4':
            [revenue_row] = revenue_rows
            pattern = r'\$\s*([0-9]+\.[0-9]+) billion\s*±\s*\$\s*([0-9]+\.[0-9]+) billion'
            [(midpoint, width), non_gaap] = re.findall(pattern, revenue_row)
            if non_gaap != (midpoint, width):
                raise ValueError("Expected matching GAAP and non-GAAP revenue guidance")
            [(number, normalized)] = [(number, row) for number, row in enumerate(prior_bytes.decode('utf-8').splitlines(), 1)
                                     if re.fullmatch(pattern + ' ' + pattern, row)]
            prior_observations = {
                name: {'value': value, 'line': number, 'line_sha256': nd_common.sha(normalized),
                       'url': exhibit['url'], 'accepted_at': acceptance(prior), 'body_sha256': exhibit['sha256']}
                for name, value in (('revenue_guidance', midpoint),
                                    ('guidance_band_pct', str(100 * Decimal(width) / Decimal(midpoint))))
            }
    if period in ('fy24q3', 'fy25q1', 'fy25q2', 'q2'):
        outlook = r'Revenue is expected to be \$([0-9]+\.[0-9]+) billion, plus or minus ([0-9]+(?:\.[0-9]+)?)%'
        patterns.update(revenue_guidance=(outlook, 1), guidance_band_pct=(outlook, 2))
    if period in ('amd-fy25q4', 'amd-fy26q1'):
        following = 'first' if period == 'amd-fy25q4' else 'second'
        outlook = (rf'For the {following} quarter of 2026, AMD expects revenue to be approximately '
                   r'[$]([0-9.]+) billion, plus or minus [$]([0-9.]+) million')
        patterns.update(revenue_guidance=(outlook, 1), guidance_band_pct=(outlook, 2))
    if period == 'q3':
        margin = r'GAAP and non-GAAP gross margins are expected to be between ([0-9]+\.[0-9]+)% and ([0-9]+\.[0-9]+)%'
        patterns.update(gross_margin_q4_low=(margin, 1), gross_margin_q4_high=(margin, 2))
    if period == 'amd-fy24q4':
        patterns['amd_fy24_instinct_accelerator_revenue_lower_bound'] = (r'delivered more than [$]([0-9.]+) billion of AMD Instinct accelerator revenue', 1)
    if period == 'mu-fy26q4':
        patterns['net_capital_expenditures'] = (
            r'Investments in capital expenditures, net\s*(?:\(2\))?\s*were \$\s*([0-9.]+) billion for the fourth quarter', 1,
        )
    if period == 'amd-fy26q3':
        patterns['amd_helios_initial_workload_customers'] = (
            r'([A-Za-z, ]+) are running models and workloads on the first AMD Helios', 1,
        )
    observations = dict(prior_observations)
    for name, (pattern, group) in patterns.items():
        matches = [(number, match.group(group), nd_common.sha(line))
                   for number, line in enumerate(text.decode('utf-8').splitlines(), start=1)
                   for match in re.finditer(pattern, line)]
        if period == 'amd-fy24q1' and name == 'revenue':
            normalized = text.decode('utf-8')
            matches = []
            for match in re.finditer(pattern, normalized, flags=re.MULTILINE):
                offset = match.start(1)
                number = normalized.count('\n', 0, offset) + 1
                line = normalized.splitlines()[number - 1]
                matches.append((number, match.group(group), nd_common.sha(line)))
        if len(matches) != 1:
            raise ValueError(f'{name}: expected one matching line in the SEC exhibit, got {len(matches)}')
        number, value, line_hash = matches[0]
        if (ticker == 'AVGO' or period in ('amd-fy24q1', 'amd-fy26q1', 'amd-fy26q2')) and name == 'revenue':
            value = str(Decimal(value.replace(',', '')) / 1000)
        if period in ('mu-fy23q1', 'mu-fy23q2', 'mu-fy23q3', 'mu-fy23q4', 'mu-fy24q1') and name in ('gaap_eps', 'adjusted_eps'):
            value = '-' + value
        if period in ('amd-fy25q4', 'amd-fy26q1') and name == 'guidance_band_pct':
            value = str(Decimal(value) / 10 / Decimal(observations['revenue_guidance']['value']))
        if name == 'amd_helios_initial_workload_customers':
            names = re.split(r',\s+|\s+and\s+', value.strip())
            if any(not name for name in names) or len(set(names)) != len(names):
                raise ValueError("Expected distinct named Helios customers")
            value = str(len(names))
        observations[name] = {'value': value, 'line': number, 'line_sha256': line_hash}
        if period in ('amd-fy25q4', 'amd-fy26q1') and name in ('revenue_guidance', 'guidance_band_pct'):
            observations[name]['accepted_at'] = acceptance(manifest)
    if period == 'amd-fy24q4':
        observations['amd_fy24_instinct_accelerator_revenue_lower_bound'].update(
            basis='issuer-instinct-accelerator-revenue-lower-bound', value_relation='greater_than',
        )
    if period == 'avgo-fy26q4':
        observations['avgo_next_operating_margin']['basis'] = 'issuer-adjusted-operating-margin'
    if period == 'mu-fy26q4':
        lines = text.decode('utf-8').splitlines()
        start = lines.index('Business Outlook')
        end = lines.index('Product Highlights', start)
        band = r'\$\s*([0-9]+\.[0-9]+)\s*±\s*\$\s*([0-9]+\.[0-9]+)'
        outlook = '\n'.join(lines[start:end])
        [match] = re.finditer(r'Diluted earnings per share\s+' + band + r'\s+' + band, outlook)
        number = start + outlook.count('\n', 0, match.start()) + 1
        midpoint, width = map(Decimal, match.groups()[2:])
        observations['next_quarter_adjusted_eps_guidance_low'] = {
            'value': str(midpoint - width), 'line': number, 'line_sha256': nd_common.sha(lines[number - 1]),
            'basis': 'issuer-adjusted-diluted',
        }
    observations['gaap_eps']['basis'] = 'gaap-diluted'
    observations['adjusted_eps']['basis'] = 'issuer-adjusted-diluted'
    if period == 'fy26q1':
        observations['nvda_adjusted_gross_margin']['basis'] = 'issuer-adjusted-gross-margin'
        observations['nvda_gross_margin_excluding_h20']['basis'] = 'issuer-adjusted-gross-margin-excluding-h20-charge'
    if period in ('fy24q3', 'fy24q4', 'fy25q1', 'fy25q2', 'fy25q3'):
        observations['nvda_next_adjusted_gross_margin_guide']['basis'] = 'issuer-adjusted-gross-margin'
    if period == 'fy25q4':
        commentary = next(row for row in manifest['exhibits'] if row['url'] == f'{base}/q4fy25cfocommentary.htm')
        cfo_text = Path(nd_common.p(commentary['path'])).read_bytes()
        assert commentary['type'] == 'EX-99.2' and commentary['sha256'] == nd_common.sha(cfo_text)
        patterns = {
            'nvda_blackwell_revenue': (r'We delivered \$([0-9.]+) billion of Blackwell architecture revenue in the fourth quarter', 1),
            'nvda_adjusted_gross_margin': (r'^Gross margin 73\.5\s*% 75\.0\s*% 76\.7\s*%', 0),
        }
        for name, (pattern, group) in patterns.items():
            [(number, line, match)] = [(number, line, match)
                                     for number, line in enumerate(cfo_text.decode('utf-8').splitlines(), 1)
                                     if (match := re.search(pattern, line))]
            evidence = {'line': number, 'line_sha256': nd_common.sha(line), 'url': commentary['url'],
                        'document_sha256': commentary['sha256']}
            if name == 'nvda_adjusted_gross_margin':
                values = re.findall(r'([0-9.]+)\s*%', match.group())
                observations[name] = dict(evidence, value=values[0], basis='issuer-adjusted-gross-margin')
                observations['nvda_prior_adjusted_gross_margin_recap'] = dict(evidence, value=values[1], basis='issuer-adjusted-gross-margin')
            else:
                observations[name] = dict(evidence, value=match.group(group))
        observations['nvda_next_adjusted_gross_margin_guide']['basis'] = 'issuer-adjusted-gross-margin'
    if ticker == 'NVDA' and fiscal_year == '27':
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
    assert check == {'verified': len(manifest['exhibits']) + (len(prior['exhibits']) if guidance else 0), 'errors': []}
    def unexpected_request(url):
        raise RuntimeError('Archive retry unexpectedly fetched an already committed exhibit')
    nd_filings.get = unexpected_request
    nd_filings.archive_earnings_exhibits(ticker, entry)
    extra = {}
    if period == 'fy25q2':
        split = (r'On ([A-Za-z]+ [0-9]+, [0-9]{4}), NVIDIA completed a (ten)-for-one forward stock split\. '
                 r'All share and per-share amounts presented have been retroactively adjusted to reflect the stock split\.')
        [(number, line, match)] = [(number, line, match)
                                  for number, line in enumerate(text.decode('utf-8').splitlines(), 1)
                                  if (match := re.fullmatch(split, line))]
        effective = datetime.strptime(match.group(1), '%B %d, %Y').date().isoformat()
        extra["stock_split"] = {"effective_date": effective, "new_shares_per_old_share": 10,
                                "post_split_figures_retroactively_adjusted": True,
                                "line": number, "line_sha256": nd_common.sha(line)}
    if period == 'mu-fy26q4':
        from revenue_bridge import micron_revenue_bridge
        extra["revenue_bridge"] = micron_revenue_bridge(text)
    print(json.dumps({'accession': accession, 'url': release['url'],
                      'accepted_at': acceptance(manifest), 'sec_index_url': manifest['index_url'],
                      'sec_index_sha256': manifest['index_sha256'],
                      'sha256': release['sha256'], 'lines': release['lines'],
                      'archived_exhibits': len(manifest['exhibits']), 'retry_used_network': False,
                      'observations': observations, 'guidance': guidance, **extra}))
"""


def main():
    disk = archil_io.connect(create=False)
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        for name in ("nd_common.py", "nd_filings.py"):
            archive.write(ROOT / "remote" / name, name)
        archive.write(ROOT / "nightdesk" / "revenue_bridge.py", "revenue_bridge.py")
        archive.writestr("__main__.py", REMOTE_CHECK)
    raw = payload.getvalue()
    key = f"replays/smoke/{hashlib.sha256(raw).hexdigest()}.zip"
    disk.put_object(key, raw, "application/zip")
    env = {"PYTHONPATH": archil_io.PYLIB, "SEC_UA": "NightDesk-hackathon " + os.environ["SEC_CONTACT"]}
    checks = {}
    for period in ("mu-fy22q1", "mu-fy22q2", "mu-fy22q3", "mu-fy22q4", "mu-fy23q1", "mu-fy23q2", "mu-fy23q3", "mu-fy23q4", "mu-fy24q1", "mu-fy24q2", "mu-fy24q3", "mu-fy24q4", "mu-fy25q1", "mu-fy25q2", "mu-fy25q3", "mu-fy25q4", "mu-fy26q1", "mu-fy26q2", "mu-fy26q3", "mu-fy26q4", "avgo-fy25q1", "avgo-fy25q2", "avgo-fy25q3", "avgo-fy25q4", "avgo-fy26q1", "avgo-fy26q2", "avgo-fy26q3", "avgo-fy26q4", "amd-fy23q4", "amd-fy24q1", "amd-fy24q2", "amd-fy24q3", "amd-fy24q4", "amd-fy25q1", "amd-fy25q2", "amd-fy25q3", "amd-fy25q4", "amd-fy26q1", "amd-fy26q2", "amd-fy26q3", "fy24q3", "fy24q4", "fy25q1", "fy25q2", "fy25q3", "fy25q4", "fy26q1", "fy26q2", "fy26q3", "q4", "q1", "q2", "q3"):
        result = disk.exec(f"python3 /mnt/archil/{key} {period}", env=env,
                           stream=True, timeout_seconds=150).wait()
        if result.exit_code:
            raise SystemExit(f"Live SEC exhibit validation failed for {period}: {result.stderr}")
        receipt = json.loads(result.stdout)
        fiscal_year = "26" if period == "q4" else "27"
        case_id = period if period.startswith("fy") else f"fy{fiscal_year}{period}"
        filename = f"{period}.json" if period.startswith(("amd-", "avgo-", "mu-")) else f"nvda-{case_id}.json"
        case_raw = (ROOT / "examples" / filename).read_bytes()
        case = json.loads(case_raw.decode("utf-8-sig"))
        if receipt["url"] != case["sources"]["release"]["url"]:
            raise SystemExit(f"SEC exhibit source disagrees with the curated case for {period}")
        if timestamp(receipt["accepted_at"]) != timestamp(case["sources"]["release"]["available"]):
            raise SystemExit(f"{period}: SEC acceptance {receipt['accepted_at']} differs from the curated release time")
        for name, extracted in receipt["observations"].items():
            expected_case = case
            successor = {"fy24q3": "nvda-fy24q4.json", "fy25q1": "nvda-fy25q2.json", "fy25q2": "nvda-fy25q3.json", "q2": "nvda-fy27q3.json",
                         "amd-fy25q4": "amd-fy26q1.json", "amd-fy26q1": "amd-fy26q2.json",
                         "avgo-fy25q1": "avgo-fy25q2.json", "avgo-fy26q1": "avgo-fy26q2.json",
                         "avgo-fy26q3": "avgo-fy26q4.json"}.get(period)
            if successor and name in ("revenue_guidance", "guidance_band_pct"):
                expected_case = json.loads((ROOT / "examples" / successor).read_bytes())
            expected = expected_case["observations"][name]
            if extracted.get("url", receipt["url"]) != expected_case["sources"][expected["source"]]["url"]:
                raise SystemExit(f"SEC exhibit source disagrees with the curated case for {period} {name}")
            if "accepted_at" in extracted and timestamp(extracted["accepted_at"]) != timestamp(expected_case["sources"][expected["source"]]["available"]):
                raise SystemExit(f"SEC prior exhibit timing disagrees with {period} {name}")
            if (Decimal(extracted["value"]) != Decimal(expected["value"])
                    or extracted.get("basis") != expected.get("basis")
                    or extracted.get("value_relation") != expected.get("value_relation")):
                raise SystemExit(f"SEC exhibit disagrees with the curated case on {period} {name}")
            extracted["unit"] = expected["unit"]
        if bridge := receipt.get("revenue_bridge"):
            prior_case = json.loads((ROOT / "examples" / "mu-fy26q3.json").read_bytes())
            for position, reported in (("current", case), ("prior", prior_case)):
                reported_revenue = Decimal(reported["observations"]["revenue"]["value"])
                consolidated = Decimal(bridge["total"][position]) / 1000
                if consolidated.quantize(Decimal("0.01")) != reported_revenue:
                    raise SystemExit(f"Micron business-unit bridge disagrees with reported {position} revenue")
        receipt["case"] = Path(filename).stem
        receipt["input_sha256"] = hashlib.sha256(case_raw).hexdigest()
        if guidance := receipt["guidance"]:
            reference = case["observations"]["adjusted_eps_reference"]
            source = case["sources"][reference["source"]]
            if (guidance["url"] != source["url"] or Decimal(guidance["value"]) != Decimal(reference["value"])
                    or timestamp(guidance["accepted_at"]) != timestamp(source["available"])):
                raise SystemExit("Micron issuer guidance differs from the curated case")
        checks[period] = receipt
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
