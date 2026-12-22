"""First cached-terminal account cases; no Session, queue mutation or science."""
import ast
import contextlib
import io
import json
import os
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import continue_stage1_v10k_seq19_installed_account_once_20261020_r4 as continuation


class InstalledAccountContinuation(unittest.TestCase):
    def test_cached_running_and_unknown_launch_require_original_exit_not_pid_guess(self):
        rows=[dict(id='t1',node='node007',status='running',remote_pids=[100],process_group=100,started_at=1,
            exit_status_path='/tmp/one',exit_status_token='one-token'),
            dict(id='t2',node='node007',status='launching',remote_pids=[],process_group=None,started_at=None,
            exit_status_path='/tmp/two',exit_status_token='two-token')]
        facts={'node007':dict(captured_at_epoch=5,processes=[])}
        live,needed=continuation.classify_records(rows,facts)
        self.assertEqual(live,[]);self.assertEqual([r['id'] for r in needed['node007']],['t1','t2'])
        result=dict(state='ORIGINAL_TASK_EXITS_RECONCILED_FOR_RESOURCE_ACCOUNT_ONLY',node='node007',uid=1004,gid=1008,
            complete=True,queue_modified=False,log_or_scientific_output_read=False,observed=[
                dict(task_id=row['id'],node='node007',terminal=True,original_exit_token_matches=True,
                    original_exit='0\t4\t'+row['exit_status_token']+'\n',original_exit_code=0) for row in rows])
        self.assertEqual(len(continuation.validate_terminal_batch('node007',rows,result)),2)
        result['observed'][1]['original_exit']='0\t4\twrong-token\n'
        with self.assertRaisesRegex(RuntimeError,'captured identity differs'):
            continuation.validate_terminal_batch('node007',rows,result)

    def test_unknown_original_exit_stops_batch_without_later_file_read(self):
        ast.parse(continuation.STATUS_SOURCE,feature_version=(3,10));opened=[]
        items=[dict(id='t1',exit_status_path='/tmp/absent',exit_status_token='token'),
               dict(id='t2',exit_status_path='/tmp/not-read',exit_status_token='other')]
        output=io.StringIO()
        with patch.object(sys,'argv',['scope','node001',json.dumps(items)]), \
             patch.object(socket,'gethostname',return_value='node001'), \
             patch.object(os,'getuid',return_value=1004,create=True),patch.object(os,'getgid',return_value=1008,create=True), \
             patch.object(Path,'is_file',return_value=False) as exists, \
             patch.object(Path,'open',side_effect=AssertionError('no absent or later file may open')),contextlib.redirect_stdout(output):
            exec(compile(continuation.STATUS_SOURCE,'<new-original-exit-scope>','exec'),{'__name__':'scope_test'})
        result=json.loads(output.getvalue())
        self.assertFalse(result['complete']);self.assertEqual([r['task_id'] for r in result['observed']],['t1'])
        self.assertEqual(exists.call_count,1)

    def test_live_group_requires_current_kernel_lineage_and_capture_time(self):
        row=dict(id='t3',node='node002',status='running',remote_pids=[200],process_group=200,started_at=3)
        facts={'node002':dict(captured_at_epoch=5,processes=[dict(pid=201,ppid=200,pgid=200)])}
        live,needed=continuation.classify_records([row],facts)
        self.assertEqual(live,[dict(task_id='t3',node='node002',actual_live_pids=[201])])
        self.assertTrue(all(not rows for rows in needed.values()))
        row['started_at']=6
        with self.assertRaisesRegex(RuntimeError,'began after'):continuation.classify_records([row],facts)


if __name__=='__main__':unittest.main()
