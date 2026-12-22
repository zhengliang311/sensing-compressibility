"""New controller contracts; synthetic acceptance records, no remote or CLI."""
import ast
import copy
import importlib.util
import json
from pathlib import Path
import unittest


SOURCE=Path(__file__).resolve().parents[1]/'scripts/revision/prepare_submit_stage2_epa_l2_fault_join_once_20261205_r1.py'
SPEC=importlib.util.spec_from_file_location('l2_new_join_controller',SOURCE)
controller=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(controller)
worker=controller.worker


def synthetic_records():
    items=[dict(batch=b,task_id='t'+str(90000+i),node='node001',owners=n,group=0,stored_record=b+'.verified.json')
        for i,(b,_,n) in enumerate(worker.BATCH_ROWS)]
    binding=dict(state=worker.ACCEPTED_STATE,case=worker.CASE,owner_plan_task='t39085',pilot_task='t38232',
        coverage_main_record='logs/synthetic-main.json',coverage_independent_record='logs/synthetic-independent.json',
        groups=[dict(main_record='logs/prior-main.json',independent_record='logs/prior-independent.json',
            stored_record_prefix='logs/synthetic-stored.')],items=items)
    records={controller.ACCEPTANCE:binding,
        binding['coverage_main_record']:dict(main='PASS',items=[{k:r[k] for k in ('batch','task_id','node','owners')} for r in items]),
        binding['coverage_independent_record']:dict(independent='PASS',accepted_task_ids=[r['task_id'] for r in items])}
    for row in items:
        records['logs/synthetic-stored.'+row['stored_record']]=dict(state='PASS_ORIGINAL_L2_BATCH_STORED_STATISTICS_ONLY',
            task_id=row['task_id'],batch=row['batch'],node=row['node'],checked_direct_owners=row['owners'],
            checked_daily_columns=2*row['owners'],owner_plan_task='t39085',original_random_weight_denominator=99,
            future_read=False,stored_daily_counts_exact=True,stored_fault_minus_normal_exact=True,
            original_column_ownership_equal=True,leverage_kept_separate=True)
    return records


class ControllerContracts(unittest.TestCase):
    def test_full_source_and_both_remote_sources_parse(self):
        ast.parse(SOURCE.read_text(encoding='utf-8'),feature_version=(3,10))
        ast.parse(controller.NODE,feature_version=(3,10))
        ast.parse(controller.ACCEPT_INSTALL,feature_version=(3,10))

    def test_full245_main_independent_stored_metadata_binding(self):
        records=synthetic_records()
        accepted,body=controller.accepted_bindings(records.__getitem__,lambda p:True)
        self.assertEqual(len(accepted['items']),245)
        self.assertLessEqual(len(body),65536)
        self.assertEqual(json.loads(body),accepted)
        partial=copy.deepcopy(records);partial[controller.ACCEPTANCE]['items']=partial[controller.ACCEPTANCE]['items'][:-2]
        with self.assertRaisesRegex(ValueError,'all245'):
            controller.accepted_bindings(partial.__getitem__,lambda p:True)

    def test_missing_group_or_unaccepted_identity_stops(self):
        records=synthetic_records()
        with self.assertRaisesRegex(RuntimeError,'evidence reference absent'):
            controller.accepted_bindings(records.__getitem__,lambda p:False)
        records['logs/synthetic-independent.json']['accepted_task_ids'][-1]='t1'
        with self.assertRaisesRegex(RuntimeError,'independent245'):
            controller.accepted_bindings(records.__getitem__,lambda p:True)
        records=synthetic_records();first=records[controller.ACCEPTANCE]['items'][0]
        records['logs/synthetic-stored.'+first['stored_record']]['original_column_ownership_equal']=False
        with self.assertRaisesRegex(RuntimeError,'stored acceptance'):
            controller.accepted_bindings(records.__getitem__,lambda p:True)

    def test_all_actual_input_files_are_included_not_just_directories(self):
        inputs=controller.input_specs(worker)
        self.assertEqual(len(inputs),1486)
        self.assertEqual(len({r['path'] for r in inputs.values()}),1486)
        for batch,_,n in worker.BATCH_ROWS:
            for suffix in ('complete','columns','model_sse','matched_reference_sse','valid_count','day_start_us'):
                self.assertIn(batch+'_'+suffix,inputs)
            self.assertEqual(inputs[batch+'_model_sse']['max_bytes'],365*2*n*8+65536)
        self.assertEqual(inputs['helper']['path'],str(worker.HELPER_SOURCE))
        self.assertFalse(any('2023' in r['path'] or '2024' in r['path'] for r in inputs.values()))

    def test_fixed_resource_descriptor_and_source_install_bound(self):
        item=controller.descriptor('node003')
        self.assertEqual((item['cpu_cores'],item['ram_mb'],item['allowed_nodes'],item['max_auto_retry']),(1,4096,['node003'],0))
        self.assertIn('timeout 900s',item['cmd'])
        self.assertIn('--write',item['cmd'])
        with self.assertRaisesRegex(ValueError,'approved node'):controller.descriptor('node007')
        wire,inventory=controller.members()
        self.assertLessEqual(len(wire),65536)
        self.assertEqual([r['name'] for r in inventory],[worker.NAME+'.py',worker.NAME+'.json'])

    def test_four_variable_cleanup_and_no_automatic_retry_in_source(self):
        tree=ast.parse(SOURCE.read_text(encoding='utf-8'))
        main=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main')
        final=next(n.finalbody for n in main.body if isinstance(n,ast.Try))
        self.assertTrue(any(isinstance(n,ast.For) and ast.unparse(n.iter)=='access.PASSWORD_ENVIRONMENTS' for n in final))
        self.assertTrue(any(isinstance(n,ast.Call) and ast.unparse(n.func)=='os.environ.pop' for n in ast.walk(ast.Module(body=final,type_ignores=[]))))
        source=SOURCE.read_text(encoding='utf-8')
        self.assertIn("'--max-auto-retry','0'",source)
        self.assertIn("SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0'",source)


class ClockDomainContracts(unittest.TestCase):
    def facts(self):
        inputs=controller.input_specs(worker);kinds={}
        for row in inputs.values():kinds[row['kind']]=kinds.get(row['kind'],0)+1
        return dict(state='ALL245_L2_JOIN_INPUT_RUNTIME_RESOURCE_ONLY',node='node003',case=worker.CASE,uid=1004,gid=1008,
            runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1'),source_bindings=worker.source_bindings_expected(),
            input_count=len(inputs),input_kinds=kinds,accepted_batches=245,accepted_new_owners=7782,
            resource_ready=True,all_required_files_ready=True,arrays_read=False,scientific_execution=False,capacity_reserved=False)

    def test_remote_epoch_offset_does_not_reject_local_fresh_capture(self):
        facts=self.facts()
        for remote_epoch in (2000000000.,1000000.):
            facts['captured_epoch']=remote_epoch
            controller.check_admission(facts,'node003',9.435)

    def test_local120second_limit_and_resource_gate_are_unchanged(self):
        facts=self.facts();facts['captured_epoch']=2000000000.
        with self.assertRaisesRegex(RuntimeError,'live-resource admission'):
            controller.check_admission(facts,'node003',120.001)
        facts['resource_ready']=False
        with self.assertRaisesRegex(RuntimeError,'live-resource admission'):
            controller.check_admission(facts,'node003',9.435)


if __name__=='__main__':unittest.main()
