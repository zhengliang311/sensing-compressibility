"""New synthetic binding contracts; no production arrays or old math tests."""
import copy
import csv
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import stage2_epa_joint792_inference_20261205_r1 as w


def fixture():
    ledger, lookup = [], {}
    normal = {n: np.empty((365, 88), dtype=np.float64) for n in w.ARRAY_NAMES[:3]}
    normal['day_start_us'] = w.DAY.copy()
    for case in w.CASES:
        for k in w.BUDGETS[case]:
            for method in w.METHODS:
                for vi, view in enumerate(w.VIEWS):
                    col = len(ledger); lookup[(case, k, method, view)] = col
                    ledger.append([case, method, k, view, 'available', col])
                    count = np.full(365, w.TOTALS[case][vi] // 365, dtype=np.int64)
                    count[:w.TOTALS[case][vi] % 365] += 1
                    normal['valid_count'][:, col] = count
                    normal['model_sse'][:, col] = col + 1.0
                    normal['matched_reference_sse'][:, col] = 2 * (col + 1.0)
    faults = {}
    for ci, case in enumerate(w.CASES):
        columns = []; values = {n: np.empty((365, 352), dtype=np.float64) for n in w.ARRAY_NAMES[:3]}
        values['day_start_us'] = w.DAY.copy()
        for k in w.BUDGETS[case]:
            for method in w.METHODS:
                for family, percent in w.CONDITIONS[1:]:
                    for view in w.VIEWS:
                        col = len(columns); nc = lookup[(case, k, method, view)]; failed = (k * percent + 99) // 100
                        columns.append(dict(column=col, original_budget=k, method=method, family=family,
                            nominal_percent=percent, failed_count=failed, realized_fraction=failed/k,
                            nominal_replicates=99 if family == 'random' else 1, view=view, normal_daily_column=nc))
                        values['model_sse'][:, col] = 1000 + ci * 10000 + col
                        values['matched_reference_sse'][:, col] = 2000 + ci * 10000 + col
                        values['valid_count'][:, col] = normal['valid_count'][:, nc]
        faults[case] = dict(columns=columns, arrays=values)
    return ledger, normal, faults


class Joint792Contracts(unittest.TestCase):
    def test_exact_new_configuration_and_unbound_l2_rejected(self):
        declared = json.loads((ROOT / 'configs' / (w.NAME + '.json')).read_text(encoding='utf-8'))
        self.assertEqual(declared, w.definition())
        record = dict(schema=w.NAME + '_inputs', inputs={role: dict(source_directory=path,
            task_id={'normal': 't30919', 'l1_fault': 't39084', 'l2_fault': None}[role],
            acceptance_record='logs/synthetic_accepted.json') for role, path in declared['inputs'].items()})
        with self.assertRaisesRegex(ValueError, 'actual accepted source'):
            w.accepted_binding(record)

    def test_explicit_column_mapping_normal_once_and_nominal_aliases(self):
        ledger, normal, faults = fixture()
        # A supported publication layout need not share the final family order.
        for obj in faults.values():
            for name in w.ARRAY_NAMES[:3]:
                obj['arrays'][name] = obj['arrays'][name][:, ::-1].copy()
            for row in obj['columns']:
                row['column'] = 351 - row['column']
            obj['columns'].reverse()
        columns, arrays = w.assemble(list(reversed(ledger)), normal, faults)
        self.assertEqual(arrays['model_sse'].shape, (365, 792))
        self.assertEqual(sum(c['family'] == 'normal' for c in columns), 88)
        for c in columns:
            source = normal if c['family'] == 'normal' else faults[c['case']]['arrays']
            np.testing.assert_array_equal(arrays['model_sse'][:, c['coordinate']], source['model_sse'][:, c['source_daily_column']])
        same_count = [c for c in columns if (c['case'], c['original_budget'], c['method'], c['view'], c['family']) ==
            (w.CASES[0], 2, 'sample_lmmse', 'all_network', 'random')]
        self.assertEqual([c['nominal_percent'] for c in same_count], [5, 10, 20, 30])
        self.assertIsNone(same_count[0]['same_count_condition_alias_of'])
        self.assertTrue(all(c['same_count_condition_alias_of'] == same_count[0]['coordinate'] for c in same_count[1:]))

    def test_missing_or_duplicate_fault_coordinate_rejected(self):
        ledger, normal, faults = fixture()
        faults[w.CASES[1]]['columns'][-1] = copy.deepcopy(faults[w.CASES[1]]['columns'][0])
        with self.assertRaisesRegex(ValueError, 'fault coordinate mapping'):
            w.assemble(ledger, normal, faults)

    def test_calendar_count_and_normal_reference_mismatch_rejected(self):
        for mutation, expected in [('calendar', 'calendar'), ('count', 'daily counts'), ('reference', 'normal/realized')]:
            with self.subTest(mutation=mutation):
                ledger, normal, faults = fixture(); obj = faults[w.CASES[0]]
                if mutation == 'calendar':
                    obj['arrays']['day_start_us'][0] += 86400000000
                elif mutation == 'count':
                    obj['arrays']['valid_count'][0, 0] += 1
                else:
                    obj['columns'][0]['normal_daily_column'] += 1
                with self.assertRaisesRegex(ValueError, expected):
                    w.assemble(ledger, normal, faults)

    def test_new_adapter_one_joint_call_preserves_adverse_and_undefined(self):
        columns, arrays = w.assemble(*fixture()); calls = []
        ids = np.arange(9999, dtype=np.int64)
        estimates = np.broadcast_to(np.zeros((1, 792)), (9999, 792))
        def paired(model, reference, count, owned_ids):
            self.assertIs(model, arrays['model_sse']); self.assertIs(reference, arrays['matched_reference_sse'])
            self.assertIs(count, arrays['valid_count']); self.assertEqual(list(owned_ids), list(range(9999)))
            calls.append('paired'); return ids, estimates
        def summarize(model, reference, count, shards):
            self.assertEqual(len(shards), 1); self.assertIs(shards[0][0], ids); self.assertIs(shards[0][1], estimates)
            calls.append('summarize')
            rows = [dict(observed_gain=1.0, skill=0.2, bootstrap_sd=0.1, simultaneous_lower=0.12345678901234567,
                positive_gain=True, undefined_reason=None) for _ in range(792)]
            rows[0].update(observed_gain=-2.0, simultaneous_lower=-3.5, positive_gain=False)
            rows[1].update(bootstrap_sd=None, simultaneous_lower=None, positive_gain=False, undefined_reason='zero_or_nonfinite_bootstrap_sd')
            return dict(coordinates=rows, critical_value=2.0, eligible_defined_coordinates=791)
        core = SimpleNamespace(REPLICATES=9999, SEED=20261109, QUARTER_DAYS=(90,91,92,92), BLOCK_DAYS=(28,21,21,35),
            paired_estimates=paired, summarize=summarize)
        _, _, _, rows = w.infer(columns, arrays, core)
        self.assertEqual(calls, ['paired', 'summarize']); self.assertEqual(rows[0]['observed_gain'], -2.0)
        self.assertIsNone(rows[1]['simultaneous_lower'])
        for case in w.CASES:
            body = w.csv_bytes(rows, case); self.assertLessEqual(len(body), 65536)
            parsed = list(csv.DictReader(io.StringIO(body.decode())))
            self.assertEqual(len(parsed), 396)
            self.assertEqual(parsed[2]['simultaneous_lower'], str(0.12345678901234567))


if __name__ == '__main__':
    unittest.main()
