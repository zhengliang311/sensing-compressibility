"""First new contracts for the observed missing SLEPc configuration interface."""
import ast
import importlib.util
from pathlib import Path
import pathlib
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / 'scripts/revision/observe_stage1_v10k_seq8_inner_true_residual_numpyfirst_petscconfig_build_facts_once_20261108_r1.py'
spec = importlib.util.spec_from_file_location('new_petscconfig_build_facts_once', PATH)
caller = importlib.util.module_from_spec(spec); spec.loader.exec_module(caller)


class FirstPETScConfigOnlyFacts(unittest.TestCase):
    def test_actual_configuration_fragment_needs_no_slepc_get_config(self):
        body = ast.parse(caller.query.SOURCE).body
        def is_assignment(node, name):
            return isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets)
        first = next(i for i, node in enumerate(body) if is_assignment(node, 'configs'))
        last = next(i for i, node in enumerate(body) if is_assignment(node, 'petsc_prefix'))
        config = {'PETSC_DIR': '/observed/petsc', 'PETSC_ARCH': 'arch-observed'}
        namespace = {'petsc4py': SimpleNamespace(get_config=lambda: config),
            'slepc4py': SimpleNamespace(init=lambda argv: None), 'pathlib': pathlib}
        self.assertFalse(hasattr(namespace['slepc4py'], 'get_config'))
        exec(compile(ast.Module(body=body[first:last+1], type_ignores=[]), '<new-config-fragment>', 'exec'), namespace)
        self.assertEqual(namespace['configs'], {'petsc4py': config})
        self.assertEqual(namespace['petsc_prefix'], Path('/observed/petsc') / 'arch-observed')

    def test_new_scope_rejects_old_failure_and_missing_authority_before_session(self):
        self.assertEqual(caller.BASE.name, 'stage1_v10k_seq8_inner_true_residual_numpyfirst_petscconfig_build_facts_20261108_r1')
        self.assertEqual(caller.FAILURE, 'logs/stage1_v10k_seq8_numpyfirst_build_facts_config_api_failure_independent_qualification_20261108_r1.json')
        self.assertEqual(caller.AUTHORITY, 'logs/stage1_v10k_seq8_numpyfirst_petscconfig_build_facts_human_authority_20261108_r1.json')
        review = dict(independent='PASS', reviewed_query=caller.QUERY, reviewed_controller=caller.CONTROLLER)
        authority = dict(state='HUMAN_AUTHORIZED_NUMPYFIRST_PETSCCONFIG_BUILD_FACTS_ONCE',
            query=caller.QUERY, controller=caller.CONTROLLER, node=caller.NODE, fixed_requests=1,
            original_ENV_unchanged=True, no_build_or_scientific_execution=True, original_failure=caller.FAILURE)
        failure = dict(independent='PASS_NEW_SOFTWARE_CONFIG_API_FAILURE_CLASSIFICATION_ONLY',
            state='CONFIRMED_POST_IMPORT_PRE_FACTS_SLEPC4PY_CONFIG_API_FAILURE_NO_BUILD_OR_SCIENCE')
        values = {caller.REVIEW: review, caller.AUTHORITY: authority, caller.FAILURE: failure}
        with patch.object(caller, 'read', side_effect=values.__getitem__), patch.object(caller.protocol.access, 'KeyObservationSession') as session:
            caller.require_scope()
            values[caller.FAILURE] = dict(independent='PASS_NEW_SOFTWARE_IMPORT_FAILURE_CLASSIFICATION_ONLY',
                state='CONFIRMED_PRE_QUERY_DYNAMIC_LOADER_FAILURE_NO_BUILD_OR_SCIENCE')
            with self.assertRaisesRegex(RuntimeError, 'actual original failed software opportunity'):
                caller.require_scope()
            session.assert_not_called()
        def missing_authority(relative):
            if relative == caller.AUTHORITY:
                raise FileNotFoundError('new authority deliberately absent')
            return values[relative]
        saves = []
        with patch.object(caller.Path, 'cwd', return_value=caller.protocol.LOCAL), \
                patch.object(caller, 'read', side_effect=missing_authority), \
                patch.object(caller, 'save', side_effect=lambda suffix, value: saves.append((suffix, value))), \
                patch.object(caller.protocol.access, 'KeyObservationSession') as session, patch('builtins.print'):
            self.assertEqual(caller.main(), 2)
            session.assert_not_called()
        self.assertEqual([suffix for suffix, value in saves], ['.disposition'])
        self.assertEqual(saves[0][1]['error_type'], 'FileNotFoundError')


if __name__ == '__main__': unittest.main()
