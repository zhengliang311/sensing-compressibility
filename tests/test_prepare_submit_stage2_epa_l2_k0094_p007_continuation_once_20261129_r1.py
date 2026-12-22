"""Only the new fixed-batch continuation; synthetic local protocol fixtures."""
from contextlib import contextmanager, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import prepare_submit_stage2_epa_l2_k0094_p007_continuation_once_20261129_r1 as c


@contextmanager
def fixture():
    folder = ROOT / 'logs' / ('epa_l2_k0094_p007_continuation_contract_' + uuid.uuid4().hex)
    folder.mkdir()
    plan = dict(batch_rows=c.worker.ALL_BATCH_ROWS)
    item = c.original.descriptor(c.BATCH, c.NODE, plan)
    task = 't999291'
    inventory = [dict(name='synthetic_worker.py', bytes=1), dict(name='synthetic_config.json', bytes=2)]
    inputs = dict(c.worker.source_inputs(c.BATCH), runtime=dict(path=c.worker.PYTHON.as_posix(), kind='runtime'))
    facts = dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node=c.NODE, case=c.worker.CASE,
        uid=1004, gid=1008, runtime=dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1'),
        source_bindings=c.worker.source_bindings_expected(),
        inputs=[dict(role=k, path=v['path'], ready=True) for k, v in inputs.items()],
        resource_ready=True, arrays_read=False, scientific_execution=False, capacity_reserved=False,
        captured_epoch=1., mem_available_kib=8*1024**2, affinity_cpu_count=8, load1m=0.)
    session = Mock(selected_gateway='GPU2')
    session.__enter__ = Mock(return_value=session)
    session.__exit__ = Mock(return_value=False)
    session.node.return_value = c.access.transport.Result(json.dumps(facts), '', 0)
    factory = Mock(return_value=session)
    cli = Mock(return_value=subprocess.CompletedProcess([], 0, 'submitted '+task+'\n', ''))
    records = SimpleNamespace(STATE=folder, CLI='mock-scheduleurm.cmd', queue_tasks=Mock(return_value=[]),
        exact_queue_records=Mock(return_value={task:dict(item, id=task)}))
    with patch.object(c, 'BASE', folder/'new'), patch.object(c, 'PREVIOUS_BASE', folder/'old'), \
            patch.object(c, 'records', records), patch.object(c, 'requirements', return_value=(plan, item)), \
            patch.object(c.original, 'members', return_value=(b'[]', inventory)), \
            patch.object(c.original, 'read', return_value=c.original.prepared(inventory)), \
            patch.object(c.original.protocol, 'keys', return_value=[]), \
            patch.object(c.access, 'KeyObservationSession', factory), patch.object(c.subprocess, 'run', cli):
        c.previous_path('submission_intent').write_text('original consumed intent\n', encoding='utf-8')
        c.previous_path('submit.disposition').write_text('original EOF disposition\n', encoding='utf-8')
        yield SimpleNamespace(folder=folder, plan=plan, item=item, task=task, session=session,
                              factory=factory, cli=cli, records=records, facts=facts)


class FixedBatchContinuationContracts(unittest.TestCase):
    def test_fixed_authority_failure_binding_and_old_receipt_stop(self):
        folder = ROOT/'logs'/('epa_l2_k0094_p007_gate_contract_'+uuid.uuid4().hex)
        folder.mkdir()
        plan = dict(batch_rows=c.worker.ALL_BATCH_ROWS)
        item = c.original.descriptor(c.BATCH, c.NODE, plan)
        authority = dict(state='HUMAN_AUTHORIZED_NEW_SINGLE_K0094_P007_CONTINUATION', batch=c.BATCH, node=c.NODE,
                         reuse_installed_sources=True, no_scientific_or_resource_change=True, future_read=False)
        with patch.object(c, 'PREVIOUS_BASE', folder/'old'), patch.object(c.original, 'require_reviews', return_value=plan), \
                patch.object(c.access, 'KeyObservationSession') as session:
            evidence = {
                c.AUTHORITY:authority,
                c.REVIEW:dict(independent='PASS', reviewed_controller=c.CONTROLLER),
                c.FAILURE_REVIEW:dict(independent='PASS', failed_item=dict(batch=c.BATCH,node=c.NODE,cli_called=False)),
                c.previous_path('submission_intent').relative_to(c.LOCAL):dict(item,state='CONSUMED_BEFORE_SOLE_L2_OWNER_BLOCK_NODE_ADMISSION'),
                c.previous_path('submit.disposition').relative_to(c.LOCAL):dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type='EOFError',error='')}
            self.assertEqual(c.requirements(evidence.__getitem__), (plan,item))
            authority['node']='node003'
            with self.assertRaisesRegex(RuntimeError,'authority'):c.requirements(evidence.__getitem__)
            authority['node']=c.NODE
            c.previous_path('receipt').write_text('existing receipt sentinel\n',encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError,'later evidence'):c.requirements(evidence.__getitem__)
            self.assertEqual(c.previous_path('receipt').read_text(encoding='utf-8'),'existing receipt sentinel\n')
            session.assert_not_called()

    def test_sole_submit_preserves_old_evidence_and_original_collection_format(self):
        with fixture() as f:
            result=c.submit()
            expected=dict(f.item,state=c.original.SUBMITTED,task_id=f.task,result_sync=False,scientific_acceptance=False)
            self.assertEqual(result,expected)
            self.assertEqual(json.loads(c.previous_path('receipt').read_text(encoding='utf-8')),expected)
            self.assertEqual(json.loads(Path(str(c.BASE)+'.receipt.json').read_text(encoding='utf-8')),expected)
            self.assertEqual(c.previous_path('submission_intent').read_text(encoding='utf-8'),'original consumed intent\n')
            self.assertEqual(c.previous_path('submit.disposition').read_text(encoding='utf-8'),'original EOF disposition\n')
            argv=f.cli.call_args.args[0]
            for key,value in (('--cmd',f.item['cmd']),('--signature',f.item['signature']),('--cpu','1'),
                              ('--ram-mb','4096'),('--allowed-node','node004'),('--max-auto-retry','0')):
                self.assertEqual(argv[argv.index(key)+1],value)
            with self.assertRaisesRegex(RuntimeError,'consumed'):c.submit()
            self.assertEqual((f.session.node.call_count,f.cli.call_count),(1,1))
            f.records.exact_queue_records.assert_called_once_with([f.task])

    def test_admission_eof_stops_before_cli_and_clears_four_environments(self):
        with fixture() as f, patch.dict(os.environ,{name:'synthetic-only' for name in c.access.PASSWORD_ENVIRONMENTS}), \
                redirect_stdout(io.StringIO()):
            f.session.node.side_effect=EOFError()
            self.assertEqual(c.main(['submit']),2)
            f.cli.assert_not_called()
            self.assertEqual(f.session.node.call_count,1)
            self.assertTrue(Path(str(c.BASE)+'.submission_intent.json').exists())
            self.assertFalse(c.previous_path('receipt').exists())
            self.assertFalse(Path(str(c.BASE)+'.submission_result.json').exists())
            self.assertTrue(all(name not in os.environ for name in c.access.PASSWORD_ENVIRONMENTS))
            disposition=json.loads(Path(str(c.BASE)+'.submit.disposition.json').read_text(encoding='utf-8'))
            self.assertEqual(disposition['error_type'],'EOFError')

    def test_existing_archive_or_uncertain_cli_never_creates_a_second_task(self):
        with fixture() as f:
            (f.folder/'queue_archive.jsonl').write_text(json.dumps({'signature':f.item['signature']})+'\n',encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError,'archived'):c.submit()
            f.factory.assert_not_called();f.cli.assert_not_called()
        with fixture() as f:
            f.records.queue_tasks.return_value=[dict(f.item,id=f.task,status='queued')]
            with self.assertRaisesRegex(RuntimeError,'already exists'):c.submit()
            f.factory.assert_not_called();f.cli.assert_not_called()
        with fixture() as f:
            f.cli.side_effect=subprocess.TimeoutExpired(['mock-scheduleurm.cmd'],60,output='partial acknowledgment',stderr='')
            with self.assertRaisesRegex(RuntimeError,'uncertain'):c.submit()
            retained=json.loads(Path(str(c.BASE)+'.submission_result.json').read_text(encoding='utf-8'))
            self.assertTrue(retained['uncertain'])
            self.assertIn('partial acknowledgment',retained['stdout'])
            self.assertFalse(c.previous_path('receipt').exists())
            with self.assertRaisesRegex(RuntimeError,'consumed'):c.submit()
            self.assertEqual((f.session.node.call_count,f.cli.call_count),(1,1))


if __name__=='__main__':
    unittest.main()
