"""FIRST3 for only the newly authorized lower child of failed t28714."""
import ast
import base64
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import stage1_v10k_seq8_lower2_verifiedfirst_20261105_r1 as worker
import prepare_submit_stage1_v10k_seq8_lower2_verifiedfirst_once_20261105_r1 as control


class BeforeSolverBoundary(RuntimeError): pass
class RunInterrupted(RuntimeError): pass


def real_core_with_mock_IO():
    source = (ROOT / 'scripts/revision/stage1_v10k_released_targets_verifiedfirst_20261026_r1.py').read_text(encoding='utf-8')
    node = next(node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef) and node.name == 'run_science')
    written = []; solver = Mock(side_effect=BeforeSolverBoundary('stop before actual solver command/streams/Popen'))
    launch = Mock(side_effect=AssertionError('no scientific process'))
    env = dict(Path=Path, v3=SimpleNamespace(RESULT_DIR_REL=Path('results'),
            atomic_json_no_replace=Mock(side_effect=lambda path, item: written.append((path, copy.deepcopy(item))))),
        STARTUP_ORDER=worker.STARTUP_ORDER, RESOURCE_POLICY='human_authorized_measured_cpu_pool_20261016_r3',
        MEMORY_LIMIT=worker.MEMORY_LIMIT, engine=SimpleNamespace(utc_now=lambda: 'synthetic-time',
            ensure_absent=Mock(), RunInterruptedError=RunInterrupted),
        signal=SimpleNamespace(SIGTERM=15, SIGINT=2, getsignal=Mock(return_value=None), signal=Mock()),
        solver_command=solver, terminate_science=Mock(), subprocess=SimpleNamespace(Popen=launch, DEVNULL=-3))
    exec(compile(ast.Module(body=[node], type_ignores=[]), '<unchanged retained run_science>', 'exec'), env)
    return env, written, solver, launch, source


class FirstSeq8Lower2(unittest.TestCase):
    def test_first_actual_authority_true_failed_parent_new_interval_and_unique_wire(self):
        value = control.definition(control.context()); worker.validate_definition(value)
        self.assertEqual(value['interval'], [.9875, .990625])
        self.assertEqual(value['parent_prefix'], 'all4_w10_09875000_09937500_recert_r3')
        self.assertEqual(value['scientific_binding']['failed_parent']['task_id'], 't28714')
        self.assertEqual(value['scientific_binding']['failed_parent']['maximum_relative_residual'], 1.0121092259244494e-7)
        self.assertEqual(value['scientific_binding']['failed_ancestor']['job_id'], '19337')
        self.assertEqual(value['scientific_binding']['adjacent_leaf']['job_id'], '19194')
        self.assertEqual(value['scientific_binding']['bisection']['split'], .990625)
        self.assertIsNone(value['expected_count']); self.assertIsNone(value['scientific_binding']['scalar']['task_id'])
        self.assertFalse(value['scientific_binding']['bisection']['shared_midpoint_observed'])
        changed = copy.deepcopy(value); changed['expected_count'] = 150
        with self.assertRaisesRegex(RuntimeError, 'starting predecessor differs'): worker.validate_definition(changed)
        original = control.read_record
        def changed_authority(path):
            record = original(path)
            return {**record, 'new_lower_interval': [.9875, .99375]} if path == control.AUTHORITY else record
        with patch.object(control, 'read_record', side_effect=changed_authority):
            with self.assertRaisesRegex(RuntimeError, 'human seq8 lower2 authority'): control.definition(control.context())
        source = (ROOT / 'scripts/revision' / worker.WORKER_NAME).read_bytes()
        ast.parse(source, feature_version=(3, 10)); value['run_id'] = worker.RUN_PREFIX + '20261105T120000Z'
        body = (json.dumps(value, sort_keys=True, allow_nan=False) + '\n').encode()
        wire = json.dumps([dict(name=name, bytes=len(data), body_base64=base64.b64encode(data).decode('ascii'))
            for name, data in ((worker.WORKER_NAME, source), ('configs/target.json', body))]).encode('ascii')
        self.assertLessEqual(len(wire), 65536)
        self.assertNotIn('\\', (worker.ROOT / worker.CORE_REL).as_posix())
        self.assertEqual(control.context()['coordinate'], '09875000_09906250')

    def test_first_real_receipt_null_start_record_and_exact_new_solver_interval_before_process(self):
        value = control.read_record(control.context()['config'].relative_to(control.LOCAL))
        env, written, solver, launch, source = real_core_with_mock_IO()
        locks = SimpleNamespace(close=Mock(), fds=())
        with patch.object(Path, 'mkdir'):
            with self.assertRaises(BeforeSolverBoundary):
                env['run_science'](Path('/synthetic'), Path('/synthetic/solver.py'), value,
                    worker.RUN_PREFIX + '20261105T120000Z', 't91001', 'node003', list(range(12)), list(range(24)), locks)
        receipt = next(item for path, item in written if path.name == 'receipt.json')
        self.assertIsNone(receipt['preceding_comparison_task'])
        self.assertEqual(receipt['scientific_binding']['scalar']['source_record'], worker.RELEASE)
        self.assertEqual(receipt['failed_parent']['task_id'], 't28714')
        self.assertEqual(receipt['interval'], [.9875, .990625])
        self.assertEqual(receipt['bisection']['upper_interval'], [.990625, .99375])
        self.assertEqual([path.name for path, _ in written], ['intent.json', 'receipt.json', 'claim.json', 'exit.json'])
        solver.assert_called_once(); launch.assert_not_called(); locks.close.assert_called_once()
        node = next(node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef) and node.name == 'solver_command')
        command_env = dict(v3=SimpleNamespace(PYTHON_BIN=Path('/retained/python')))
        exec(compile(ast.Module(body=[node], type_ignores=[]), '<unchanged retained solver_command>', 'exec'), command_env)
        argv = command_env['solver_command'](Path('/synthetic'), Path('/retained/solver.py'),
            Path('/synthetic/staging') / value['prefix'], list(range(12)), value['interval'])
        self.assertEqual(float(next(item.split('=', 1)[1] for item in argv if item.startswith('--lower='))), .9875)
        self.assertEqual(float(next(item.split('=', 1)[1] for item in argv if item.startswith('--upper='))), .990625)
        self.assertEqual(argv[argv.index('--tol') + 1], '1e-9')
        self.assertEqual(argv[argv.index('--max-relative-residual') + 1], '1e-7')

    def test_first_new_once_scope_POSIX_original_resources_and_selected_failure_retention(self):
        c = control.context(); run = worker.RUN_PREFIX + '20261105T120000Z'; command = control.phase_command(c, run)
        prepared = dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED', target_key=worker.KEY, signature=c['signature'],
            prefix=worker.TARGET['prefix'], interval=worker.TARGET['interval'], complete_account_nodes=list(control.NODES),
            account_reconciled_for_allowed_nodes=True, worker_reobserves_and_holds_resources=True, expected_count=None,
            startup_order=worker.STARTUP_ORDER, allowed_nodes=['node002'], run_id=run, command=command,
            prepared_at_epoch=control.time.time())
        with patch.object(control, 'reservation_snapshot', return_value=[]): argv = control.submission_argv(c, prepared)
        for flag, expected in (('--cpu', '12'), ('--ram-mb', '65536'), ('--max-auto-retry', '0'), ('--allowed-node', 'node002')):
            self.assertEqual(argv[argv.index(flag) + 1], expected)
        self.assertIn('--protect-from-auto-eviction', argv); self.assertNotIn('\\', command)
        self.assertEqual(control.TARGET_SOURCE, control.protocol.TARGET_SOURCE)
        coordinate = dict(prefix=worker.TARGET['prefix'], re=control.re)
        exec(next(line for line in control.TARGET_SOURCE.splitlines() if line.startswith('coordinate=')), coordinate)
        self.assertEqual(coordinate['coordinate'], c['coordinate'])
        tree = ast.parse(Path(control.__file__).read_text(encoding='utf-8'), feature_version=(3, 10))
        self.assertFalse(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == 'protocol'
            and node.func.attr in ('prepare', 'submit', 'main') for node in ast.walk(tree)))
        session = Mock(); session.selected_gateway = 'GPU2'
        session.login.return_value = SimpleNamespace(returncode=1, stdout='new lower2 partial', stderr='bounded failure')
        manager = Mock(); manager.__enter__ = Mock(return_value=session); manager.__exit__ = Mock(return_value=False)
        value = control.read_record(c['config'].relative_to(control.LOCAL))
        with patch.object(control, 'require_reviews'), patch.object(control, 'definition', return_value=value), \
                patch.object(control, 'require_unattempted'), patch.object(control, 'save'), \
                patch.object(control.protocol.retained, 'save') as retained, \
                patch.object(control.access, 'KeyObservationSession', return_value=manager), \
                patch.object(control.subprocess, 'run') as cli:
            with self.assertRaisesRegex(RuntimeError, 'no later remote or queue or replay'): control.prepare(c)
            self.assertEqual(session.login.call_count, 1); session.node.assert_not_called(); cli.assert_not_called()
            retained.assert_called_once_with(c, 'preinstall_target', dict(selected_gateway='GPU2', returncode=1,
                stdout='new lower2 partial', stderr='bounded failure'))

    def test_first_real_Popen_boundary_uses_exact_new_binding_without_real_IO_or_process(self):
        value = control.read_record(control.context()['config'].relative_to(control.LOCAL))
        env, written, _, launch, source = real_core_with_mock_IO()
        command_node = next(node for node in ast.parse(source).body
            if isinstance(node, ast.FunctionDef) and node.name == 'solver_command')
        env['v3'].PYTHON_BIN = Path('/retained/python')
        exec(compile(ast.Module(body=[command_node], type_ignores=[]), '<unchanged retained solver_command>', 'exec'), env)
        env['engine'].check_interrupted = Mock()
        env['solver_environment'] = Mock(return_value={'PYTHONDONTWRITEBYTECODE': '1'})
        launch.side_effect = BeforeSolverBoundary('stop at actual Popen call without creating a process')
        locks = SimpleNamespace(close=Mock(), fds=(21, 22, 23))
        streams = [Mock(), Mock()]
        with patch.object(Path, 'mkdir'), patch.object(Path, 'open', side_effect=streams) as opened:
            with self.assertRaisesRegex(BeforeSolverBoundary, 'actual Popen call'):
                env['run_science'](Path('/synthetic'), Path('/retained/solver.py'), value,
                    worker.RUN_PREFIX + '20261105T120001Z', 't91002', 'node003', list(range(12)), list(range(24)), locks)
        launch.assert_called_once(); args, kwargs = launch.call_args
        self.assertEqual(float(next(item.split('=', 1)[1] for item in args[0] if item.startswith('--upper='))), .990625)
        self.assertIn(worker.TARGET['prefix'], args[0][-1])
        self.assertEqual(kwargs['pass_fds'], locks.fds)
        self.assertEqual((kwargs['stdout'], kwargs['stderr']), tuple(streams))
        self.assertEqual(opened.call_count, 2)
        for stream in streams: stream.close.assert_called_once()
        locks.close.assert_called_once()
        receipt = next(item for path, item in written if path.name == 'receipt.json')
        self.assertIsNone(receipt['preceding_comparison_task'])
        self.assertEqual(receipt['failed_parent']['task_id'], 't28714')
        self.assertEqual(receipt['scientific_binding']['scalar']['source_record'], worker.RELEASE)


if __name__ == '__main__': unittest.main()
