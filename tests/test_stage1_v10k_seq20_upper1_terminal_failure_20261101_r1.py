"""FIRST new fixed terminal-failure binding and retention/cleanup only."""
import ast
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/revision'))
import observe_stage1_v10k_seq20_upper1_terminal_failure_once_20261101_r1 as q


class NewFailureReadbackContracts(unittest.TestCase):
    def test_new_exact_failed_scope_uses_real_receipt_manifest_without_initial_reads(self):
        c=q.dispatch.context();receipt=q.dispatch.load(c,'receipt');manifest=q.dispatch.load(c,'manifest')
        row=dict(id=q.pure.TASK,signature=c['signature'],cmd=receipt['command'],cwd=q.dispatch.ROOT,
            cpu_cores=12,ram_mb=65536,allowed_nodes=['node002'],max_auto_retry=0,status='failed',node='node002',
            exit_code=1,exit_status_path=q.EXIT,exit_status_token=q.TOKEN,log_path=q.LOG)
        wanted=q.expected(receipt,row,manifest)
        self.assertEqual((wanted['scheduler_task_id'],wanted['sequence'],wanted['interval']),('t24653',20,[1.009375,1.0125]))
        with self.assertRaisesRegex(RuntimeError,'state/exit/token/log'):q.expected(receipt,dict(row,exit_code=0),manifest)
        with self.assertRaisesRegex(RuntimeError,'state/exit/token/log'):q.expected(receipt,dict(row,exit_status_token='wrong'),manifest)
        self.assertNotIn("metadata('receipt.json')",q.SOURCE);self.assertNotIn('heartbeat_',q.SOURCE)
        self.assertIn("metadata('exit.json')",q.SOURCE);self.assertIn('size<=8192',q.SOURCE)
        self.assertIn('stream.read(8192 if full else 2048)',q.SOURCE)
        ast.parse(q.SOURCE,feature_version=(3,10));ast.parse(Path(q.__file__).read_bytes(),feature_version=(3,10))

    def test_raw_failed_result_is_retained_before_parse_and_real_exit_cleanup(self):
        reply=SimpleNamespace(returncode=2,stdout='retained incomplete terminal capture',stderr='')
        with patch.object(q,'save') as save,patch.object(q.json,'loads',wraps=json.loads) as parse:
            with self.assertRaisesRegex(RuntimeError,'no later request/reconnect/replay'):q.retain(reply,'GPU2',{})
            self.assertEqual(save.call_args.args[1]['stdout'],reply.stdout);parse.assert_not_called()
        with patch.dict(os.environ,{name:'synthetic' for name in q.dispatch.access.PASSWORD_ENVIRONMENTS}),\
                patch.object(q,'observe',side_effect=RuntimeError('selected request failed')),patch.object(q,'save'),patch('builtins.print'):
            self.assertEqual(q.main(['--observe']),2)
            self.assertTrue(all(name not in os.environ for name in q.dispatch.access.PASSWORD_ENVIRONMENTS))


if __name__=='__main__':unittest.main()
