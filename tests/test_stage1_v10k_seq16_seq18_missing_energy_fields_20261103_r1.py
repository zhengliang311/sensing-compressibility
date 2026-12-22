"""FIRST3 for new field links and mechanical parent ledgers, synthetic JSON only."""
import ast
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import stage1_v10k_seq16_seq18_missing_energy_fields_20261103_r1 as worker


def fixture():
    return {task: dict(worker.COMMON, interval=item['interval'], modal_energy_sum=float(index + 1),
        parseval_total_energy=worker.TOTAL, status='not_revalidated', relative_residual_max='not_consumed',
        n_eigenpairs='not_consumed') for index, (task, item) in enumerate(worker.NEW_FIELDS.items())}


class FirstNewEnergyFields(unittest.TestCase):
    def test_first_fixed_five_sources_and_previous_four_references(self):
        binding = json.loads((ROOT / 'configs' / (worker.NAME + '.json')).read_text(encoding='utf-8'))
        self.assertEqual(binding, worker.binding_definition())
        self.assertEqual(set(worker.source_inputs()), {'19391', 't23094', 't23168', 't18549', 't23092'})
        self.assertEqual(set(worker.EXISTING), {'t0264', 't8405', 't10575', 't21122'})
        self.assertTrue(all(row['path'].startswith('/home/') and row['path'].endswith('.json')
            and '\\' not in row['path'] and row['max_bytes'] == 65536 for row in worker.source_inputs().values()))
        self.assertEqual((binding['execution']['cpu_cores'], binding['execution']['ram_mib'],
            binding['execution']['timeout_seconds'], binding['execution']['max_auto_retry']), (1, 1024, 300, 0))
        self.assertFalse(binding['execution']['result_sync'])
        ast.parse(Path(worker.__file__).read_text(encoding='utf-8'), feature_version=(3, 10))

    def test_first_bounded_reader_consumes_each_new_field_source_once(self):
        original = fixture(); paths = {row['path']: task for task, row in worker.source_inputs().items()}; seen = []
        def read(row):
            seen.append(row['path']); return json.dumps(original[paths[row['path']]]).encode()
        rows = worker.read_fields(read)
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(set(seen), set(paths))
        self.assertEqual([row['modal_energy_sum'] for row in rows], [1., 2., 3., 4., 5.])
        self.assertTrue(all(row['new_fields_consumed'] == ['modal_energy_sum', 'parseval_total_energy'] for row in rows))
        with self.assertRaisesRegex(RuntimeError, 'bounded'):
            worker.read_fields(lambda row: b' ' * 65537)
        wrong = fixture(); wrong['19391']['parseval_total_energy'] += 1.
        with self.assertRaisesRegex(ValueError, 'denominator'): worker.extract_new_fields(wrong)
        wrong = fixture(); wrong['t23092']['interval'] = [0.96875, 0.975]
        with self.assertRaisesRegex(ValueError, 'identity'): worker.extract_new_fields(wrong)

    def test_first_unique_parent_ledger_not_global_spectrum_or_new_acceptance(self):
        rows = worker.extract_new_fields(fixture()); ledger = worker.aggregate_unique_leaves(rows)
        self.assertEqual(ledger['unique_active_leaf_count'], 9)
        self.assertEqual(ledger['parents']['seq16']['modal_energy_sum'], 6.)
        expected = 9. + sum(row['modal_energy_sum'] for row in worker.EXISTING.values())
        self.assertAlmostEqual(ledger['parents']['seq18']['modal_energy_sum'], expected)
        self.assertEqual([ledger['parents'][key]['unique_leaf_count'] for key in ('seq16', 'seq18')], [3, 6])
        self.assertTrue(all(row['intervals_tile_parent_once'] for row in ledger['parents'].values()))
        self.assertTrue(all(not row['failed_parent_or_subtree_energy_included'] for row in ledger['parents'].values()))
        self.assertFalse(ledger['new_spectral_complete_count_modal_comparison_or_residual_validation'])
        self.assertFalse(ledger['full_spectrum_or_global_energy_or_static_stage1a_promoted'])
        with self.assertRaisesRegex(ValueError, 'duplicate'): worker.aggregate_unique_leaves(rows[:-1] + [rows[0]])
        with self.assertRaisesRegex(ValueError, 'missing'): worker.aggregate_unique_leaves(rows[:-1])
        wrong = copy.deepcopy(rows); wrong[1]['interval'] = [.8125, .82]
        with self.assertRaisesRegex(ValueError, 'join'): worker.aggregate_unique_leaves(wrong)


if __name__ == '__main__': unittest.main()
