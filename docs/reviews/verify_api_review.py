"""Read-only evidence checks for the Questly contract review."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import re

root = Path(__file__).resolve().parents[2]
contract = root / 'docs/QUESTLY-API-CONTRACT-2026-001.md'
text = contract.read_text()
endpoint_ids = re.findall(r'^### .*\b(E-\d+) —', text, re.M)
fr_ids = re.findall(r'^\| (FR-\d+) \|', text, re.M)
print(json.dumps({
    'contract_sha256': hashlib.sha256(contract.read_bytes()).hexdigest(),
    'unchanged_from_review_start': hashlib.sha256(contract.read_bytes()).hexdigest() == '04ca186c073d2b31fe00f6eb7027803638f03f52a00fda3f291e5ed0a67f5a51',
    'endpoint_count': len(endpoint_ids),
    'unique_endpoint_count': len(set(endpoint_ids)),
    'endpoint_sequence_complete': set(endpoint_ids) == {f'E-{i:02}' for i in range(1, 62)},
    'unique_fr_rows': len(set(fr_ids)),
    'sequence_source_count': len(list((root / 'diagram/sequence-diagram').glob('SD-*.puml'))),
    'ledger_counterexample_after_topup_and_hold': {
        'topup': 60000, 'hold': 50000,
        'credits_minus_debits': 60000 - 50000,
        'available_plus_held': (60000 - 50000) + 50000,
        'claimed_invariant_holds': 60000 - 50000 == (60000 - 50000) + 50000,
    },
    'trust_score_example_using_contract_formula': round(4.70 * 0.6 + 94.00 * 0.4, 2),
    'maximum_trust_score_using_contract_formula': 5 * 0.6 + 100 * 0.4,
}, indent=2))
report = root / 'docs/reviews/QUESTLY-API-CONTRACT-2026-001-review.md'
if report.exists():
    report_text = report.read_text()
    findings = re.findall(r'^### (R-\d+) — (Critical|Major|Minor|Observation):', report_text, re.M)
    print(json.dumps({'report_path': str(report), 'report_exists': True,
                      'report_bytes': report.stat().st_size,
                      'findings': len(findings),
                      'unique_findings': len({item[0] for item in findings}),
                      'severity_counts': dict(Counter(item[1] for item in findings))}, indent=2))
