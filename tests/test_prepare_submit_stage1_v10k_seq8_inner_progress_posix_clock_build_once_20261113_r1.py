"""New POSIX repair dispatch delta only; all remote, CLI and writes mocked."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from scripts.revision import prepare_submit_stage1_v10k_seq8_inner_progress_posix_clock_build_once_20261113_r1 as control


class PosixBuildControllerDelta(unittest.TestCase):
    def review(self):
        return dict(independent='PASS',reviewed_worker='scripts/revision/'+control.NAME+'.py',
            reviewed_config='configs/'+control.NAME+'.json',reviewed_controller=control.CONTROLLER)

    def test_new_actual_pair_workorder_failure_and_sole_submit_binding(self):
        original_read=control.read
        with patch.object(control,'read',side_effect=lambda p:self.review() if p==control.REVIEW else original_read(p)), \
                patch.object(control.access,'KeyObservationSession') as blocked:
            control.require_prepared()
            blocked.assert_not_called()
        wire,inventory=control.members()
        self.assertEqual([r['name'] for r in json.loads(wire)],[control.NAME+'.py',control.NAME+'.json'])
        self.assertEqual(control.worker.BUILD.name,'slepc-3.14.2-seq8-inner-progress-posix-clock-20261113-r1')
        self.assertLessEqual(len(wire),65536)
        item=control.descriptor('node002'); inputs=control.worker.source_inputs()
        self.assertEqual((item['cpu_cores'],item['ram_mib'],item['max_auto_retry'],item['result_sync']),(4,8192,0,False))
        self.assertIn('7200s env ',item['command'])
        self.assertIn(control.NAME+'/'+control.NAME+'.py --case build --write',item['command'])
        facts=dict(state='NEW_PROGRESS_SOFTWARE_BUILD_ADMISSION_ONLY',node='node002',uid=1004,gid=1008,
            resource_ready=True,build_or_science_executed=False,source_copied=False,capacity_reserved=False,
            captured_epoch=1794572000,inputs=[dict(role=k,path=v['path'],ready=True) for k,v in inputs.items()])
        session=MagicMock(); session.selected_gateway='GPU2'
        session.node.return_value=SimpleNamespace(returncode=0,stdout=json.dumps(facts),stderr='')
        factory=MagicMock(); factory.return_value.__enter__.return_value=session
        task=dict(signature=item['signature'],cmd=item['command'],cwd=item['cwd'],allowed_nodes=['node002'],
            cpu_cores=4,ram_mb=8192,max_auto_retry=0)
        saved=[]
        with patch.object(control,'require_prepared'),patch.object(control,'require_unattempted'), \
                patch.object(control,'read',return_value=control.prepared_record(inventory)), \
                patch.object(control,'save',side_effect=lambda label,value:saved.append((label,value))), \
                patch.object(control.access,'KeyObservationSession',factory), \
                patch.object(control.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout='submitted tNEW1',stderr='')) as cli, \
                patch.object(control.records,'exact_queue_records',return_value={'t30999':task}):
            cli.return_value.stdout='submitted t30999'
            receipt=control.submit('node002')
        self.assertEqual(receipt['signature'],'sensing-compressibility/'+control.NAME+'/build')
        self.assertEqual(receipt['task_id'],'t30999')
        self.assertEqual([k for k,_ in saved],['submission_intent','visibility','fresh_workorder','submission_result','submission_receipt'])
        factory.assert_called_once(); session.node.assert_called_once(); cli.assert_called_once()
        self.assertIn(control.worker.BUILD.as_posix(),session.node.call_args.args[1])
        argv=cli.call_args.args[0]
        self.assertEqual(argv[argv.index('--allowed-node')+1],'node002')
        self.assertEqual(argv[argv.index('--ram-mb')+1],'8192')
        self.assertEqual(argv[argv.index('--max-auto-retry')+1],'0')

    def test_old_actual_exit_token_and_capture_are_required_before_session(self):
        original_read=control.read
        originals={p:original_read(p) for p in (control.WORKORDER,control.FAILED_BASE+'.submission_receipt.json',
            control.FAILED_BASE+'.failure.json',control.FAILED_BASE+'.readback_result.json')}
        for path,key,bad in [(control.FAILED_BASE+'.failure.json','original_exit','1\t1794571194\twrong-token\n'),
                (control.FAILED_BASE+'.readback_result.json','returncode',1),
                (control.FAILED_BASE+'.submission_receipt.json','task_id','t30949'),
                (control.WORKORDER,'new_exclusive_build','old-build')]:
            values=copy.deepcopy(originals); values[path][key]=bad
            def read(p):
                if p==control.REVIEW:return self.review()
                return values[p] if p in values else original_read(p)
            with self.subTest(key=key),patch.object(control,'read',side_effect=read), \
                    patch.object(control.access,'KeyObservationSession') as session,patch.object(control.subprocess,'run') as cli:
                with self.assertRaisesRegex(RuntimeError,'differs; no Session'):control.prepare()
                session.assert_not_called();cli.assert_not_called()

    def test_new_consumption_or_existing_signature_blocks_before_session(self):
        item=control.descriptor('node003')
        with patch.object(control,'require_prepared'),patch.object(Path,'exists',return_value=True), \
                patch.object(control.access,'KeyObservationSession') as session:
            with self.assertRaisesRegex(RuntimeError,'already consumed'):control.submit('node003')
            session.assert_not_called()
        with patch.object(control,'require_prepared'),patch.object(Path,'exists',return_value=False), \
                patch.object(control.records,'queue_tasks',return_value=[dict(signature=item['signature'])]), \
                patch.object(control.access,'KeyObservationSession') as session:
            with self.assertRaisesRegex(RuntimeError,'already queued'):control.submit('node003')
            session.assert_not_called()

    def test_collect_binds_only_new_target_and_preserves_old_readback(self):
        item=control.descriptor('node004')
        receipt=dict(item,state='EXCLUSIVE_PROGRESS_BUILD_SUBMITTED_NOT_ACCEPTED',task_id='t30999',scientific_acceptance=False)
        task=dict(id='t30999',status='running',signature=item['signature'],cmd=item['command'],cwd=item['cwd'],
            allowed_nodes=['node004'],cpu_cores=4,ram_mb=8192,max_auto_retry=0)
        with patch.object(control,'require_prepared'),patch.object(control,'read',return_value=receipt), \
                patch.object(control.records,'exact_queue_records',return_value={'t30999':task}) as queue, \
                patch.object(control.access,'KeyObservationSession') as session,patch.object(control,'save') as save:
            result=control.collect()
            self.assertEqual(result['state'],'PROGRESS_BUILD_NOT_TERMINAL_NO_SESSION')
            queue.assert_called_once_with(['t30999']);session.assert_not_called();save.assert_not_called()
        old=control.read(control.FAILED_BASE+'.submission_receipt.json')
        with patch.object(control,'require_prepared'),patch.object(control,'read',return_value=old), \
                patch.object(control.access,'KeyObservationSession') as session:
            with self.assertRaisesRegex(RuntimeError,'receipt differs'):control.collect()
            session.assert_not_called()
        self.assertNotEqual(control.BASE.name,control.FAILED_NAME+'.dispatch')
        with self.assertRaises(ValueError):control.descriptor('node007')


if __name__=='__main__':unittest.main()
