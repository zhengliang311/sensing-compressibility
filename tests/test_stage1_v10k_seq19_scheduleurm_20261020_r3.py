"""First fixed seq19 Scheduleurm cases; fake installed libraries, no real science."""
import ast
import copy
import importlib.util
import json
from pathlib import Path
import shlex
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import prepare_submit_stage1_v10k_seq19_scheduleurm_once_20261020_r3 as control


def config():return json.loads((ROOT/'configs/stage1_v10k_seq19_scheduleurm_20261020_r3.json').read_text())


def fake_worker():
    value=config();nodes=tuple(f'node{i:03d}' for i in range(1,7))
    keys=('allocated_logical_cpus','scientific_physical_cores','memory_gib','minimum_live_available_memory_gib',
        'load_is_independent_veto','walltime_seconds','watchdog_seconds','heartbeat_seconds','tol','residual_gate',
        'cpu_resource_policy','max_parallel_jobs','max_jobs_per_node')
    engine=SimpleNamespace(CPU_NODES=nodes)
    v3=SimpleNamespace(DirectRunError=RuntimeError,EXPECTED_HASHES={Path(key):item for key,item in value['scientific_dependencies'].items()},
        PYTHON_BIN=Path(control.PYTHON),SOLVER_BUNDLE_NAME='stage1_slepc_spectrum_slice.py')
    fresh=SimpleNamespace(engine=engine,v3=v3,RESOURCE_POLICY=value['cpu_resource_policy'],SETTINGS={key:value[key] for key in keys},
        validate_preparation_binding=lambda facts:None,solver_environment=lambda *args:None,
        discover_solver=lambda *args:None,validate_compute_chain=lambda *args:None,terminate_science=lambda *args:None)
    path=ROOT/'scripts/revision/stage1_v10k_seq19_scheduleurm_20261020_r3.py'
    spec=importlib.util.spec_from_file_location('new_seq19_under_test',path)
    module=importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules,{'stage1_v10k_seq17_half2_freshcore_worker_20261016':fresh}):spec.loader.exec_module(module)
    return module


class NewSeq19(unittest.TestCase):
    def test_fixed_original_target_and_non_recovery_work_order(self):
        worker=fake_worker();value=config();value['run_id']=worker.RUN_ID_PREFIX+'20261020T120000Z'
        self.assertEqual(worker.validate_work_order(value),value['run_id'])
        changed=copy.deepcopy(value);changed['interval']=[.95,.95625]
        with self.assertRaisesRegex(RuntimeError,'work order'):worker.validate_work_order(changed)
        self.assertEqual((worker.PREFIX,worker.INTERVAL),('all4_w10_10000000_10062500_recert_r2',[1.,1.00625]))
        self.assertNotIn('failed_child_job_id',Path(worker.__file__).read_text())
        self.assertEqual(control.validate_local_target()['sequence'],19)

    def test_solver_and_new_source_scope_keep_original_numerics(self):
        worker=fake_worker();root=worker.ROOT;solver=root/worker.NUMERICAL_SNAPSHOT/'scripts/revision/stage1_slepc_spectrum_slice.py'
        argv=worker.solver_command(root,solver,root/'staging'/worker.PREFIX,tuple(range(12)))
        self.assertEqual(argv[argv.index('--tol')+1],'1e-9')
        self.assertEqual(argv[argv.index('--max-relative-residual')+1],'1e-7')
        self.assertIn('--lower=1',argv);self.assertIn('--upper=1.0062500000000001',argv)
        self.assertEqual(argv[argv.index('--subset')+1],'L1+L2+L3+L4')
        for source in (control.INSTALL,control.NODE,control.ACCOUNT_SOURCE):ast.parse(source,feature_version=(3,10))
        ast.parse(Path(worker.__file__).read_bytes(),feature_version=(3,10))
        self.assertIn('legacy_snapshot',control.ACCOUNT_SOURCE)

    def test_first_failed_account_capture_is_retained_before_no_install(self):
        saves=[]
        class Session:
            selected_gateway='GPU2'
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def login(self,*args,**kwargs):return SimpleNamespace(returncode=1,stdout='partial account',stderr='actual error')
        with patch.object(control,'require_unattempted'),patch.object(control,'current_active',return_value=[]), \
             patch.object(control,'save',side_effect=lambda label,value:saves.append((label,value))), \
             patch.object(control.access,'KeyObservationSession',return_value=Session()):
            with self.assertRaisesRegex(RuntimeError,'no later request or replay'):control.prepare()
        self.assertEqual(saves[-1][0],'preinstall_account_target')
        self.assertEqual(saves[-1][1]['stdout'],'partial account')
        self.assertNotIn('installation',[label for label,_ in saves])

    def test_queue_changed_after_account_capture_is_not_inferred_capacity(self):
        facts={'node001':dict(captured_at_epoch=10,processes=[dict(pid=123)])}
        current=[dict(id='t123',node='node001',remote_pids=[123],process_group=123,started_at=11)]
        with self.assertRaisesRegex(RuntimeError,'changed after'):control.reconcile_account([],current,facts)
        current[0]['started_at']=9
        control.reconcile_account([],current,facts)

    def test_sole_submission_intent_and_original_named_entry_new_mode(self):
        run='seq19_10000000_10062500_r2_scheduleurm_20261020T120000Z'
        value=dict(state='SEQ19_PREPARED_NOT_SUBMITTED',run_id=run,prefix=control.PREFIX,interval=[1.,1.00625],
            signature=control.SIGNATURE,allowed_nodes=['node001'],command=control.phase_command(run),account_reconciled=True)
        self.assertEqual(shlex.split(value['command'])[-2:],['--scheduler-task-id','$SCHEDULEURM_TASK_ID'])
        saved=[]
        def failed(*args,**kwargs):
            self.assertEqual(saved[-1],'submission_intent')
            self.assertEqual(kwargs['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'],'0')
            return SimpleNamespace(returncode=1,stdout='',stderr='local queue error')
        with patch.object(control,'require_unattempted'),patch.object(control,'load',return_value=value), \
             patch.object(control,'save',side_effect=lambda label,data:saved.append(label)), \
             patch.object(control.subprocess,'run',side_effect=failed):
            with self.assertRaisesRegex(RuntimeError,'no replay'):control.submit()
        self.assertEqual(saved,['submission_intent','submission_result'])
        import submit_stage1_v10k_remaining_first_children_slurm_20261006_via_gpu2 as original
        with patch.object(control,'main',return_value=0) as main:
            self.assertEqual(original.main(['--scheduleurm-seq19','prepare']),0)
            main.assert_called_once_with(['prepare'])


if __name__=='__main__':unittest.main()
