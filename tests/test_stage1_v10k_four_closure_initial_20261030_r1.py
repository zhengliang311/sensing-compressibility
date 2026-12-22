"""New fixed three-task binding and stopping behavior only; never remote/proc."""
import ast
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REVISION=Path(__file__).resolve().parents[1]/'scripts/revision'
sys.path.insert(0,str(REVISION))
import observe_stage1_v10k_four_closure_initial_once_20261030_r1 as observation


def fixtures():
    values=[]
    for item in observation.TARGETS:
        c=observation.dispatch.context(item['key']);receipt=observation.dispatch.load(c,'receipt')
        task=dict(id=item['task'],signature=c['signature'],cmd=receipt['command'],cwd=observation.dispatch.ROOT,
            cpu_cores=12,ram_mb=65536,allowed_nodes=[item['node']],max_auto_retry=0,status='running',node=item['node'],
            exit_status_path='/tmp/fixed-test.status',exit_status_token='fixed-test-token',log_path='/tmp/fixed-test.log')
        values.append((item,c,receipt,task))
    return values


class NewInitialContracts(unittest.TestCase):
    def test_three_new_receipts_manifests_and_expected_metadata(self):
        self.assertEqual([i['task'] for i in observation.TARGETS],['t23092','t23093','t23094'])
        self.assertIs(observation.SOURCE,observation.pure.SOURCE)
        for item,c,receipt,task in fixtures():
            self.assertEqual(observation.candidate(item,receipt,task),'STARTED_CANDIDATE')
            metadata=observation.expected_metadata(item,observation.dispatch.load(c,'manifest'))
            self.assertEqual(metadata['scheduler_task_id'],item['task'])
            self.assertEqual(metadata['node'],item['node'])
            self.assertEqual(metadata['execution_protocol'],'scheduleurm_'+item['key']+'_verifiedfirst_20261030_r1')
            self.assertEqual(metadata['interval'],c['target']['interval'])
            self.assertEqual(metadata['dependency_binding'],c['target']['scientific_binding'])
            self.assertEqual(metadata['virtual_address_limit_bytes'],68719476736)
            wrong=copy.deepcopy(task);wrong['node']='node005'
            with self.assertRaises(RuntimeError):observation.candidate(item,receipt,wrong)
        ast.parse((REVISION/Path(observation.__file__).name).read_bytes(),feature_version=(3,10))

    def test_queued_does_not_open_session_or_consume_identity(self):
        rows={item['task']:dict(task,status='queued',node=None) for item,c,receipt,task in fixtures()}
        with patch.object(observation.dispatch.records,'exact_queue_records',return_value=rows),\
             patch.object(observation.dispatch.access,'KeyObservationSession') as session,\
             patch.object(observation,'save') as save:
            result=observation.observe()
            self.assertEqual(result['state'],'CLOSURE_TASK_NOT_STARTED_NO_SESSION')
            self.assertEqual(result['remote_requests'],0)
            session.assert_not_called();save.assert_not_called()

    def test_first_failed_result_retained_before_parsing_and_stops_peers(self):
        rows={item['task']:task for item,c,receipt,task in fixtures()}
        reply=SimpleNamespace(returncode=2,stdout='incomplete original Result',stderr='')
        with patch.object(observation.dispatch.records,'exact_queue_records',return_value=rows),\
             patch.object(observation.dispatch.access,'KeyObservationSession') as session,\
             patch.object(observation,'save') as save,\
             patch.object(observation.json,'loads',wraps=json.loads) as loads:
            selected=session.return_value.__enter__.return_value;selected.selected_gateway='GPU2';selected.node.return_value=reply
            with self.assertRaisesRegex(RuntimeError,'no later request/reconnect/replay'):observation.observe()
            selected.node.assert_called_once()
            self.assertEqual(save.call_args_list[-1].args[0],'t23092_result')
            self.assertEqual(save.call_args_list[-1].args[1]['stdout'],reply.stdout)
            self.assertFalse(any(call.args and call.args[0]==reply.stdout for call in loads.call_args_list))


if __name__=='__main__':unittest.main()
