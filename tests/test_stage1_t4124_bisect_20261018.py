"""New cut and phase-release differences only; no old science or remote calls."""
import ast
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import stage1_t4124_bisect_midpoint_20261018 as midpoint
import stage1_t4124_bisect_worker_20261018 as worker
import prepare_stage1_t4124_bisect_20261018 as control


def failure():
    return dict(state='COMPLETE_REFERENCE_DIAGNOSIS_NUMERICAL_RESIDUAL_FAILED_NOT_ACCEPTED',
        task_id='t7322', interval=worker.PARENT_INTERVAL, residual_gate_unchanged=1e-7,
        raw_over_gate=13, qr_ritz_over_gate=13)


class NewFailedHalfBisection(unittest.TestCase):
    def test_new_cut_is_conditional_and_uses_both_sides(self):
        result = midpoint.review_boundary([.9564, .958, .960, .962], [1e-9]*4, 4)
        self.assertTrue(result['boundary_passed'])
        self.assertEqual((result['conditional_lower_count'], result['conditional_upper_count']), (2, 2))
        self.assertFalse(result['independent_completeness_witness'])
        self.assertFalse(result['scientific_child_acceptance'])

    def test_original_boundary_exclusion_and_true_residual_crossing_stop(self):
        near = midpoint.review_boundary([.9564, midpoint.CUT + 5e-9, .962], [1e-10]*3, 3)
        self.assertFalse(near['boundary_passed'])
        self.assertEqual(near['boundary_exclusion_violation_count'], 1)
        cross = midpoint.review_boundary([.9564, midpoint.CUT-1e-4, .962], [1e-9, 2e-4, 1e-9], 3)
        self.assertFalse(cross['boundary_passed'])
        self.assertEqual(cross['residual_enclosure_crossing_or_touch_count'], 1)

    def test_new_phase_proofs_cannot_reuse_old_accepted_half(self):
        manifest = dict(failure_provenance=failure())
        worker.validate_phase_prerequisites(manifest, 'midpoint')
        with self.assertRaises(worker.v3.DirectRunError):
            worker.validate_phase_prerequisites(manifest, 'lower')
        manifest['midpoint_acceptance'] = dict(state='ACCEPTED_NEW_FAILED_HALF_MIDPOINT_PLAN_ONLY',
            cut=worker.CUT, parent_interval=worker.PARENT_INTERVAL, boundary_passed=True,
            source_task='t4124', source_reference_task='t7322', scientific_child_acceptance=False,
            midpoint_task_id='t999999')
        worker.validate_phase_prerequisites(manifest, 'lower')
        manifest['preceding_child_acceptance'] = dict(state='SCIENTIFICALLY_ACCEPTED_CHILD_ONLY',
            task_id='t0264', prefix='all4_w10_09500000_09562500_recert_r2',
            interval=[.95, .95625], tol=1e-9, residual_gate=1e-7)
        with self.assertRaises(worker.v3.DirectRunError):
            worker.validate_phase_prerequisites(manifest, 'upper')

    def test_only_new_raw_reference_fields_and_original_cleanup_are_used(self):
        helper = ast.parse((ROOT / 'scripts/revision/stage1_t4124_bisect_midpoint_20261018.py').read_text())
        fields = {node.slice.value for node in ast.walk(helper) if isinstance(node, ast.Subscript)
                  and isinstance(node.value, ast.Name) and node.value.id == 'archive'
                  and isinstance(node.slice, ast.Constant)}
        self.assertEqual(fields, {'raw_eigenvalues', 'raw_true_absolute_residual'})
        tree = ast.parse((ROOT / 'scripts/revision/stage1_t4124_bisect_worker_20261018.py').read_text())
        child = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'run_child')
        calls = [node.func for node in ast.walk(child) if isinstance(node, ast.Call)]
        self.assertFalse(any(isinstance(node, ast.Name) and node.id == 'terminate_science' for node in calls))
        self.assertTrue(any(isinstance(node, ast.Attribute) and node.attr == 'terminate_science'
                            and isinstance(node.value, ast.Name) and node.value.id == 'fresh' for node in calls))
        main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'main')
        line = lambda name: next(node.lineno for node in ast.walk(main) if isinstance(node, ast.Call)
                                and isinstance(node.func, ast.Attribute) and node.func.attr == name)
        self.assertLess(line('run_midpoint'), line('verify_dependency_hashes'))
        self.assertLess(line('verify_dependency_hashes'), line('observe_cpu_placement'))

    def test_prepare_and_queue_steps_stay_separate_and_skip_old_prep_hashing(self):
        path = ROOT / 'scripts/revision/prepare_stage1_t4124_bisect_20261018.py'
        tree = ast.parse(path.read_text())
        compile(tree, str(path), 'exec')
        prepare = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'prepare_phase')
        self.assertFalse(any(isinstance(node, ast.Name) and node.id == 'submit_phase_once' for node in ast.walk(prepare)))
        queue = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'submit_phase_once')
        self.assertFalse(any(isinstance(node, ast.Attribute) and node.attr == 'KeyObservationSession' for node in ast.walk(queue)))
        self.assertNotIn('check_manifest(', control.NODE_SOURCE)
        for name in ('TARGET_SOURCE', 'INSTALL_SOURCE', 'NODE_SOURCE'):
            compile(getattr(control, name), name, 'exec')


if __name__ == '__main__':
    unittest.main()
