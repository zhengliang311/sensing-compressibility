"""FIRST3 contracts for this new source binding, midpoint math and one-shot entry."""
import ast
from contextlib import redirect_stdout
import copy
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import prepare_submit_stage1_v10k_seq20_midpoint2_once_20261102_r1 as entry
import stage1_v10k_seq20_midpoint2_20261102_r1 as worker
import stage1_v10k_postpilot_parent_comparison_20261007 as contract
import stage1_v10k_seq17_replacement_tree_scalar_20261020_r3 as tree


class FirstContracts(unittest.TestCase):
    def test_first1_actual_sources_and_original_boundaries(self):
        config = entry.definition()
        self.assertEqual(config['files'], worker.source_files())
        self.assertEqual(config['accepted_lower']['observed_count'], 46)
        self.assertEqual(config['failed_parent']['observed_diagnostic_count'], 95)
        self.assertIsNone(config['upper_expected_count'])
        self.assertFalse(config['upper_solve_included'])
        for key, value in (('split', 1.009375), ('numerical_rules', dict(worker.RULES, modal_atol=2e-6))):
            bad = copy.deepcopy(config); bad[key] = value
            with self.assertRaises(ValueError): worker.validate_binding(bad, contract)
        for module in (entry, worker):
            ast.parse(Path(module.__file__).read_text(encoding='utf-8'), feature_version=(3, 10))
        item = entry.task(['node002'])
        self.assertEqual(item['allowed_nodes'], ['node002'])
        self.assertEqual(item['argv'].count('--allowed-node'), 1)
        with self.assertRaises(RuntimeError): entry.task(['node002', 'node003'])
        self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']), (1, 1024, 0, False))
        self.assertIn('--write', item['command']); self.assertNotIn('--upper', item['command'])
        self.assertEqual(entry.source_inputs(config)['tree']['existing_observed_size'], 18217)

    def test_first2_real_right_neighbor_and_original_comparison_rules(self):
        np = contract.np
        lower_values = np.array([1.0096, 1.0108]); energy = np.array([.25, .5])
        parent_values = np.array([1.0096, 1.0108, 1.0111, 1.012])
        parent_energy = np.array([.25, .5, .75, 1.])
        arrays = dict(lower=(lower_values, energy), parent=(parent_values, parent_energy))
        summaries = dict(parent=dict(relative_residual_max=worker.PARENT['maximum_relative_residual']))
        result = worker.compare_midpoint(arrays, summaries, original=contract, tree=tree)
        self.assertTrue(result['comparison_passed'])
        self.assertEqual(result['midpoint']['failed_parent_right_neighbor'], 1.0111)
        self.assertNotEqual(result['midpoint']['failed_parent_right_neighbor'], float(lower_values[-1]))
        self.assertIsNone(result['upper_expected_count']); self.assertFalse(result['failed_parent_accepted'])
        self.assertFalse(result['diagnostic_partition']['independent_completeness_witness'])
        bad_energy = parent_energy.copy(); bad_energy[1] += 1.1e-6
        bad = dict(arrays, parent=(parent_values, bad_energy))
        self.assertFalse(worker.compare_midpoint(bad, summaries, original=contract, tree=tree)['comparison_passed'])
        near = parent_values.copy(); near[2] = worker.SPLIT + 1e-10
        bad = dict(arrays, parent=(near, parent_energy))
        self.assertFalse(worker.compare_midpoint(bad, summaries, original=contract, tree=tree)['midpoint']['geometry_passed'])
        missing = dict(arrays, parent=(parent_values[:2], parent_energy[:2]))
        result = worker.compare_midpoint(missing, summaries, original=contract, tree=tree)
        self.assertFalse(result['comparison_passed']); self.assertIsNone(result['midpoint']['failed_parent_right_neighbor'])

    def test_first3_result_retained_then_failed_request_stops_and_cleanup(self):
        events = []
        failed = SimpleNamespace(returncode=2, stdout='not JSON', stderr='worker request failed')
        with patch.object(entry, 'save', side_effect=lambda label, value: events.append((label, value))), patch.object(entry.json, 'loads') as parse:
            with self.assertRaises(RuntimeError): entry.retain('sample', failed, 'GPU2')
            parse.assert_not_called()
        self.assertEqual(events[0][1]['stdout'], failed.stdout)
        config = json.loads(entry.CONFIG.read_text(encoding='utf-8'))
        session = SimpleNamespace(selected_gateway='GPU2', login=lambda *a, **k: failed)
        # Magic context methods live on the type, not the instance.
        class Session:
            def __enter__(self): return session
            def __exit__(self, *args): return False
        with patch.object(entry, 'definition', return_value=config), patch.object(entry, 'require_unattempted', return_value=[]), \
                patch.object(entry, 'save'), patch.object(entry.access, 'KeyObservationSession', return_value=Session()), \
                patch.object(entry.subprocess, 'run') as submit:
            with self.assertRaises(RuntimeError): entry.prepare('node002')
            submit.assert_not_called()
        with patch.dict(os.environ, {name: 'temporary-test' for name in entry.access.PASSWORD_ENVIRONMENTS}), \
                patch.object(entry, 'prepare', side_effect=RuntimeError('held')), patch.object(entry, 'save'), redirect_stdout(io.StringIO()):
            self.assertEqual(entry.main(['prepare', '--node', 'node002']), 2)
            self.assertTrue(all(name not in os.environ for name in entry.access.PASSWORD_ENVIRONMENTS))


if __name__ == '__main__': unittest.main()
