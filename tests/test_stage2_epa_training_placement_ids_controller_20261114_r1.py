"""New EPA exclusive one-case admission and original-terminal binding."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from scripts.revision import prepare_submit_stage2_epa_training_placement_ids_once_20261114_r1 as c


class NewEPAController(unittest.TestCase):
    def test_one_case_actual_controller_path_stops_on_failed_admission(self):
        case,node='L1__full_training','node002'
        item=c.descriptor(case,node)
        bundle=[dict(name=c.NAME+'.py',bytes=100),dict(name=c.NAME+'.json',bytes=200)]
        roles=dict(c.worker.source_inputs(case),runtime=dict(path=c.worker.PYTHON.as_posix(),kind='runtime'))
        fact=dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node=node,case=case,uid=1004,gid=1008,
            array_reads=False,arrays_read=False,scientific_execution=False,capacity_reserved=False,
            runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1'),
            mem_available_kib=180000000,affinity_cpu_count=192,load1m=42.0,resource_ready=True,
            inputs=[dict(role=key,path=row['path'],ready=True) for key,row in roles.items()])
        for success in (True,False):
            with self.subTest(success=success):
                session=MagicMock(selected_gateway='GPU2')
                session.node.return_value=SimpleNamespace(returncode=0 if success else 2,stdout=json.dumps(fact),stderr='')
                factory=MagicMock();factory.return_value.__enter__.return_value=session
                with patch.object(c,'checked_bundle',return_value=(b'',bundle)),patch.object(c,'read',return_value=c.prepared(bundle)),\
                        patch.object(c,'require_unattempted'),patch.object(c,'save') as save,\
                        patch.object(c.access,'KeyObservationSession',factory),\
                        patch.object(c.records,'exact_queue_records',return_value={'t900000':item}),\
                        patch.object(c.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout='submitted t900000',stderr='')) as cli:
                    if success:
                        result=c.submit(case,node)
                        self.assertEqual(result['task_id'],'t900000')
                        argv=cli.call_args.args[0]
                        self.assertEqual(argv[argv.index('--max-auto-retry')+1],'0')
                        self.assertEqual(argv[argv.index('--allowed-node')+1],node)
                        self.assertIn('--allow-cpu-training',argv)
                        self.assertIn('no model training',argv[argv.index('--cpu-training-justification')+1])
                        cli.assert_called_once()
                    else:
                        with self.assertRaisesRegex(RuntimeError,'selected request incomplete'):c.submit(case,node)
                        cli.assert_not_called()
                        self.assertEqual([row.args[0] for row in save.call_args_list],
                            [case+'.submission_intent',case+'.visibility'])
                factory.assert_called_once()
                session.node.assert_called_once()

    def test_active_task_cannot_trigger_terminal_retrieval(self):
        case,node='L2__full_training','node003'
        item=c.descriptor(case,node)
        receipt=dict(item,state=c.SUBMITTED,task_id='t900001',result_sync=False,scientific_acceptance=False)
        row=dict(item,status='running')
        with patch.object(c,'checked_bundle'),patch.object(c,'read',return_value=receipt),\
                patch.object(c.records,'exact_queue_records',return_value={'t900001':row}),\
                patch.object(c.access,'KeyObservationSession') as session:
            self.assertEqual(c.collect(case)['state'],'NOT_TERMINAL_NO_SESSION')
            session.assert_not_called()


if __name__=='__main__':
    unittest.main()
