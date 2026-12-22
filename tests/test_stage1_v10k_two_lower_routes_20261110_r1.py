"""First focused tests for the two new lower-only routes; no science or remote calls."""
import ast
import copy
import importlib.util
import json
from pathlib import Path
import shlex
import sys
import types
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
REVISION = ROOT / 'scripts/revision'
PROTOCOL = 'prepare_submit_stage1_v10k_seq20_lower2_verifiedfirst_once_20261101_r1'
ROWS = (
    ('8', 'stage1_v10k_seq8_inner_lower3_20261110_r1',
        'prepare_submit_stage1_v10k_seq8_inner_lower3_once_20261110_r1'),
    ('14', 'stage1_v10k_seq14_lower2_20261110_r1',
        'prepare_submit_stage1_v10k_seq14_lower2_once_20261110_r1'),
)
ORIGINAL_ENV = dict(SLEPC_DIR='/original/slepc', LD_LIBRARY_PATH='/original/slepc/lib:/original/petsc/lib',
    PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='12')


def load_module(name):
    spec = importlib.util.spec_from_file_location(name, REVISION / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def protocol_mock():
    value = types.ModuleType(PROTOCOL)
    value.LOCAL = ROOT
    value.ENV = dict(ORIGINAL_ENV)
    value.RETAINED_UNKNOWN_NODES = ()
    value.ACCOUNT_SOURCE, value.ACCOUNT_STDOUT_LIMIT = 'ACCOUNT', 262144
    value.TARGET_SOURCE, value.INSTALL_SOURCE, value.NODE_SOURCE = 'TARGET', 'NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY', 'NODE'
    value.access = types.SimpleNamespace(PASSWORD_ENVIRONMENTS=('GPU2_PASSWORD','GPU1_PASSWORD','LINUX311_PASSWORD','HPC_PASSWORD'))
    value.records = types.SimpleNamespace(CLI='unused.cmd')
    value.admission = types.SimpleNamespace()
    for name in ('save','load','request','reservation_snapshot','reserved_nodes','require_unattempted'):
        setattr(value, name, Mock(side_effect=AssertionError('unmocked operational call: '+name)))
    return value


class NewLowerRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = []
        for seq, name, controller_name in ROWS:
            worker = load_module(name)
            with patch.dict(sys.modules, {name: worker, PROTOCOL: protocol_mock()}):
                controller = load_module(controller_name)
            config = json.loads((ROOT / 'configs' / (name+'.json')).read_text(encoding='utf-8'))
            cls.rows.append((seq, worker, controller, config))

    def test_01_exact_lower_only_bindings_and_original_resources(self):
        for seq, worker, controller, config in self.rows:
            with self.subTest(sequence=seq):
                worker.validate_definition(config)
                self.assertEqual(controller.definition(controller.context()), config)
                self.assertEqual(config['interval'], [.9875,.9890625] if seq=='8' else [.91875,.921875])
                self.assertEqual(config['scientific_binding']['failed_parent']['task_id'], 't30819' if seq=='8' else 't30639')
                self.assertEqual(config['watchdog_seconds'],82800)
                self.assertEqual(config['memory_gib'],64)
                self.assertEqual(config['minimum_live_available_memory_gib'],96)
                self.assertEqual(config['tol'],1e-9)
                self.assertEqual(config['residual_gate'],1e-7)
                self.assertEqual(config['scientific_physical_cores'],12)
                self.assertEqual(config['allocated_logical_cpus'],24)
                for field, value in (('interval',config['scientific_binding']['bisection']['upper_interval']),
                        ('expected_count',87),('parent_prefix','unrelated_parent')):
                    changed=copy.deepcopy(config);changed[field]=value
                    with self.assertRaises(RuntimeError):worker.validate_definition(changed)
                changed=copy.deepcopy(config);changed['scientific_binding']['real_cut']['accepted_left_max']=0
                with self.assertRaises(RuntimeError):worker.validate_definition(changed)

    def test_02_posix_command_environment_separation_and_real_wire_bound(self):
        for seq, worker, controller, config in self.rows:
            with self.subTest(sequence=seq):
                command=controller.phase_command(controller.context(),worker.RUN_PREFIX+'20261110T000000Z')
                self.assertNotIn('\\',command)
                parts=shlex.split(command)
                self.assertEqual(parts[:3],['timeout','86400s','env'])
                if seq=='8':
                    self.assertEqual(controller.ENV['LD_LIBRARY_PATH'],
                        worker.NEW_LIBRARY.parent.as_posix()+':'+worker.PETSC_LIBRARY.parent.as_posix())
                    self.assertEqual(controller.ENV['SLEPC_DIR'],worker.NEW_SOURCE.as_posix())
                else:
                    self.assertEqual(controller.ENV,ORIGINAL_ENV)
                    self.assertNotIn('inner-true-residual',command)
                    self.assertIn('seq14_upper1',worker.COUNT_REL.as_posix())
                run=copy.deepcopy(config);run['run_id']=worker.RUN_PREFIX+'20261110T000000Z'
                source=(REVISION/worker.WORKER_NAME).read_bytes()
                solver=(REVISION/worker.SOLVER_NAME).read_bytes()
                ast.parse(source,feature_version=(3,10));ast.parse(solver,feature_version=(3,10))
                body=(json.dumps(run,sort_keys=True,allow_nan=False)+'\n').encode()
                members=[dict(name=worker.WORKER_NAME,bytes=len(source)),
                    dict(name=worker.SOLVER_NAME,bytes=len(solver)),dict(name='configs/target.json',bytes=len(body))]
                wire=json.dumps([dict(row,body_base64=controller.base64.b64encode(data).decode('ascii'))
                    for row,data in zip(members,(source,solver,body))]).encode('ascii')
                self.assertLessEqual(len(wire),65536)

    def test_03_new_run_identity_and_old_identity_rejected_before_science(self):
        for seq,worker,controller,config in self.rows:
            with self.subTest(sequence=seq):
                contract_keys=('allocated_logical_cpus','scientific_physical_cores','memory_gib',
                    'minimum_live_available_memory_gib','load_is_independent_veto','walltime_seconds',
                    'watchdog_seconds','heartbeat_seconds','tol','residual_gate','cpu_resource_policy',
                    'max_parallel_jobs','max_jobs_per_node')
                core=types.SimpleNamespace(SETTINGS={key:config[key] for key in contract_keys},
                    ORIGINAL_FILES=config['original_files'],
                    v3=types.SimpleNamespace(EXPECTED_HASHES={Path(key):value for key,value in config['scientific_dependencies'].items()}),
                    fresh=types.SimpleNamespace(validate_preparation_binding=lambda value:None))
                run=copy.deepcopy(config);run['run_id']=worker.RUN_PREFIX+'20261110T000000Z'
                with patch.object(worker,'core_module',return_value=core):
                    self.assertEqual(worker.validate_work_order(run),run['run_id'])
                    run['run_id']=worker.FAILED['run_id']
                    with self.assertRaises(RuntimeError):worker.validate_work_order(run)

    def test_04_local_monotonic_account_age_only(self):
        for _,_,controller,_ in self.rows:
            with patch.object(controller.time,'monotonic',return_value=220.0),patch.object(controller.time,'time',side_effect=AssertionError('remote wall-clock comparison')):
                controller.require_fresh_account_window(100.0)
                for start in (99.999,220.001):
                    with self.assertRaises(RuntimeError):controller.require_fresh_account_window(start)

    def test_05_first_failed_request_stops_before_install_or_next_request(self):
        for seq,worker,controller,config in self.rows:
            with self.subTest(sequence=seq):
                context=controller.context()
                context['base']=ROOT/'logs'/('__unit_only_unattempted_seq'+seq)
                session=Mock()
                manager=Mock();manager.__enter__=Mock(return_value=session);manager.__exit__=Mock(return_value=False)
                with patch.object(controller,'require_reviews'),patch.object(controller,'require_unattempted'), \
                        patch.object(controller,'definition',return_value=copy.deepcopy(config)), \
                        patch.object(controller,'save') as saved, \
                        patch.object(controller,'request',side_effect=RuntimeError('selected request failed')) as request, \
                        patch.object(controller.access,'KeyObservationSession',return_value=manager,create=True):
                    with self.assertRaisesRegex(RuntimeError,'selected request failed'):controller.prepare(context)
                    self.assertEqual(request.call_count,1)
                    self.assertEqual(request.call_args.args[2],'preinstall_target')
                    self.assertEqual(saved.call_count,2)
                    session.hpc.exec_command.assert_not_called()

    def test_06_retained_numeric_functions_unchanged(self):
        pairs=(
            ('stage1_v10k_seq8_inner_lower3_solve_20261110_r1.py',
                'stage1_v10k_seq8_inner_true_residual_solve_20261109_r1.py',
                ('actual_runtime_binding','inner_evidence_from_own_stdout','solve_interval')),
            ('stage1_v10k_seq14_lower2_counted_entry_20261110_r1.py',
                'stage1_v10k_counted_slice_entry_20261106_r1.py',
                ('validate_count_metadata','execute')),
        )
        for new,old,names in pairs:
            def functions(path):
                tree=ast.parse((REVISION/path).read_text(encoding='utf-8'))
                return {node.name:ast.dump(node,include_attributes=False) for node in tree.body if isinstance(node,ast.FunctionDef)}
            current,previous=functions(new),functions(old)
            for name in names:self.assertEqual(current[name],previous[name],new+':'+name)


if __name__=='__main__':unittest.main()
