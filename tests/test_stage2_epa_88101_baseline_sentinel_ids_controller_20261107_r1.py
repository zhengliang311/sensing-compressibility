"""First two new caller contracts; no Session, CLI or actual ID-array read."""
import ast
import importlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
W = importlib.import_module('stage2_epa_88101_baseline_sentinel_ids_20261107_r1')
C = importlib.import_module('prepare_submit_stage2_epa_88101_baseline_sentinel_ids_once_20261107_r1')


class CallerContracts(unittest.TestCase):
    def test_direct_adoption_and_exact_predecessors_before_session(self):
        adoption = json.loads((ROOT / W.ADOPTION).read_text(encoding='utf-8'))
        C.require_adoption(adoption)
        bad = dict(adoption, baseline_extra_mandatory_physical_ids=['not-the-adopted-baseline'])
        with self.assertRaisesRegex(RuntimeError, 'before Session'): C.require_adoption(bad)
        guide1, guide2 = W.binding_definition()['accepted_guidance_records']; fit = W.binding_definition()['accepted_fit_record']
        values = {
            C.REVIEW: dict(independent='PASS', reviewed_controller=C.CONTROLLER),
            'logs/' + W.NAME + '_source_independent_review.json': dict(independent='PASS', reviewed_worker='scripts/revision/' + W.NAME + '.py', reviewed_config='configs/' + W.NAME + '.json'),
            W.ADOPTION: adoption, 'configs/' + W.NAME + '.json': W.binding_definition(),
            guide1: dict(main='PASS', task_id='t26964', case='L1__full_training', N=76, K_op=63, state='SCIENTIFICALLY_ACCEPTED_EPA_L1_88101_COMPLETE_RANKING_AND_TRAIN_ONLY_GUIDANCE_INTERFACE_ONLY'),
            guide2: dict(main='PASS', guidance=dict(task_id='t28489', state='ACCEPTED_EPA_L2_COMPLETE_RANKING_AND_TRAIN_ONLY_GUIDANCE_ONLY')),
            fit: dict(main='PASS_TWO_BUDGET_INDEPENDENT_TRAIN_ONLY_COVARIANCE_PRECURSORS', cases={'L1__full_training': dict(task_id='t28712'), 'L2__full_training': dict(task_id='t28713')})}
        with patch.object(C, 'read', side_effect=lambda path: values[str(path)]):
            self.assertEqual(C.require_reviews('ids').NAME, W.NAME)
            values[W.ADOPTION] = bad
            with self.assertRaisesRegex(RuntimeError, 'before Session'): C.require_reviews('ids')

    def test_single_shared_12_role_fixed_descriptor_and_new_node_source(self):
        self.assertEqual(C.CASES, {'ids': ('two_cases',)})
        item = C.descriptor('ids', 'two_cases', 'node003')
        self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']), (1, 1024, 0, False))
        self.assertTrue(item['command'].startswith('timeout 300s ')); self.assertIn('--case two_cases --write', item['command'])
        self.assertNotIn('\\', item['command']); self.assertEqual(item['output'], W.specification()['output'])
        self.assertEqual(len(W.source_inputs()), 12)
        self.assertTrue(all('\\' not in row['path'] for row in W.source_inputs().values()))
        ast.parse(C.NODE, feature_version=(3, 10))
        ast.parse((ROOT / C.CONTROLLER).read_text(encoding='utf-8'), feature_version=(3, 10))


if __name__ == '__main__': unittest.main()
