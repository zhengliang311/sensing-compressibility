"""In-memory source snippets and fake transport only; no installed C or scheduler."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = 'scripts/revision/observe_stage1_v10k_seq8_phase_call_sites_once_20261213_r1.py'


def load():
    access = SimpleNamespace(PASSWORD_ENVIRONMENTS=('GPU2_PASSWORD', 'GPU1_PASSWORD',
        'LINUX311_PASSWORD', 'HPC_PASSWORD'), transport=SimpleNamespace(python_command=lambda *args: args))
    route = SimpleNamespace(LOCAL=ROOT, keys=lambda: {}, access=access)
    spec = importlib.util.spec_from_file_location('phase_call_sites', ROOT / SCRIPT)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {'prepare_submit_stage1ab_three_ready_routes_once_20261103_r1': route}):
        spec.loader.exec_module(module)
    return module


def extract(m, snippets, hostname='node003'):
    class Synthetic(PurePosixPath):
        def is_file(self):
            return self.as_posix() in snippets

        def open(self, mode):
            if mode != 'rb':
                raise AssertionError('non-read mode')
            return io.BytesIO(snippets[self.as_posix()].encode())
    out = io.StringIO()
    with patch('pathlib.Path', Synthetic), patch('socket.gethostname', return_value=hostname), \
            patch('os.getuid', return_value=1004, create=True), patch('os.getgid', return_value=1008, create=True), \
            patch('sys.argv', ['source', json.dumps(m.scope(), sort_keys=True)]), contextlib.redirect_stdout(out):
        exec(compile(m.SOURCE, '<synthetic call sites>', 'exec'), {})
    return json.loads(out.getvalue())


def synthetic_reader(m, verdict='PASS'):
    docs = {
        m.REVIEW: dict(independent=verdict, reviewed_script=SCRIPT),
        'configs/' + m.BUILD + '.json': dict(source=m.SLEPC, patch_source=m.SLICE, PETSC_DIR=m.PETSC,
            marker=m.MARKER, previous_marker=m.PREVIOUS),
        'logs/' + m.BUILD + '_software_acceptance.json': {
            'task_id': 't30952', 'state': 'PASS_T30952_COMPILE_LINK_IMPORT_SOFTWARE_ONLY',
            'import': dict(slepc='3.14.2', petsc='3.14.0')},
        'logs/' + m.BUILD + '_software_independent_acceptance.json': dict(
            independent='PASS', original_identity=dict(task_id='t30952'))}
    return lambda path, **kw: json.dumps(docs[path.relative_to(ROOT).as_posix()])


class PhaseCallSiteTests(unittest.TestCase):
    def test_filter_context_and_bounds_without_old_interface(self):
        m = load()
        path = m.scope()['slice']
        body = '/* ' + m.MARKER + ' ' + m.PREVIOUS + ' */\n' + """static PetscErrorCode SliceInner(EPS eps)
{
  ierr = STSetShift(st,sigma);
  ierr = MatGetInertia(F,&n,NULL,NULL);
  ierr = EPSKrylovConvergence(eps,...);
  ierr = EPSMonitor(eps,...);
  ierr = PetscLogEventRegister("old",tag,&MAT_Solve);
  eps->its++;
  ierr = BVMatLanczos(V,T,0,&n);
}
"""
        preonly = next(p for p in m.FILES if p.endswith('/preonly.c'))
        chol = next(p for p in m.FILES if p.endswith('/cholesky.c'))
        out = m.qualify(extract(m, {path: body, preonly: 'PCApply(x,y);\n' * 13, chol: 'x' * 262145}))
        self.assertEqual([r[:2] for r in out['items'][path]['rows']], [[i, 'SliceInner'] for i in (4, 5, 9, 10)])
        self.assertEqual(len(out['items'][preonly]['rows']), 12)
        self.assertEqual(out['items'][preonly]['matched'], 13)
        self.assertIn(preonly, out['missing_or_truncated_sources'])
        self.assertEqual(out['items'][chol]['state'], 'over_bound')
        self.assertFalse(any(p.endswith('matrix.c') or 'dlregis' in p or p.endswith('.h') for p in m.FILES))
        self.assertIsNone(out['effective_backend'])
        self.assertFalse(any(out[k] for k in ('dynamic_nesting_verified', 'blocking_call_progress_verified',
                                               'inertia_timed', 'reference_executed')))

    def test_wrong_host_patch_and_scope_are_rejected(self):
        m = load()
        with self.assertRaisesRegex(RuntimeError, 'account'):
            extract(m, {}, 'node004')
        with self.assertRaisesRegex(RuntimeError, 't30952'):
            extract(m, {m.scope()['slice']: m.PREVIOUS})
        with self.assertRaisesRegex(RuntimeError, 'unavailable'):
            extract(m, {})
        report = extract(m, {m.scope()['slice']: m.PREVIOUS + '\n' + m.MARKER})
        report['solver_executed'] = True
        with self.assertRaisesRegex(RuntimeError, 'scope'):
            m.qualify(report)

    def test_single_request_consumption_retention_and_cleanup(self):
        m = load()
        observed = []
        saved = {}
        def save(label, data):
            if label in saved:
                raise FileExistsError(label)
            saved[label] = data
        class Session:
            selected_gateway = 'synthetic'
            def __enter__(self):return self
            def __exit__(self, *args):pass
            def node(self, node, command, timeout):
                observed.append((node, command, timeout))
                return SimpleNamespace(returncode=1, stdout='bounded partial', stderr='short error')
        m.save = save
        m.route.access.KeyObservationSession = lambda keys: Session()
        with patch.object(Path, 'read_text', synthetic_reader(m, 'HOLD')):
            with self.assertRaisesRegex(RuntimeError, 'review required'):
                m.main(['--observe'])
        self.assertEqual(saved, {})
        keys = m.route.access.PASSWORD_ENVIRONMENTS
        with patch.object(Path, 'read_text', synthetic_reader(m)), patch.dict(os.environ, {k:'dummy' for k in keys}):
            with self.assertRaisesRegex(RuntimeError, 'incomplete'):
                m.main(['--observe'])
            self.assertTrue(all(key not in os.environ for key in keys))
            with self.assertRaises(FileExistsError):
                m.main(['--observe'])
        self.assertEqual(observed, [('node003', (m.SOURCE, json.dumps(m.scope(), sort_keys=True)), 45)])
        self.assertEqual(list(saved), ['intent', 'result'])
        self.assertEqual(saved['result'], dict(gateway='synthetic', returncode=1,
            stdout='bounded partial', stderr='short error'))


if __name__ == '__main__':
    unittest.main()
