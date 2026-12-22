"""New joint controller metadata/input contracts; no actual remote operations."""
import ast
import copy
import importlib.util
import json
from pathlib import Path
import unittest

SOURCE=Path(__file__).resolve().parents[1]/'scripts/revision/prepare_submit_stage2_epa_joint792_inference_once_20261205_r1.py'
SPEC=importlib.util.spec_from_file_location('new_joint792_controller',SOURCE)
controller=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(controller)
worker=controller.worker


def synthetic_records():
    tasks=dict(normal='t30919',l1_fault='t39084',l2_fault='t99999')
    binding=dict(schema=worker.NAME+'_inputs',coverage_main_record='logs/synthetic-three-main.json',
        coverage_independent_record='logs/synthetic-three-independent.json',
        inputs={role:dict(task_id=tasks[role],source_directory=path,acceptance_record='logs/synthetic-'+role+'.json')
            for role,path in worker.definition()['inputs'].items()})
    main=dict(main='PASS',items=[dict(role=role,task_id=r['task_id'],source_directory=r['source_directory']) for role,r in binding['inputs'].items()])
    return {controller.ACCEPTANCE:binding,binding['coverage_main_record']:main,
        binding['coverage_independent_record']:dict(independent='PASS',accepted_task_ids=list(tasks.values()))}


class JointControllerContracts(unittest.TestCase):
    def test_new_source_and_runtime_adapter_contract(self):
        ast.parse(SOURCE.read_text(encoding='utf-8'),feature_version=(3,10))
        self.assertEqual(set(worker.modules()),{'mathematical_core'})
        self.assertEqual(set(worker.source_bindings_expected()),{'mathematical_core'})
        self.assertNotIn('time.time()-facts',SOURCE.read_text(encoding='utf-8'))

    def test_three_real_acceptance_identities_required(self):
        records=synthetic_records()
        binding,body=controller.accepted_bindings(records.__getitem__,lambda p:True)
        self.assertEqual(json.loads(body),binding)
        bad=copy.deepcopy(records);bad[controller.ACCEPTANCE]['inputs']['l2_fault']['task_id']=None
        with self.assertRaisesRegex(ValueError,'actual accepted'):
            controller.accepted_bindings(bad.__getitem__,lambda p:True)
        bad=copy.deepcopy(records);bad['logs/synthetic-three-independent.json']['accepted_task_ids'][-1]='t1'
        with self.assertRaisesRegex(RuntimeError,'identities'):
            controller.accepted_bindings(bad.__getitem__,lambda p:True)
        with self.assertRaisesRegex(RuntimeError,'record absent'):
            controller.accepted_bindings(records.__getitem__,lambda p:False)

    def test_exact20_dependencies_and_small_new_three_member_install(self):
        inputs=controller.required_inputs()
        self.assertEqual(len(inputs),20)
        self.assertEqual(len({r['path'] for r in inputs.values()}),20)
        self.assertEqual(sum(r['kind']=='array' for r in inputs.values()),12)
        self.assertFalse(any('nominal_owner_join' in r['path'] for r in inputs.values()))
        records=synthetic_records();_,body=controller.accepted_bindings(records.__getitem__,lambda p:True)
        wire,inventory=controller.members(body)
        self.assertLessEqual(len(wire),65536)
        self.assertEqual([r['name'] for r in inventory],[worker.NAME+'.py',worker.NAME+'.json','accepted_inputs.json'])

    def test_fixed_resource_and_cleanup_collection_scope(self):
        item=controller.descriptor('node003')
        self.assertEqual((item['cpu_cores'],item['ram_mb'],item['allowed_nodes'],item['max_auto_retry']),(1,4096,['node003'],0))
        self.assertIn('timeout 3600s',item['cmd'])
        with self.assertRaisesRegex(ValueError,'approved CPU'):controller.descriptor('node007')
        tree=ast.parse(SOURCE.read_text(encoding='utf-8'))
        main=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main')
        final=next(n.finalbody for n in main.body if isinstance(n,ast.Try))
        self.assertTrue(any(isinstance(n,ast.For) and ast.unparse(n.iter)=='access.PASSWORD_ENVIRONMENTS' for n in final))
        collect=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='collect')
        self.assertNotIn('_intervals.csv',ast.unparse(collect))
        self.assertNotIn('.npy',ast.unparse(collect))


class ReviewRecordBindingContracts(unittest.TestCase):
    def test_actual_review_record_fields_are_accepted(self):
        # This reads only the actual local review/test/configuration metadata.
        # It does not invoke installation, admission, scientific code or a CLI.
        review=controller.read('logs/'+worker.NAME+'_independent_review.json')
        self.assertEqual((review['independent'],review['worker'],review['config']),
            ('PASS',controller.WORKER,controller.CONFIG))
        controller.require_reviews()

    def test_unobserved_alias_fields_do_not_replace_actual_record_fields(self):
        path='logs/'+worker.NAME+'_independent_review.json'
        review=copy.deepcopy(controller.read(path))
        review['reviewed_worker']=review.pop('worker')
        review['reviewed_config']=review.pop('config')
        reader=lambda p:review if p==path else controller.read(p)
        with self.assertRaisesRegex(RuntimeError,'new joint worker/config/controller reviews'):
            controller.require_reviews(reader)


if __name__=='__main__':unittest.main()
