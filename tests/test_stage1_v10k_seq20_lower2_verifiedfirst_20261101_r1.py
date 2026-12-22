"""FIRST small contracts for only the new seq20 lower2 target delta."""
import ast
import base64
import copy
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

REVISION=Path(__file__).resolve().parents[1]/'scripts/revision'
sys.path.insert(0,str(REVISION))
import stage1_v10k_seq20_lower2_verifiedfirst_20261101_r1 as worker
import prepare_submit_stage1_v10k_seq20_lower2_verifiedfirst_once_20261101_r1 as dispatch


class NewSeq20Lower2Contracts(unittest.TestCase):
    def test_new_actual_lower_scalar_cut_binding_and_no_expected_count(self):
        value=dispatch.definition(dispatch.context());worker.validate_definition(value)
        self.assertEqual(value['target_key'],'seq20_lower2');self.assertEqual(value['interval'],[1.009375,1.0109375])
        self.assertEqual(value['scientific_binding']['accepted_lower']['task_id'],'t23150')
        self.assertEqual(value['scientific_binding']['scalar']['task_id'],'t24650')
        self.assertEqual(value['scientific_binding']['failed_parent']['task_id'],'t24653')
        self.assertIsNone(value['expected_count']);self.assertNotIn('run_id',value)
        binding=value['scientific_binding'];split=binding['bisection']
        self.assertEqual(binding['failed_ancestor']['task_id'],'t22203')
        self.assertLess(abs(split['split']-sum(binding['failed_parent']['interval'])/2),1e-15)
        self.assertEqual(split['upper_interval'],[1.0109375,1.0125]);self.assertFalse(split['shared_midpoint_observed'])
        self.assertIsNone(split['required_child_count']);self.assertTrue(split['lower_first'])
        self.assertEqual(value['child_index'],1);self.assertEqual(value['execution_role'],'failed_child_bisection_lower')
        for altered in (dict(value,expected_count=95),dict(value,target_key='seq20_upper1')):
            with self.assertRaises(RuntimeError):worker.validate_definition(altered)
        altered=copy.deepcopy(value);altered['scientific_binding']['real_cut']['diagnostic_right_min']=1.009375
        with self.assertRaises(RuntimeError):worker.validate_definition(altered)

    def test_new_singleton_command_reservation_and_unknown_node_contract(self):
        c=dispatch.context();run=worker.RUN_PREFIX+'20261101T160000Z'
        value=dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED',target_key=worker.KEY,signature=c['signature'],prefix=worker.TARGET['prefix'],interval=worker.TARGET['interval'],
            complete_account_nodes=list(dispatch.NODES),account_reconciled_for_allowed_nodes=True,worker_reobserves_and_holds_resources=True,
            expected_count=None,startup_order=worker.STARTUP_ORDER,run_id=run,allowed_nodes=['node003'],prepared_at_epoch=time.time(),command=dispatch.phase_command(c,run))
        self.assertIn('--target seq20_lower2',value['command']);self.assertIn(worker.WORKER_NAME,value['command'])
        with patch.object(dispatch,'reservation_snapshot',return_value=[]):
            argv=dispatch.submission_argv(c,value)
            self.assertEqual(argv[argv.index('--cpu')+1],'12');self.assertEqual(argv[argv.index('--ram-mb')+1],'65536')
            self.assertEqual(argv[argv.index('--max-auto-retry')+1],'0')
            for changed in (dict(value,allowed_nodes=['node001']),dict(value,prepared_at_epoch=time.time()-121),dict(value,command=value['command'].replace('seq20_lower2','seq20_upper1'))):
                with self.assertRaises(RuntimeError):dispatch.submission_argv(c,changed)
        with patch.object(dispatch,'reservation_snapshot',return_value=[dict(node='node003')]):
            with self.assertRaises(RuntimeError):dispatch.submission_argv(c,value)

    def test_new_worker_controller_wire_and_no_retired_target_mutation(self):
        config=json.loads(dispatch.context()['config'].read_text(encoding='utf-8'));config['run_id']=worker.RUN_PREFIX+'20261101T160000Z'
        body=(json.dumps(config,sort_keys=True,allow_nan=False)+'\n').encode();source=(REVISION/worker.WORKER_NAME).read_bytes()
        wire=json.dumps([dict(name=name,bytes=len(data),body_base64=base64.b64encode(data).decode('ascii'))
            for name,data in [(worker.WORKER_NAME,source),('configs/target.json',body)]]).encode('ascii')
        self.assertLessEqual(len(wire),65536)
        ast.parse(source,feature_version=(3,10));ast.parse(Path(dispatch.__file__).read_bytes(),feature_version=(3,10))
        self.assertEqual(dispatch.ACCOUNT_STDOUT_LIMIT,524288)
        self.assertEqual(dispatch.RETAINED_UNKNOWN_NODES,('node001','node004','node005'))
        self.assertNotIn(worker.KEY,dispatch.retained.TARGETS)
        self.assertEqual(worker.RESOURCE_HELPER_BYTES,14963)
        self.assertNotIn('resource_helper.main(',source.decode())


if __name__=='__main__':unittest.main()
