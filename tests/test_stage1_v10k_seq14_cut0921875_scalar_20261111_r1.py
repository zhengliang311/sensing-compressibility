"""FIRST3 only: fixed input binding, cut-role geometry, failed admission stop."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import stage1_v10k_seq14_cut0921875_scalar_20261111_r1 as worker
import prepare_submit_stage1_v10k_seq14_cut0921875_scalar_once_20261111_r1 as control


class FixedNewCutTests(unittest.TestCase):
    def test_fixed_binding_original_failed_metadata_and_install_wire(self):
        binding = json.loads((ROOT / control.CONFIG).read_text(encoding='utf-8'))
        self.assertEqual(binding, worker.binding_definition())
        capture = json.loads((ROOT / 'logs/stage1_v10k_seq14_t30639_terminal_status_20261107_r1.capture.json').read_text(encoding='utf-8'))
        original_stdout = capture['tails']['solver.stdout.log']['tail']
        metadata = json.loads(original_stdout[original_stdout.index('\n{\n') + 1:])
        self.assertEqual({k: metadata[k] for k in worker.EXPECTED_METADATA}, worker.EXPECTED_METADATA)
        self.assertEqual(set(worker.source_inputs()), {'parent_json', 'parent_npz', 'runtime'})
        self.assertTrue(all(worker.PARENT['run_id'] in row['path'] for key, row in worker.source_inputs().items() if key != 'runtime'))
        wire, inventory = control.members()
        self.assertLessEqual(len(wire), 65536)
        self.assertEqual([r['name'] for r in inventory], [worker.NAME + '.py', worker.NAME + '.json'])
        item = control.descriptor('node003')
        self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']), (1, 1024, 0, False))
        self.assertIn('timeout 300s', item['command'])
        self.assertNotIn('\\', item['command'])

    def test_diagnostic_cut_geometry_never_becomes_upper_count_or_acceptance(self):
        meta = dict(worker.EXPECTED_METADATA)
        values = np.linspace(meta['eigenvalue_min'], meta['eigenvalue_max'], 87)
        report = worker.cut_summary(meta, values, np)
        self.assertTrue(report['diagnostic_cut_geometry_passed'])
        self.assertIsNone(report['new_upper_expected_count'])
        self.assertIsNone(report['actual_new_upper_min'])
        for key in ('actual_new_lower_upper_join_observed', 'independent_interval_completeness', 'failed_parent_accepted', 'upper_execution_released', 'parent_or_global_energy_promoted'):
            self.assertFalse(report[key])
        values[np.searchsorted(values, worker.CUT)] = worker.CUT
        report = worker.cut_summary(meta, values, np)
        self.assertFalse(report['diagnostic_cut_geometry_passed'])
        self.assertEqual(report['failed_parent_near_cut_count'], 1)
        with self.assertRaisesRegex(RuntimeError, 'metadata differs'):
            worker.cut_summary(dict(meta, status='complete'), values, np)

    def test_failed_node_admission_retains_result_before_stop_and_never_submits(self):
        saved, requests = [], []
        facts = dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node='node003', case='seq14_cut',
            uid=1004, gid=1008, resource_ready=False, arrays_read=False, scientific_execution=False,
            capacity_reserved=False, captured_epoch=0, runtime=worker.binding_definition()['runtime'],
            inputs=[dict(role=k, path=v['path'], ready=True) for k, v in worker.source_inputs().items()])
        class Session:
            selected_gateway = 'GPU2'
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def node(self, node, command, timeout):
                requests.append((node, timeout))
                return SimpleNamespace(returncode=0, stdout=json.dumps(facts), stderr='')
        _, inventory = control.members()
        with patch.object(control, 'require_reviews'), patch.object(control, 'require_unattempted'), \
                patch.object(control, 'read', return_value=control.prepared_record(inventory)), \
                patch.object(control, 'save', side_effect=lambda label, value: saved.append((label, value))), \
                patch.object(control.access, 'KeyObservationSession', return_value=Session()), \
                patch.object(control.subprocess, 'run') as queue:
            with self.assertRaisesRegex(RuntimeError, 'resources unavailable'):
                control.submit('node003')
        self.assertEqual(requests, [('node003', 45)])
        self.assertEqual([row[0] for row in saved], ['submission_intent', 'visibility'])
        self.assertEqual(saved[-1][1]['stdout'], json.dumps(facts))
        queue.assert_not_called()


if __name__ == '__main__': unittest.main()
