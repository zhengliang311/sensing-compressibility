"""First new, in-memory contracts for the one data-free facts caller only."""
import ast
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / 'scripts/revision/observe_stage1_v10k_seq8_inner_true_residual_build_facts_once_20261107_r1.py'
spec = importlib.util.spec_from_file_location('new_seq8_build_facts_once', PATH)
caller = importlib.util.module_from_spec(spec); spec.loader.exec_module(caller)


def observation():
    return dict(schema=caller.query.NAME, node=caller.NODE, uid=1004, gid=1008,
        original_python_binding_matches=True, public_header=dict(path=caller.query.ORIGINAL_SOURCE + '/include/slepceps.h',
            declarations={name: [dict(line=1, text='public declaration')] for name in ('EPSGetTrueResidual', 'EPSSetTrueResidual')}),
        **{name: False for name in caller.NO_ACTION_FIELDS})


class Session:
    reply = None
    calls = []
    selected_gateway = 'GPU2'
    def __init__(self, keys): self.keys = keys
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def node(self, *args, **kwargs):
        self.calls.append((args, kwargs)); return self.reply


class FirstBuildFactsCaller(unittest.TestCase):
    def test_first_scope_source_and_exclusive_record_contract(self):
        tree = ast.parse(caller.query.SOURCE)
        self.assertNotIn('PETSC_PRECISION', caller.query.SOURCE)
        self.assertNotIn('PETSC_SCALAR', caller.query.SOURCE)
        self.assertNotIn('ks-slice.c', caller.query.SOURCE)
        self.assertNotIn('krylovschur.c', caller.query.SOURCE)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                self.assertNotIn(node.func.attr, ('EPS', 'PC', 'Mat', 'setUp', 'solve', 'getKrylovSchurSubcommInfo'))
        self.assertIn(".open('x',", PATH.read_text(encoding='utf-8'))
        review = dict(independent='PASS', reviewed_query='wrong', reviewed_controller=caller.CONTROLLER)
        with patch.object(caller, 'read', return_value=review), patch.object(caller.protocol.access, 'KeyObservationSession') as session:
            with self.assertRaisesRegex(RuntimeError, 'review required'): caller.require_scope()
            session.assert_not_called()

    def run_mock(self, reply):
        saved = []; Session.reply = reply; Session.calls = []
        with patch.object(caller, 'require_scope'), patch.object(caller, 'save', side_effect=lambda suffix, value: saved.append((suffix, value))), \
             patch.object(caller.protocol, 'keys', return_value='approved-temporary-keys'), \
             patch.object(caller.protocol.access, 'KeyObservationSession', Session), \
             patch.object(caller.protocol.access.transport, 'python_command', return_value='one-fixed-command') as command, \
             patch.dict(os.environ, {name: 'temporary-test-value' for name in caller.protocol.access.PASSWORD_ENVIRONMENTS}), \
             patch('sys.stdout', new_callable=io.StringIO):
            code = caller.main()
            self.assertTrue(all(name not in os.environ for name in caller.protocol.access.PASSWORD_ENVIRONMENTS))
        command.assert_called_once_with(caller.query.SOURCE, caller.NODE, environment=caller.ENV)
        self.assertEqual(Session.calls, [((caller.NODE, 'one-fixed-command'), dict(timeout=45))])
        return code, saved

    def test_first_one_request_result_before_parse_cleanup_and_true_python_exit(self):
        code, saved = self.run_mock(SimpleNamespace(returncode=0, stdout=json.dumps(observation()), stderr=''))
        self.assertEqual(code, 0)
        self.assertEqual([suffix for suffix, value in saved], ['.intent', '.result', '.observation', '.disposition'])
        self.assertFalse(saved[-1][1]['new_environment_build_or_solver_release'])

    def test_first_failed_selected_result_preserved_and_no_retry(self):
        code, saved = self.run_mock(SimpleNamespace(returncode=7, stdout='unparsed original output', stderr='original error'))
        self.assertEqual(code, 7)
        self.assertEqual([suffix for suffix, value in saved], ['.intent', '.result', '.disposition'])
        self.assertEqual(saved[1][1]['stdout'], 'unparsed original output')
        self.assertEqual(saved[-1][1]['state'], 'HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY')


if __name__ == '__main__': unittest.main()
