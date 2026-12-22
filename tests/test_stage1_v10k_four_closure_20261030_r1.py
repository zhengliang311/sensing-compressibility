"""First local contracts for the new four-target delta; no remote or science."""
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
import stage1_v10k_four_closure_verifiedfirst_20261030_r1 as worker
import prepare_submit_stage1_v10k_four_closure_verifiedfirst_once_20261030_r1 as dispatch


class NewClosureContracts(unittest.TestCase):
    def test_four_actual_predecessors_and_new_intervals(self):
        expected={'seq18_upper2':[.971875,.975],'seq14_lower1':[.9125,.91875],
                  'seq16_lower1':[.8125,.81875],'seq20_lower1':[1.00625,1.009375]}
        self.assertEqual(list(worker.TARGETS),list(expected))
        for key,interval in expected.items():
            manifest=dispatch.validate_local_target(dispatch.context(key))
            self.assertEqual(manifest['interval'],interval)
            self.assertIsNone(manifest['expected_count'])
            self.assertNotIn('run_id',manifest)
            self.assertEqual(manifest['startup_order'],worker.STARTUP_ORDER)
            self.assertFalse(manifest['scientific_binding']['failed_parent']['scientific_acceptance'])
            self.assertEqual(manifest['tol'],1e-9)
            self.assertEqual(manifest['residual_gate'],1e-7)

    def test_unaccepted_midpoint_or_wrong_lower_cannot_be_released(self):
        for key in worker.TARGETS:
            manifest=dispatch.validate_local_target(dispatch.context(key))
            altered=copy.deepcopy(manifest)
            altered['scientific_binding']['bisection']['shared_midpoint_observed']=key!='seq18_upper2'
            with self.assertRaises(RuntimeError):worker.validate_scientific_dependency(altered)
            altered=copy.deepcopy(manifest);altered['expected_count']=62
            with self.assertRaises(RuntimeError):worker.validate_scientific_dependency(altered)
            altered=copy.deepcopy(manifest);altered['scientific_binding']['real_cut']['historical_right_min']=manifest['interval'][0]
            with self.assertRaises(RuntimeError):worker.validate_scientific_dependency(altered)
        self.assertNotIn('seq14_upper1',worker.TARGETS)
        self.assertNotIn('seq16_upper1',worker.TARGETS)
        self.assertNotIn('seq20_upper1',worker.TARGETS)

    def test_fresh_singleton_actual_contract_and_reserved_node(self):
        c=dispatch.context('seq18_upper2');run=c['target']['run_prefix']+'20261030T010000Z'
        prepared=dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED',target_key=c['key'],signature=c['signature'],
            prefix=c['target']['prefix'],interval=c['target']['interval'],complete_account_nodes=list(dispatch.NODES),
            account_reconciled_for_allowed_nodes=True,worker_reobserves_and_holds_resources=True,
            expected_count=None,startup_order=worker.STARTUP_ORDER,run_id=run,allowed_nodes=['node002'],
            command=dispatch.phase_command(c,run),prepared_at_epoch=time.time())
        with patch.object(dispatch,'reservation_snapshot',return_value=[]):
            argv=dispatch.submission_argv(c,prepared)
            self.assertEqual(argv[argv.index('--max-auto-retry')+1],'0')
            self.assertEqual(argv[argv.index('--cpu')+1],'12')
            self.assertIn('--protect-from-auto-eviction',argv)
            self.assertIn('--skip-launch-staging',argv)
            held=copy.deepcopy(prepared);held['allowed_nodes']=['node001']
            with self.assertRaises(RuntimeError):dispatch.submission_argv(c,held)
            held=copy.deepcopy(prepared);held['prepared_at_epoch']-=121
            with self.assertRaises(RuntimeError):dispatch.submission_argv(c,held)
        with patch.object(dispatch,'reservation_snapshot',return_value=[dict(node='node002')]):
            with self.assertRaises(RuntimeError):dispatch.submission_argv(c,prepared)

    def test_python310_source_wire_and_full_account_delta(self):
        source=(REVISION/worker.WORKER_NAME).read_bytes()
        ast.parse(source,feature_version=(3,10));ast.parse(dispatch.TARGET_SOURCE,feature_version=(3,10));ast.parse(dispatch.NODE_SOURCE,feature_version=(3,10))
        self.assertEqual(dispatch.ACCOUNT_STDOUT_LIMIT,524288)
        self.assertNotIn('len(report[\'processes\'])>256',dispatch.ACCOUNT_SOURCE)
        self.assertEqual(dispatch.RETAINED_UNKNOWN_NODES,('node001','node004','node005'))
        for key in worker.TARGETS:
            manifest=dispatch.validate_local_target(dispatch.context(key));manifest['run_id']=worker.TARGETS[key]['run_prefix']+'20261030T010000Z'
            body=(json.dumps(manifest,sort_keys=True,allow_nan=False)+'\n').encode()
            wire=json.dumps([dict(name=name,bytes=len(data),body_base64=base64.b64encode(data).decode('ascii'))
                for name,data in [(worker.WORKER_NAME,source),('configs/target.json',body)]]).encode('ascii')
            self.assertLessEqual(len(wire),65536)
        self.assertEqual(worker.CORE_BYTES,26148)
        # Only pure run_science is called; the retained fixed-target main is not revived.
        self.assertNotIn('core.main(',source.decode())


if __name__=='__main__':unittest.main()
