"""FIRST4: real retained receipt-to-Popen path and the exact t30933 continuation."""
import ast
import base64
import copy
import importlib.util
import json
from pathlib import Path
import signal
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
REVISION = ROOT / 'scripts/revision'
NAME = 'stage1_v10k_seq14_upper2_20261112_r1'
OLD_NAME = 'stage1_v10k_seq14_upper2_20261111_r1'
CONTROLLER = 'prepare_submit_stage1_v10k_seq14_upper2_once_20261112_r1'
PROTOCOL = 'prepare_submit_stage1_v10k_seq20_lower2_verifiedfirst_once_20261101_r1'
FRESH_NAME = 'stage1_v10k_seq17_half2_freshcore_worker_20261016'
CORE_NAME = 'stage1_v10k_released_targets_verifiedfirst_20261026_r1'


def load_module(name):
    spec = importlib.util.spec_from_file_location(name, REVISION / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def protocol_mock():
    module = types.ModuleType(PROTOCOL)
    module.LOCAL, module.ENV, module.RETAINED_UNKNOWN_NODES = ROOT, {'OMP_NUM_THREADS': '12'}, ()
    module.ACCOUNT_SOURCE, module.ACCOUNT_STDOUT_LIMIT = 'ACCOUNT', 262144
    module.TARGET_SOURCE, module.INSTALL_SOURCE, module.NODE_SOURCE = 'TARGET', 'NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY', 'NODE'
    module.access = types.SimpleNamespace(PASSWORD_ENVIRONMENTS=())
    module.records, module.admission = types.SimpleNamespace(), types.SimpleNamespace()
    for name in ('save', 'load', 'request', 'reservation_snapshot', 'reserved_nodes', 'require_unattempted'):
        setattr(module, name, Mock(side_effect=AssertionError('operational call prohibited: ' + name)))
    return module


class LaunchBoundaryReached(BaseException):
    """Stops at the actual Popen call without starting a process or solver."""


def retained_core():
    fresh = types.ModuleType(FRESH_NAME)
    class Interrupted(Exception):
        pass
    fresh.engine = types.SimpleNamespace(utc_now=lambda: 'TEST_ONLY', ensure_absent=Mock(),
        check_interrupted=Mock(), RunInterruptedError=Interrupted)
    fresh.v3 = types.SimpleNamespace(RESULT_DIR_REL=Path('results'), PYTHON_BIN=Path('/original/python'),
        atomic_json_no_replace=Mock())
    fresh.RESOURCE_POLICY, fresh.SETTINGS = 'human_authorized_measured_cpu_pool_20261016_r3', {}
    for name in ('solver_environment', 'discover_solver', 'validate_compute_chain', 'terminate_science'):
        setattr(fresh, name, Mock(side_effect=AssertionError('science beyond launch boundary: ' + name)))
    with patch.dict(sys.modules, {FRESH_NAME: fresh}), patch.object(sys, 'path', list(sys.path)):
        core = load_module(CORE_NAME)
    core.solver_environment = Mock(return_value={})
    core.terminate_science = Mock()
    return core


class InterfaceContinuation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worker = load_module(NAME)
        with patch.dict(sys.modules, {NAME: cls.worker, PROTOCOL: protocol_mock()}):
            cls.controller = load_module(CONTROLLER)
        cls.config = json.loads((ROOT / 'configs' / (NAME + '.json')).read_text(encoding='utf-8'))
        cls.old_config = json.loads((ROOT / 'configs' / (OLD_NAME + '.json')).read_text(encoding='utf-8'))

    def call_real_core(self, core, folder, config):
        manifest = copy.deepcopy(config)
        manifest['run_id'] = self.worker.RUN_PREFIX + '20261112T000000Z'
        locks = Mock(fds=())
        core.run_science(Path(folder), Path(folder) / 'new_counted_entry.py', manifest,
            manifest['run_id'], 'test-only-task', 'node002', tuple(range(12)), tuple(range(24)), locks)

    def test_01_original_manifest_reproduces_scalar_failure_before_any_launch(self):
        core = retained_core()
        with tempfile.TemporaryDirectory(prefix='seq14_interface_old_', dir=ROOT / 'logs') as folder, \
                patch.object(core.subprocess, 'Popen', side_effect=LaunchBoundaryReached) as launch, \
                patch.object(core.signal, 'getsignal', return_value=signal.SIG_DFL) as get_signal, \
                patch.object(core.signal, 'signal'):
            with self.assertRaisesRegex(KeyError, 'scalar'):
                self.call_real_core(core, folder, self.old_config)
            launch.assert_not_called()
            get_signal.assert_not_called()
            core.v3.atomic_json_no_replace.assert_not_called()
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_02_new_manifest_reaches_actual_Popen_with_truthful_original_receipt(self):
        core = retained_core()
        with tempfile.TemporaryDirectory(prefix='seq14_interface_new_', dir=ROOT / 'logs') as folder, \
                patch.object(core.subprocess, 'Popen', side_effect=LaunchBoundaryReached) as launch, \
                patch.object(core.signal, 'getsignal', return_value=signal.SIG_DFL), \
                patch.object(core.signal, 'signal'):
            with self.assertRaises(LaunchBoundaryReached):
                self.call_real_core(core, folder, self.config)
            launch.assert_called_once()
            command = launch.call_args.args[0]
            self.assertEqual(command[:2], ['taskset', '-c'])
            self.assertIn('--lower=0.921875', command)
            self.assertIn('--upper=' + format(0.925, '.17g'), command)
            self.assertEqual(command[command.index('--tol') + 1], '1e-9')
            self.assertEqual(command[command.index('--max-relative-residual') + 1], '1e-7')
            self.assertEqual(launch.call_args.kwargs['pass_fds'], ())
            writes = {call.args[0].name: call.args[1] for call in core.v3.atomic_json_no_replace.call_args_list}
            self.assertTrue({'intent.json', 'receipt.json', 'claim.json'} <= writes.keys())
            for name in ('intent.json', 'receipt.json', 'claim.json'):
                receipt = writes[name]
                self.assertEqual(receipt['preceding_comparison_task'], 't23151')
                self.assertEqual(receipt['scientific_binding']['diagnostic_cut']['task_id'], 't30929')
                self.assertEqual(receipt['scientific_binding']['accepted_lower']['task_id'], 't30918')
                self.assertFalse(receipt['scientific_binding']['reference_role']['old_modal_comparison_passed'])
                self.assertEqual(receipt['interval'], [0.921875, 0.925])
            self.assertIsNone(writes['exit.json']['solver_returncode'])

    def test_03_fixed_local_binding_math_and_resources_remain_unchanged(self):
        w, c = self.worker, self.controller
        self.assertEqual(c.definition(c.context()), self.config)
        new, old = self.config['scientific_binding'], self.old_config['scientific_binding']
        self.assertEqual({k: v for k, v in new.items() if k != 'scalar'}, old)
        self.assertEqual(new['scalar'], old['historical_scalar'])
        self.assertIsNone(self.config['expected_count'])
        for key in ('original_files', 'scientific_dependencies', 'admission', 'allocated_logical_cpus',
                'scientific_physical_cores', 'memory_gib', 'minimum_live_available_memory_gib',
                'load_is_independent_veto', 'walltime_seconds', 'watchdog_seconds', 'heartbeat_seconds',
                'tol', 'residual_gate', 'cpu_resource_policy', 'max_parallel_jobs', 'max_jobs_per_node'):
            self.assertEqual(self.config[key], self.old_config[key])
        # The old manifest names numerical parent t30639 here, not the new pre-solver failure t30933.
        for field, value in (('expected_count', 44), ('failed_previous_attempt', self.old_config['failed_previous_attempt'])):
            changed = copy.deepcopy(self.config); changed[field] = value
            with self.assertRaises(RuntimeError): w.validate_definition(changed)
        def functions(path):
            return {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(path.read_text(encoding='utf-8')).body
                if isinstance(n, ast.FunctionDef)}
        current = functions(REVISION / w.ENTRY_NAME)
        previous = functions(REVISION / 'stage1_v10k_seq14_upper2_counted_entry_20261111_r1.py')
        for name in ('validate_count_metadata', 'execute'):
            self.assertEqual(current[name], previous[name])
        manifest = dict(self.config, run_id=w.RUN_PREFIX + '20261112T000000Z')
        data = ((w.WORKER_NAME, (REVISION / w.WORKER_NAME).read_bytes()),
            (w.ENTRY_NAME, (REVISION / w.ENTRY_NAME).read_bytes()),
            ('configs/target.json', (json.dumps(manifest, sort_keys=True, allow_nan=False) + '\n').encode()))
        wire = json.dumps([dict(name=name, bytes=len(body), body_base64=base64.b64encode(body).decode('ascii'))
            for name, body in data]).encode('ascii')
        self.assertLessEqual(len(wire), 65536)

    def test_04_only_exact_prior_failed_task_is_reconciled_and_exit_is_required(self):
        c, w = self.controller, self.worker
        old = c.read_record(w.INTERFACE_FAILURE['receipt'])
        prior = dict(id='t30933', node='node002', status='failed', exit_code=1,
            signature=old['signature'], cmd=old['command'], cwd=c.ROOT, cpu_cores=12, ram_mb=65536,
            allowed_nodes=['node002'], max_auto_retry=0, backend_finished_at=1794402246.0,
            exit_status_path='/tmp/test-only-t30933.status', exit_status_token='TEST_ONLY_TOKEN')
        with tempfile.TemporaryDirectory(prefix='seq14_interface_queue_', dir=ROOT / 'logs') as folder:
            records = types.SimpleNamespace(STATE=Path(folder), queue_tasks=Mock(return_value=[prior]))
            context = dict(c.context(), base=Path(folder) / 'new-dispatch')
            with patch.object(c, 'records', records):
                self.assertEqual(c.require_unattempted(context), prior)
                for change in ({'status': 'running'}, {'exit_code': 0}, {'id': 't-unreviewed'},
                        {'cmd': old['command'] + ' --changed'}, {'exit_status_token': None}):
                    records.queue_tasks.return_value = [dict(prior, **change)]
                    with self.assertRaises(RuntimeError): c.require_unattempted(context)
                records.queue_tasks.return_value = [prior, dict(prior, id='t-other-coordinate-attempt')]
                with self.assertRaises(RuntimeError): c.require_unattempted(context)
                records.queue_tasks.return_value = []
                with self.assertRaises(RuntimeError): c.require_unattempted(context)
        facts = dict(observed=[dict(original_exit_code=1)])
        with patch.object(c.admission, 'exits_eligible', create=True, return_value=True) as eligible:
            result = c.validate_failed_exit(prior, facts)
            self.assertEqual(result['task_id'], 't30933')
            self.assertEqual(result['exit_status_token'], prior['exit_status_token'])
            self.assertFalse(result['solver_launched'])
            self.assertEqual(eligible.call_args.args[0], 'node002')
            self.assertEqual(eligible.call_args.args[1][0]['exit_status_token'], prior['exit_status_token'])
            with self.assertRaises(RuntimeError): c.validate_failed_exit(prior, dict(observed=[dict(original_exit_code=0)]))
        with patch.object(c.admission, 'exits_eligible', create=True, return_value=False):
            with self.assertRaises(RuntimeError): c.validate_failed_exit(prior, facts)


if __name__ == '__main__': unittest.main()
