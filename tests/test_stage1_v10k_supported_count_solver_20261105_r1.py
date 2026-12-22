"""FIRST3 only for the new count export/lifecycle with a mocked EPS lane."""
import ast
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from scripts.revision import stage1_v10k_supported_count_solver_20261105_r1 as segment


@contextmanager
def mocked_lane(*, interval_count=2, nconv=2, reason=1):
    events = []; eps = Mock(); eps.create.return_value = eps
    count_vector = Mock(); count_vector.destroy.side_effect = lambda: events.append('count_vector_destroy')
    vector = Mock(); vector_values = np.zeros(3, dtype=np.float64)
    vector.getArray.side_effect = lambda **kwargs: vector_values
    matrix = Mock(); matrix.createVecRight.return_value = vector
    eps.solve.side_effect = lambda: events.append('solve')
    eps.getKrylovSchurSubcommInfo.side_effect = lambda: (events.append('get_count') or (0, interval_count, count_vector))
    eps.getConverged.return_value = nconv; eps.getConvergedReason.return_value = reason
    eps.getIterationNumber.return_value = 8
    def pair(index, result):
        events.append('eigenpair' + str(index)); vector_values[:] = np.eye(3, dtype=np.float64)[:, index]
        return [.75, .25][index]
    eps.getEigenpair.side_effect = pair; eps.computeError.return_value = 1e-9
    class EPSFactory:
        ProblemType = SimpleNamespace(HEP='HEP')
        Type = SimpleNamespace(KRYLOVSCHUR='KRYLOVSCHUR')
        Which = SimpleNamespace(ALL='ALL')
        ErrorType = SimpleNamespace(RELATIVE='RELATIVE')
        def __call__(self): return eps
    petsc = SimpleNamespace(COMM_SELF='COMM_SELF', Options=Mock(return_value={}),
        Sys=SimpleNamespace(getVersion=lambda: (3, 14, 0)),
        KSP=SimpleNamespace(Type=SimpleNamespace(PREONLY='PREONLY')),
        PC=SimpleNamespace(Type=SimpleNamespace(CHOLESKY='CHOLESKY')))
    slepc = SimpleNamespace(EPS=EPSFactory(), Sys=SimpleNamespace(getVersion=lambda: (3, 14, 2)),
        ST=SimpleNamespace(Type=SimpleNamespace(SINVERT='SINVERT')))
    petsc_module = ModuleType('petsc4py'); petsc_module.PETSc = petsc
    slepc_module = ModuleType('slepc4py'); slepc_module.SLEPc = slepc; slepc_module.init = Mock()
    original = SimpleNamespace(create_petsc_matrix=Mock(return_value=matrix), log_event=Mock())
    with patch.dict(sys.modules, {'petsc4py': petsc_module, 'slepc4py': slepc_module}):
        yield SimpleNamespace(eps=eps, matrix=matrix, count_vector=count_vector, vector=vector,
            events=events, original=original, csr=SimpleNamespace(shape=(3, 3), nnz=3))


class FirstSupportedCountSegment(unittest.TestCase):
    def test_first_same_solve_getter_before_extraction_and_truthful_small_metadata(self):
        with mocked_lane() as lane:
            result = segment.solve_interval(lane.csr, .2, .8, 1e-9, original=lane.original)
        self.assertEqual(len(result), 8)
        np.testing.assert_array_equal(result[0], [.25, .75])
        self.assertEqual(result[1].shape, (3, 2)); self.assertEqual(result[2].shape, (2,))
        metadata = result[7]; witness = metadata['conditional_interval_count_witness']
        self.assertEqual((witness['partition'], witness['count']), (0, 2))
        self.assertEqual(witness['kind'], 'source_bound_conditional_postsolve_interval_count')
        self.assertEqual(witness['source_record'], segment.COUNT_SOURCE_RECORD)
        self.assertTrue(metadata['count_captured_after_solve_before_extraction'])
        self.assertTrue(metadata['returned_count_vector_destroyed'])
        for key in ('independent_of_nconv', 'absolute_endpoint_inertias_observed',
                    'endpoint_perturbation_stability_observed', 'endpoint_factorization_nonsingularity_independently_observed'):
            self.assertIs(witness[key], False)
        self.assertFalse(metadata['count_captured_before_solve'])
        self.assertTrue(metadata['final_nconv_is_not_an_independent_count_witness'])
        self.assertEqual(lane.events, ['solve', 'get_count', 'count_vector_destroy', 'eigenpair0', 'eigenpair1'])
        lane.eps.solve.assert_called_once(); lane.eps.getKrylovSchurSubcommInfo.assert_called_once()
        lane.eps.setKrylovSchurPartitions.assert_called_once_with(1)
        lane.count_vector.destroy.assert_called_once(); lane.vector.destroy.assert_called_once()
        lane.eps.destroy.assert_called_once(); lane.matrix.destroy.assert_called_once()
        self.assertLess(len(json.dumps(metadata, allow_nan=False).encode()), 4096)

    def test_first_count_mismatch_and_original_nonconvergence_hold_after_destroy_before_extraction(self):
        for values, message in ((dict(interval_count=3), 'interval count differs'),
                                (dict(reason=-1), 'SLEPc did not converge')):
            with self.subTest(values=values), mocked_lane(**values) as lane:
                with self.assertRaisesRegex(RuntimeError, message):
                    segment.solve_interval(lane.csr, .2, .8, 1e-9, original=lane.original)
            lane.count_vector.destroy.assert_called_once(); lane.eps.getEigenpair.assert_not_called()
            lane.matrix.createVecRight.assert_not_called(); lane.eps.destroy.assert_called_once()
            lane.matrix.destroy.assert_called_once()
            self.assertEqual(lane.events, ['solve', 'get_count', 'count_vector_destroy'])

    def test_first_AST_single_solve_return_prefix_lifecycle_and_no_actual_entry(self):
        tree = ast.parse(Path(segment.__file__).read_text(encoding='utf-8'), feature_version=(3, 10))
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'solve_interval')
        calls = [node for node in ast.walk(function) if isinstance(node, ast.Call)]
        solve = [node for node in calls if isinstance(node.func, ast.Attribute) and node.func.attr == 'solve']
        count = [node for node in calls if isinstance(node.func, ast.Attribute) and node.func.attr == 'getKrylovSchurSubcommInfo']
        pairs = [node for node in calls if isinstance(node.func, ast.Attribute) and node.func.attr == 'getEigenpair']
        self.assertEqual((len(solve), len(count), len(pairs)), (1, 1, 1))
        self.assertLess(solve[0].lineno, count[0].lineno); self.assertLess(count[0].lineno, pairs[0].lineno)
        body_return = next(node for node in ast.walk(function) if isinstance(node, ast.Return))
        self.assertEqual([ast.unparse(node) for node in body_return.value.elts],
            ['evals[order]', 'vectors[:, order]', 'errors[order]', 'setup_time_s', 'solve_time_s',
             'converged_reason', 'iteration_count', 'count_metadata'])
        self.assertTrue(any(isinstance(node, ast.Try) and any(isinstance(item, ast.Expr)
            and isinstance(item.value, ast.Call) and ast.unparse(item.value.func) == 'count_vector.destroy'
            for item in node.finalbody) for node in ast.walk(function)))
        self.assertFalse(any(isinstance(node.func, ast.Attribute) and node.func.attr in
            ('main', 'load', 'save', 'savez', 'getInertia', 'getKrylovSchurInertias') for node in calls))
        self.assertFalse(any(isinstance(node, ast.If) and '__main__' in ast.unparse(node.test) for node in tree.body))


if __name__ == '__main__': unittest.main()
