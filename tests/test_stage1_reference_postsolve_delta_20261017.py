"""Only the new conditional-count and preparation/queue-split differences."""
import ast
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from scipy.sparse import csr_matrix

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import prepare_stage1_t4124_reference_postsolve_20261017 as control
import stage1_t4124_reference_postsolve_worker_20261017 as worker
from stage1_interval_reference_diagnostics_postsolve_20261017 import diagnose_interval


def witness(count=2):
    return dict(kind='source_bound_conditional_postsolve_interval_count', partition=0,
        count=count, read_after_solve=True, independent_of_nconv=False,
        absolute_endpoint_inertias_observed=False,
        endpoint_factorization_nonsingularity_independently_observed=False,
        source_record='logs/sensing_parallel_prerequisites_observation_20261017_r1.supported_count_semantics_result.json',
        semantics_review_record='logs/stage1_supported_count_postsolve_fixture_independent_review_20261017_r3.json')


def diagnose(count_witness):
    operator = csr_matrix(np.diag([1., 2., 3., 4.]))
    vectors = np.eye(4)[:, 1:3]
    signal = np.array([[1., 2., 3., 4.], [-1., -2., -3., -4.]])
    def modal(centered, basis, _):
        return np.sum((centered @ basis) ** 2, axis=0), float(np.sum(centered ** 2))
    return diagnose_interval(operator, np.array([2., 3.]), vectors, np.zeros(2),
        signal, 1, modal, 1.5, 3.5, count_witness)


class PostsolveReferenceDelta(unittest.TestCase):
    def test_conditional_count_enables_only_conditional_bound(self):
        result = diagnose(witness())
        self.assertTrue(result['diagnostics_complete'])
        self.assertTrue(result['projector_estimate']['conditional'])
        self.assertFalse(result['projector_estimate']['count_independent_of_nconv'])
        self.assertFalse(result['absolute_endpoint_inertias_observed'])
        self.assertFalse(result['projector_estimate']['endpoint_factorization_nonsingularity_independently_observed'])
        self.assertNotIn('endpoint_inertia', result)
        self.assertFalse(result['scientific_acceptance_or_merge_performed'])

    def test_returned_nconv_alone_is_not_a_count_witness(self):
        result = diagnose(dict(count=2, independent_of_nconv=False))
        self.assertFalse(result['diagnostics_complete'])
        self.assertFalse(result['projector_estimate']['available'])
        self.assertIn('provenance unavailable', result['projector_estimate']['reason'])

    def test_conditional_count_mismatch_withholds_bound(self):
        result = diagnose(witness(3))
        self.assertFalse(result['diagnostics_complete'])
        self.assertFalse(result['projector_estimate']['available'])
        self.assertIn('count differs', result['projector_estimate']['reason'])

    def test_actual_new_solver_uses_only_supported_postsolve_getter(self):
        path = ROOT / 'scripts/revision' / worker.SOLVER_NAME
        source = path.read_text(encoding='utf-8')
        tree = ast.parse(source)
        calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Attribute)]
        line = lambda name: next(node.lineno for node in calls if node.func.attr == name)
        self.assertLess(line('solve'), line('getKrylovSchurSubcommInfo'))
        self.assertLess(line('getKrylovSchurSubcommInfo'), line('getEigenpair'))
        self.assertNotIn('getKrylovSchurInertias', source)
        self.assertNotIn('--fixture-only', source)
        self.assertIn('count_vector.destroy()', source)

    def test_fixture_proof_is_software_only_and_actual_postsolve(self):
        result = dict(state='NEW_POSTSOLVE_COUNT_FIXTURE_PASS', task_id='t7156',
            expected_count=12, n_eigenpairs=12, conditional_inertia_derived_interval_count=12,
            count_captured_after_solve_before_extraction=True, count_captured_before_solve=False,
            returned_count_vector_destroyed=True, final_nconv_is_not_an_independent_count_witness=True,
            absolute_endpoint_inertias_observed=False, tol=1e-9, residual_limit=1e-7)
        proof = dict(state='SOFTWARE_ONLY_ACCEPTED_POSTSOLVE_COUNT_FIXTURE', task_id='t7156',
            node='node004', original_exit_code=0, original_exit_identity_matches=True,
            fixture_only=True, scientific_acceptance=False, project_scientific_data_read=False,
            absolute_endpoint_inertias_observed=False, fixture_result=result)
        worker.validate_supported_fixture(proof)
        result['count_captured_before_solve'] = True
        with self.assertRaises(worker.v3.DirectRunError):
            worker.validate_supported_fixture(proof)

    def test_new_prepared_queue_step_has_no_session_or_install(self):
        run_id = worker.RUN_ID_PREFIX + '20261017T120000Z'
        prepared = dict(state='PREPARED_NEW_POSTSOLVE_REFERENCE_NO_SUBMISSION',
            scope='NUMERICAL_REFERENCE_POSTSOLVE_COUNT_ONLY', signature=control.SIGNATURE,
            snapshot=control.SNAPSHOT, source_names=list(control.NAMES),
            manifest=worker.MANIFEST_REL.as_posix(), run_id=run_id,
            command=control.reference_command(run_id), allowed_nodes=['node001', 'node006'])
        local = Mock()
        local.__truediv__ = Mock(return_value=SimpleNamespace(read_text=lambda: json.dumps(prepared)))
        reply = SimpleNamespace(returncode=0, stdout='submitted t999999', stderr='')
        with patch.object(control, 'LOCAL', local), patch.object(control, 'save') as save, \
             patch.object(control, 'session') as session, \
             patch.object(control.subprocess, 'run', return_value=reply):
            result = control.submit_reference_once()
        session.assert_not_called()
        self.assertEqual(result['state'], 'SUBMITTED_NEW_POSTSOLVE_REFERENCE_ONLY')
        self.assertEqual(save.call_args_list[0].args[0], 'actual_submit_intent')
        self.assertFalse(result['scientific_acceptance'])
        tree = ast.parse((ROOT / 'scripts/revision/prepare_stage1_t4124_reference_postsolve_20261017.py').read_text())
        prepare = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                       and node.name == 'prepare_reference')
        self.assertFalse(any(isinstance(node, ast.Name) and node.id == 'submit_reference_once'
                             for node in ast.walk(prepare)))
        for name in ('TARGET_SOURCE', 'INSTALL_SOURCE', 'NODE_SOURCE'):
            compile(getattr(control, name), name, 'exec')


if __name__ == '__main__':
    unittest.main()
