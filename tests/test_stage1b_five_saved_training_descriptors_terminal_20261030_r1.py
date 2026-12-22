"""FIRST two contracts for the new fixed five-descriptor small collector."""
import ast
import base64
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

REVISION=Path(__file__).resolve().parents[1]/'scripts/revision'
sys.path.insert(0,str(REVISION))
import readback_stage1b_five_saved_training_descriptors_once_20261030_r1 as collector


def fixtures():
    control=collector.control
    prepared=json.loads(Path(str(control.BASE)+'.prepared.json').read_text(encoding='utf-8'))
    receipts=json.loads(Path(str(control.BASE)+'.receipts.json').read_text(encoding='utf-8'))
    rows={}
    for (case,task_id),receipt in zip(collector.TASKS,receipts):
        rows[task_id]=dict(id=task_id,signature=receipt['signature'],cmd=receipt['command'],cwd=control.ROOT,
            cpu_cores=1,ram_mb=4096,allowed_nodes=receipt['allowed_nodes'],max_auto_retry=0,
            status='done',node='node006',exit_code=0,exit_status_path='/tmp/new-collector-fixture.status',
            exit_status_token='new-collector-fixture-token',log_path='/tmp/new-collector-fixture.log')
    return prepared,receipts,rows


class NewDescriptorTerminalContracts(unittest.TestCase):
    def test_five_actual_bindings_new_expected_summary_and_16k_bound(self):
        prepared,receipts,rows=fixtures();bound=collector.bind_tasks(prepared,receipts,rows)
        self.assertEqual([row['id'] for _case,_item,row in bound],['t23095','t23096','t23097','t23098','t23099'])
        for case,item,row in bound:
            wanted=collector.expected_complete(case,row);source=collector.control.bindings.CASES[case]
            self.assertEqual(wanted['input_files'],collector.control.worker.input_paths(case,collector.control.bindings))
            self.assertEqual(wanted['original_graph_task'],source['graph_task'])
            self.assertFalse(wanted['observation_held_future_arrays_read'])
            summary=dict(wanted,descriptors=dict(N=source['N'],K_op=source['K']))
            encoded=json.dumps(summary,sort_keys=True).encode()
            body=encoded+b' '*(16384-len(encoded))
            observed=dict(task_id=row['id'],node=row['node'],uid=1004,gid=1008,original_exit='0\t10.0\t'+row['exit_status_token']+'\n',
                original_exit_code=0,original_exit_token_matches=True,array_bodies_read=False,
                state='DESCRIPTOR_SMALL_COMPLETE_CAPTURED_ONLY',remote_path=item['output']+'/complete.json',bytes=len(body),
                data_base64=base64.b64encode(body).decode('ascii'))
            self.assertEqual(collector.decode_complete(observed,row,item,wanted),body)
            oversized=dict(observed,bytes=len(body)+1,data_base64=base64.b64encode(body+b' ').decode('ascii'))
            with self.assertRaisesRegex(RuntimeError,'byte bound'):collector.decode_complete(oversized,row,item,wanted)
            wrong=copy.deepcopy(observed);wrong['remote_path']=item['output']+'-other-case/complete.json'
            with self.assertRaisesRegex(RuntimeError,'path/state'):collector.decode_complete(wrong,row,item,wanted)
        ast.parse(Path(collector.__file__).read_bytes(),feature_version=(3,10))
        ast.parse(collector.SOURCE,feature_version=(3,10))

    def test_not_all_terminal_does_not_open_session_or_consume(self):
        _prepared,_receipts,rows=fixtures();last=rows['t23099'];last.update(status='running',exit_code=None)
        with patch.object(collector.control.records,'exact_queue_records',return_value=rows),\
             patch.object(collector.control.access,'KeyObservationSession') as session,\
             patch.object(collector,'save') as save:
            report=collector.execute()
            self.assertEqual(report['state'],'DESCRIPTORS_NOT_ALL_CACHED_TERMINAL_NO_SESSION')
            self.assertEqual(report['remote_requests'],0)
            session.assert_not_called();save.assert_not_called()


if __name__=='__main__':unittest.main()
