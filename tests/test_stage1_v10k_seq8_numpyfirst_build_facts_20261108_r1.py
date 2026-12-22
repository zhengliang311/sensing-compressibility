"""First contracts for new import-order, actual mapped-library extraction and scope."""
import ast
import importlib.util
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / 'scripts/revision/observe_stage1_v10k_seq8_inner_true_residual_numpyfirst_build_facts_once_20261108_r1.py'
spec = importlib.util.spec_from_file_location('new_numpyfirst_build_facts_once', PATH)
caller = importlib.util.module_from_spec(spec); spec.loader.exec_module(caller)


class FirstNumPyFirstFacts(unittest.TestCase):
    def test_first_numpy_precedes_slepc_initialization_without_old_science(self):
        tree = ast.parse(caller.query.SOURCE)
        numpy_line = next(n.lineno for n in ast.walk(tree) if isinstance(n, ast.Import) and any(a.name == 'numpy' for a in n.names))
        init_line = next(n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and isinstance(n.func.value, ast.Name) and n.func.value.id == 'slepc4py' and n.func.attr == 'init')
        self.assertLess(numpy_line, init_line)
        for value in ('ks-slice.c', 'krylovschur.c', 'PETSC_PRECISION', 'PETSC_SCALAR'):
            self.assertNotIn(value, caller.query.SOURCE)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                self.assertNotIn(node.func.attr, ('EPS', 'PC', 'Mat', 'setUp', 'solve', 'getKrylovSchurSubcommInfo'))

    def test_first_actual_map_paths_are_reported_not_library_path_guesses(self):
        function = next(n for n in ast.parse(caller.query.SOURCE).body if isinstance(n, ast.FunctionDef) and n.name == 'runtime_library_maps')
        namespace = {'re': re}
        exec(compile(ast.Module(body=[function], type_ignores=[]), '<new-map-parser>', 'exec'), namespace)
        lines = '\n'.join('1000-2000 r-xp 0000 00:00 1 ' + value for value in (
            '/runtime/lib/libslepc.so.3.14', '/original/lib/libpetsc.so.3.14',
            '/actual/conda/lib/libstdc++.so.6.0.30', '/actual/conda/lib/libicuuc.so.73.2',
            '/actual/conda/lib/libicui18n.so.73.2', '/not-a-library/data.npy'))
        value = namespace['runtime_library_maps'](lines)
        self.assertEqual(value['cxx'], ['/actual/conda/lib/libstdc++.so.6.0.30'])
        self.assertEqual(value['icu'], ['/actual/conda/lib/libicui18n.so.73.2', '/actual/conda/lib/libicuuc.so.73.2'])
        self.assertEqual(value['petsc_slepc'], ['/original/lib/libpetsc.so.3.14', '/runtime/lib/libslepc.so.3.14'])

    def test_first_new_identity_authority_and_unchanged_ENV_before_Session(self):
        self.assertIn('numpyfirst', caller.BASE.name)
        self.assertNotEqual(caller.BASE.name, 'stage1_v10k_seq8_inner_true_residual_build_facts_20261107_r1')
        self.assertEqual(caller.ENV, dict(caller.numerical_protocol.ENV, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1'))
        review = dict(independent='PASS', reviewed_query=caller.QUERY, reviewed_controller=caller.CONTROLLER)
        authority = dict(state='HUMAN_AUTHORIZED_SECTION76_NUMPYFIRST_BUILD_FACTS_ONCE', query=caller.QUERY,
            controller=caller.CONTROLLER, node=caller.NODE, fixed_requests=1, original_ENV_unchanged=True,
            no_build_or_scientific_execution=True, original_failure=caller.FAILURE)
        failure = dict(independent='PASS_NEW_SOFTWARE_IMPORT_FAILURE_CLASSIFICATION_ONLY',
            state='CONFIRMED_PRE_QUERY_DYNAMIC_LOADER_FAILURE_NO_BUILD_OR_SCIENCE')
        values = {caller.REVIEW: review, caller.AUTHORITY: authority, caller.FAILURE: failure}
        with patch.object(caller, 'read', side_effect=values.__getitem__), patch.object(caller.protocol.access, 'KeyObservationSession') as session:
            caller.require_scope(); session.assert_not_called()
            authority['original_ENV_unchanged'] = False
            with self.assertRaisesRegex(RuntimeError, 'software-only continuation'): caller.require_scope()
            session.assert_not_called()


if __name__ == '__main__': unittest.main()
