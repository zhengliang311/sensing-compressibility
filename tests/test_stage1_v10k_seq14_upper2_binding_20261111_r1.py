"""FIRST3: the new upper identity, actual predecessor records and unchanged entry binding."""
import ast
import base64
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
NAME = 'stage1_v10k_seq14_upper2_20261111_r1'
CONTROLLER = 'prepare_submit_stage1_v10k_seq14_upper2_once_20261111_r1'
PROTOCOL = 'prepare_submit_stage1_v10k_seq20_lower2_verifiedfirst_once_20261101_r1'
ORIGINAL_ENV = dict(SLEPC_DIR='/original/slepc', LD_LIBRARY_PATH='/original/slepc/lib:/original/petsc/lib',
    PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='12')


def load_module(name):
    spec = importlib.util.spec_from_file_location(name, REVISION / (name + '.py'))
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def protocol_mock():
    value = types.ModuleType(PROTOCOL)
    value.LOCAL, value.ENV, value.RETAINED_UNKNOWN_NODES = ROOT, dict(ORIGINAL_ENV), ()
    value.ACCOUNT_SOURCE, value.ACCOUNT_STDOUT_LIMIT = 'ACCOUNT', 262144
    value.TARGET_SOURCE, value.INSTALL_SOURCE, value.NODE_SOURCE = 'TARGET', 'NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY', 'NODE'
    value.access = types.SimpleNamespace(PASSWORD_ENVIRONMENTS=('GPU2_PASSWORD','GPU1_PASSWORD','LINUX311_PASSWORD','HPC_PASSWORD'))
    value.records, value.admission = types.SimpleNamespace(CLI='unused.cmd'), types.SimpleNamespace()
    for name in ('save','load','request','reservation_snapshot','reserved_nodes','require_unattempted'):
        setattr(value,name,Mock(side_effect=AssertionError('unmocked operational call: '+name)))
    return value


class NewUpperBinding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worker = load_module(NAME)
        with patch.dict(sys.modules,{NAME:cls.worker,PROTOCOL:protocol_mock()}):
            cls.controller = load_module(CONTROLLER)
        cls.config = json.loads((ROOT/'configs'/(NAME+'.json')).read_text(encoding='utf-8'))

    def test_01_actual_accepted_lower_and_diagnostic_cut_records(self):
        w,c = self.worker,self.controller
        self.assertEqual(c.definition(c.context()),self.config)
        self.assertEqual(w.BINDING['accepted_lower']['task_id'],'t30918')
        self.assertEqual(w.BINDING['diagnostic_cut']['task_id'],'t30929')
        self.assertEqual(w.BINDING['real_cut']['accepted_left_max'],0.9218595916072397)
        self.assertEqual(w.BINDING['real_cut']['historical_right_min'],0.9219279644261584)
        original_read=c.read_record
        for path,field,value in (
                (w.BINDING['accepted_lower']['main_record'],'scientific_acceptance',False),
                (w.BINDING['diagnostic_cut']['main_record'],'new_upper_expected_count',44),
                (w.BINDING['diagnostic_cut']['main_record'],'actual_new_lower_upper_join_observed',True)):
            with self.subTest(field=field):
                def changed_read(requested):
                    record=original_read(requested)
                    if str(requested)==path:
                        target=record['seq14_cut'] if 'seq14_cut' in record else record
                        target[field]=value
                    return record
                with patch.object(c,'read_record',side_effect=changed_read):
                    with self.assertRaises(RuntimeError):c.definition(c.context())

    def test_02_new_identity_has_no_derived_count_or_old_run_replay(self):
        w=self.worker; config=self.config
        w.validate_definition(config)
        self.assertEqual(config['interval'],[0.921875,0.925])
        self.assertEqual(config['child_index'],2)
        self.assertEqual(config['dependency_prefix'],'all4_w10_09187500_09218750_recert_r3')
        self.assertIsNone(config['expected_count'])
        self.assertFalse(config['scientific_binding']['real_cut']['new_right_neighbor_observed'])
        self.assertEqual(config['cpu_resource_policy'],'human_authorized_measured_cpu_pool_20261016_r3')
        for field,value in (('interval',[0.91875,0.921875]),('expected_count',44),('dependency_prefix',w.FAILED['prefix'])):
            changed=copy.deepcopy(config);changed[field]=value
            with self.assertRaises(RuntimeError):w.validate_definition(changed)
        contract=('allocated_logical_cpus','scientific_physical_cores','memory_gib','minimum_live_available_memory_gib',
            'load_is_independent_veto','walltime_seconds','watchdog_seconds','heartbeat_seconds','tol','residual_gate',
            'cpu_resource_policy','max_parallel_jobs','max_jobs_per_node')
        core=types.SimpleNamespace(SETTINGS={k:config[k] for k in contract},ORIGINAL_FILES=config['original_files'],
            v3=types.SimpleNamespace(EXPECTED_HASHES={Path(k):v for k,v in config['scientific_dependencies'].items()}),
            fresh=types.SimpleNamespace(validate_preparation_binding=lambda value:None))
        run=copy.deepcopy(config);run['run_id']=w.RUN_PREFIX+'20261111T000000Z'
        with patch.object(w,'core_module',return_value=core):
            self.assertEqual(w.validate_work_order(run),run['run_id'])
            run['run_id']=w.BINDING['accepted_lower']['run_id']
            with self.assertRaises(RuntimeError):w.validate_work_order(run)

    def test_03_three_member_wire_and_original_numeric_entry_environment(self):
        w,c=self.worker,self.controller
        run=copy.deepcopy(self.config);run['run_id']=w.RUN_PREFIX+'20261111T000000Z'
        source=(REVISION/w.WORKER_NAME).read_bytes();solver=(REVISION/w.SOLVER_NAME).read_bytes()
        ast.parse(source,feature_version=(3,10));ast.parse(solver,feature_version=(3,10))
        ast.parse((REVISION/(CONTROLLER+'.py')).read_text(encoding='utf-8'),feature_version=(3,10))
        body=(json.dumps(run,sort_keys=True,allow_nan=False)+'\n').encode()
        wire=json.dumps([dict(name=name,bytes=len(data),body_base64=base64.b64encode(data).decode('ascii'))
            for name,data in ((w.WORKER_NAME,source),(w.SOLVER_NAME,solver),('configs/target.json',body))]).encode('ascii')
        self.assertLessEqual(len(wire),65536)
        command=c.phase_command(c.context(),run['run_id'])
        self.assertNotIn('\\',command);self.assertEqual(shlex.split(command)[:3],['timeout','86400s','env'])
        self.assertEqual(c.ENV,ORIGINAL_ENV);self.assertNotIn('inner-true-residual',command)
        def functions(body):
            return {node.name:ast.dump(node,include_attributes=False) for node in ast.parse(body).body if isinstance(node,ast.FunctionDef)}
        current=functions(solver)
        previous=functions((REVISION/'stage1_v10k_seq14_lower2_counted_entry_20261110_r1.py').read_text(encoding='utf-8'))
        for name in ('validate_count_metadata','execute'):self.assertEqual(current[name],previous[name])


if __name__=='__main__':unittest.main()
