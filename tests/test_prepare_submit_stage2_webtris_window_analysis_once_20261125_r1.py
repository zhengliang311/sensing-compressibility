"""New WebTRIS controller contracts; no remote, installation or scheduler call."""
import base64
import json
from pathlib import Path
import shlex
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import prepare_submit_stage2_webtris_window_analysis_once_20261125_r1 as c


class NewWindowControllerContracts(unittest.TestCase):
    def test_reviewed_two_member_bundle_and_fixed_single_node_descriptor(self):
        original_read=c.original.read
        review=dict(independent='PASS_WEBTRIS_FIXED_WINDOW_WORKER_CONTROLLER',worker=c.WORKER,config=c.CONFIG,
            controller='scripts/revision/'+Path(c.__file__).name,synthetic_tests_exit=0,
            resource_accounting_delta_review='PASS_PARENT_REVIEW')
        def read(path):return review if path==c.REVIEW else original_read(path)
        with patch.object(c.original,'read',side_effect=read):wire,inventory=c.checked_bundle()
        self.assertLessEqual(len(wire),65536)
        members=json.loads(wire)
        self.assertEqual([x['name'] for x in members],[c.NAME+'.py',c.NAME+'.json'])
        for row in members:self.assertEqual(row['bytes'],len(base64.b64decode(row['body_b64'])))
        self.assertEqual(inventory,[{k:row[k] for k in ('name','bytes')} for row in members])
        item=c.descriptor('node003');argv=shlex.split(item['cmd'])
        self.assertEqual((item['cpu_cores'],item['ram_mb'],item['allowed_nodes'],item['max_auto_retry']),(1,4096,['node003'],0))
        self.assertEqual(argv[:3],['timeout','3600s','env'])
        self.assertEqual(argv[-1],'--write')
        self.assertIn('OPENBLAS_NUM_THREADS=1',argv)
        self.assertEqual(item['output'],c.worker.specification()['output'])
        with self.assertRaises(ValueError):c.descriptor('node007')

    def test_running_collection_stays_local_and_failed_result_retained_before_parsing(self):
        item=c.descriptor('node003');task='t99999'
        receipt=dict(item,state=c.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
        with patch.object(c,'checked_bundle'),patch.object(c.Path,'exists',return_value=False),\
                patch.object(c.original,'read',return_value=receipt),\
                patch.object(c.records,'exact_queue_records',return_value={task:{'status':'running'}}),\
                patch.object(c.original.first,'check_row') as check,\
                patch.object(c.access,'KeyObservationSession') as session,patch.object(c,'save') as save:
            self.assertEqual(c.collect(),dict(state='NOT_TERMINAL_NO_SESSION',task_id=task,status='running'))
            check.assert_called_once();session.assert_not_called();save.assert_not_called()
        captured=[]
        with patch.object(c,'save',side_effect=lambda label,value:captured.append((label,value))):
            with self.assertRaisesRegex(RuntimeError,'stop, no reconnect'):
                c.retain('synthetic',SimpleNamespace(returncode=2,stdout='not JSON',stderr='known failure'),'GPU1')
        self.assertEqual(captured,[('synthetic',dict(selected_gateway='GPU1',returncode=2,stdout='not JSON',stderr='known failure'))])

    def test_queue_demand_is_not_live_node_capacity_and_duplicate_still_holds(self):
        item=c.descriptor('node004')
        rows=[dict(id=f'r{i}',status='running',node='node004',cpu_cores=8 if i<3 else 5,
                   ram_mb=8192 if i<3 else 5120) for i in range(14)]
        rows += [dict(id=f'l{i}',status='launching',node='node004',cpu_cores=cpu,ram_mb=ram)
                 for i,(cpu,ram) in enumerate(((1,2048),(1,512),(5,5120),(5,5120)))]
        rows += [dict(id=f'q{i}',status='queued',node=None,allowed_nodes=[f'node{n:03d}' for n in range(1,8)],
                      cpu_cores=5,ram_mb=5120) for i in range(29)]
        snapshot=c.queue_snapshot(item,rows)
        self.assertEqual((snapshot['assigned_running_or_launching']['count'],
                          snapshot['assigned_running_or_launching']['declared_cpu'],
                          snapshot['assigned_running_or_launching']['declared_ram_mib']),(18,91,93696))
        self.assertEqual((snapshot['unassigned_eligible_queued']['count'],
                          snapshot['unassigned_eligible_queued']['declared_cpu'],
                          snapshot['unassigned_eligible_queued']['declared_ram_mib']),(29,145,148480))
        self.assertFalse(snapshot['used_as_capacity_reservation'])
        self.assertNotIn('pending_reserved_cpu',snapshot)
        self.assertNotIn('pending_reserved_ram_mib',snapshot)
        for status in ('queued','running','done','failed'):
            with self.assertRaisesRegex(RuntimeError,'identity already exists'):
                c.queue_snapshot(item,rows+[dict(id='existing',signature=item['signature'],status=status)])


if __name__=='__main__':unittest.main()
