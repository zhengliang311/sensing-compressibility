"""FIRST3 new-binding/tree/reader contracts; synthetic modes only."""
import ast
import copy
import io
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import stage1_v10k_seq20_replacement_tree_scalar_20261103_r1 as worker
import stage1_v10k_postpilot_parent_comparison_20261007 as contract
import stage1_v10k_seq17_replacement_tree_scalar_20261020_r3 as tree


def fixture():
    np = contract.np
    arrays, summaries = {}, {}
    for role in ('first', 'outer_lower', 'inner_lower', 'inner_upper'):
        item = worker.SOURCES[role]
        values = np.linspace(item['eigenvalue_min'], item['eigenvalue_max'], item['count'])
        energy = np.full(item['count'], .125)
        arrays[role] = values, energy
    for role, parts in (('failed_parent', ('inner_lower', 'inner_upper')),
                        ('failed_ancestor', ('outer_lower', 'inner_lower', 'inner_upper')),
                        ('history', ('first', 'outer_lower', 'inner_lower', 'inner_upper'))):
        arrays[role] = tuple(np.concatenate([arrays[part][i] for part in parts]) for i in (0, 1))
    for role, item in worker.SOURCES.items():
        values, energy = arrays[role]
        summaries[role] = dict(worker.binding_definition()['common_identity'], interval=item['interval'],
            status='complete' if item['kind'] == 'accepted' else 'quality_gate_failed',
            n_eigenpairs=len(values), eigenvalue_min=float(values[0]), eigenvalue_max=float(values[-1]),
            relative_residual_max=item.get('relative_residual_max', 2e-7), max_relative_residual_allowed=1e-7,
            modal_energy_sum=float(energy.sum()), parseval_total_energy=contract.PARSEVAL_TOTAL)
    return {key: value for key, value in arrays.items() if key != 'first'}, summaries


class FirstContracts(unittest.TestCase):
    def test_first1_exact_new_binding_and_compute_input_limits(self):
        binding = json.loads((ROOT / 'configs' / (worker.NAME + '.json')).read_text(encoding='utf-8'))
        worker.validate_binding(binding, contract)
        self.assertEqual(binding, worker.binding_definition())
        self.assertEqual(len(binding['files']), 13)
        self.assertNotIn('first_npz', binding['files'])
        self.assertEqual(binding['execution']['allowed_nodes'], list(worker.NODES))
        self.assertEqual((binding['execution']['cpu_cores'], binding['execution']['ram_mib'],
                          binding['execution']['timeout_seconds'], binding['execution']['max_auto_retry']), (1, 1024, 300, 0))
        self.assertFalse(binding['execution']['result_sync'])
        self.assertTrue(all(v['max_bytes'] == (65536 if k.endswith('_json') else 262144)
                            for k, v in binding['files'].items()))
        bad = copy.deepcopy(binding); bad['rules']['modal_atol'] = 2e-6
        with self.assertRaises(ValueError): worker.validate_binding(bad, contract)
        bad = copy.deepcopy(binding); bad['files']['inner_upper_npz']['path'] = bad['files']['inner_lower_npz']['path']
        with self.assertRaises(ValueError): worker.validate_binding(bad, contract)
        ast.parse(Path(worker.__file__).read_text(encoding='utf-8'), feature_version=(3, 10))

    def test_first2_three_new_matches_and_unique_leaf_energy(self):
        arrays, summaries = fixture()
        result = worker.compare_tree(arrays, summaries, original=contract, tree=tree)
        self.assertTrue(result['comparison_passed'])
        self.assertEqual(result['new_per_mode_comparisons'], 3)
        self.assertEqual(len(result['new_relations']), 3)
        self.assertEqual(result['unique_leaf_count_sum'], 381)
        self.assertEqual(result['unique_leaf_modal_energy_sum'], 381 * .125)
        self.assertEqual([x['task_id'] for x in result['unique_active_leaves']], ['t18093', 't23150', 't26107', 't26965'])
        self.assertFalse(result['settled_per_mode_comparisons_recomputed'])
        self.assertFalse(result['failed_parent_ancestor_or_historical_energy_included'])
        self.assertFalse(result['independent_completeness_witness'])
        self.assertFalse(result['parent_or_full_stage1_or_global_energy_promoted'])
        for key in ('inner_upper', 'failed_ancestor', 'history'):
            bad = copy.deepcopy(arrays); bad[key][1][-1] += 1.1e-6
            self.assertFalse(worker.compare_tree(bad, summaries, original=contract, tree=tree)['comparison_passed'])
        bad = copy.deepcopy(arrays); bad['inner_upper'][0][0] = 1.0109375 + 1e-10
        result = worker.compare_tree(bad, summaries, original=contract, tree=tree)
        self.assertFalse(result['actual_accepted_leaf_joins']['inner']['passed'])

    def test_first3_reader_uses_only_thirteen_fixed_scalar_inputs(self):
        binding = worker.binding_definition(); arrays, summaries = fixture(); payloads = {}
        for role in worker.SOURCES:
            payloads[binding['files'][role + '_json']['path']] = json.dumps(summaries[role]).encode()
            if role != 'first':
                stream = io.BytesIO()
                contract.np.savez(stream, eigenvalues=arrays[role][0], modal_energy=arrays[role][1])
                payloads[binding['files'][role + '_npz']['path']] = stream.getvalue()
        seen = []
        def read(record):
            seen.append(record['path']); body = payloads[record['path']]
            self.assertLessEqual(len(body), record['max_bytes']); return body
        loaded, retained = worker.read_sources(binding, original=contract, tree=tree, read=read)
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(set(seen), set(payloads))
        self.assertNotIn('first', loaded)
        self.assertEqual(retained['first']['n_eigenpairs'], 191)
        self.assertTrue(worker.compare_tree(loaded, retained, original=contract, tree=tree)['comparison_passed'])


if __name__ == '__main__': unittest.main()
