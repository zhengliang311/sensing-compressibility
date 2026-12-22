"""Focused new remaining-budget controller contracts; no actual remote or CLI."""
import base64
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts/revision'))
import prepare_submit_stage2_eea_remaining_validation_once_20261127_r1 as c


@contextmanager
def fixture_directory():
    directory = ROOT/'logs'/('eea_remaining_contract_'+uuid.uuid4().hex)
    directory.mkdir()
    (directory/'logs').mkdir()
    (directory/'state').mkdir()
    try:yield directory
    finally:
        if directory.resolve().parent != (ROOT/'logs').resolve():raise RuntimeError('fixture path escaped workspace')
        shutil.rmtree(directory)


class RemainingContracts(unittest.TestCase):
    def released_read(self, path):
        if str(path) == c.REVIEW:return dict(independent='PASS', reviewed_controller=c.CONTROLLER)
        if str(path) == c.AUTHORITY:return dict(state='HUMAN_AUTHORIZED_EEA_REMAINING11_AND_L2_FIRST_THREE_ONLY',
            future_read=False, eea_remaining_budgets=list(c.BUDGETS))
        return c.read(path)

    def test_actual_eleven_budget_bindings_and_existing_installed_and_accepted_gates(self):
        parameters, inventory = c.require_release(self.released_read)
        self.assertEqual(c.BUDGETS, c.worker.BUDGETS[1:])
        self.assertEqual([r['name'] for r in inventory], [c.worker.NAME+'.py', c.worker.NAME+'.json'])
        signatures, outputs, prefixes = set(), set(), set()
        for budget in c.BUDGETS:
            item = c.descriptor(budget, 'node006')
            signatures.add(item['signature']);outputs.add(item['output']);prefixes.add(str(c.prefix(budget)))
            self.assertIn('--budget %d --write' % budget, item['cmd'])
            self.assertEqual((item['cpu_cores'], item['ram_mb'], item['max_auto_retry']), (1, 4096, 0))
            inputs = dict(c.worker.source_inputs(budget), runtime=dict(path=c.worker.PYTHON.as_posix(), kind='runtime'))
            self.assertEqual(len(inputs), 40)
            self.assertIn('/k%04d/complete.json' % budget, inputs['calibration_complete']['path'])
            self.assertNotIn('prediction_original.npy', ' '.join(v['path'] for v in inputs.values()))
            expected = c.expected_complete(budget, 't999', 'node006')
            parameter = next(r for r in parameters if r['budget'] == budget)
            self.assertEqual(expected['calibration_task'], parameter['calibration_task'])
            self.assertEqual(expected['selected_lambda'], parameter['lambda_value'])
            wire = c.access.transport.python_command(c.NODE, 'node006', c.worker.SNAPSHOT.as_posix(), item['output'],
                c.worker.PYTHON.as_posix(), c.worker.CASE, json.dumps(inventory), json.dumps(inputs), '4096', environment=c.ENV)
            self.assertLessEqual(len(wire.encode()), 65536)
        self.assertEqual((len(signatures), len(outputs), len(prefixes)), (11, 11, 11))
        with self.assertRaisesRegex(ValueError, 'remaining original budgets'):c.descriptor(3, 'node006')
        def unaccepted(path):
            value = self.released_read(path)
            if str(path) == c.ACCEPTANCE:value['tasks']['t39083']['stored_daily_counts_exact'] = False
            return value
        with self.assertRaisesRegex(RuntimeError, 'stored-output main review'):c.require_release(unaccepted)

    def test_single_submit_deferred_collect_and_current_archive_duplicate_refusal(self):
        parameters, inventory = c.require_release(self.released_read)
        budget, task, node = 7, 't99991', 'node006'
        item = c.descriptor(budget, node)
        row = dict(item, id=task, status='queued')
        inputs = dict(c.worker.source_inputs(budget), runtime=dict(path=c.worker.PYTHON.as_posix(), kind='runtime'))
        facts = dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node=node, case='eea_l0', uid=1004, gid=1008,
            runtime=dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1'), source_bindings=c.worker.source_bindings_expected(),
            resource_ready=True, arrays_read=False, scientific_execution=False, capacity_reserved=False,
            inputs=[dict(role=k, path=v['path'], ready=True) for k,v in inputs.items()], mem_available_kib=10000000,
            affinity_cpu_count=192, load1m=2., captured_epoch=1.)
        reply = [SimpleNamespace(returncode=0, stderr='', stdout=json.dumps(facts))]
        class Session:
            selected_gateway = 'GPU2'
            def __enter__(self):return self
            def __exit__(self, *args):return False
            def node(self, *args, **kwargs):return reply[0]
        with fixture_directory() as temporary, ExitStack() as stack:
            stack.enter_context(patch.object(c, 'LOCAL', temporary))
            stack.enter_context(patch.object(c.records, 'STATE', temporary/'state'))
            stack.enter_context(patch.object(c, 'require_release', return_value=(parameters, inventory)))
            queue = stack.enter_context(patch.object(c.records, 'queue_tasks', return_value=[dict(signature=item['signature'])]))
            stack.enter_context(patch.object(c.records, 'exact_queue_records', side_effect=lambda ids: {task:row}))
            session = stack.enter_context(patch.object(c.access, 'KeyObservationSession', return_value=Session()))
            stack.enter_context(patch.object(c.protocol, 'keys', return_value={}))
            cli = stack.enter_context(patch.object(c.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stderr='', stdout='submitted '+task+'\n')))
            for name in ('prepare', 'submit', 'collect'):
                stack.enter_context(patch.object(c.original, name, side_effect=AssertionError('old actual entry invoked')))
            with self.assertRaisesRegex(RuntimeError, 'current original task'):c.submit(budget, node)
            self.assertFalse(c.record_path(budget, 'submission_intent').exists());session.assert_not_called();cli.assert_not_called()
            queue.return_value = []
            archive = temporary/'state'/'queue_archive.jsonl'
            archive.write_text(json.dumps(dict(signature=item['signature']))+'\n', encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'archived original task'):c.submit(budget, node)
            archive.unlink()
            receipt = c.submit(budget, node)
            self.assertEqual(receipt['task_id'], task);self.assertEqual(cli.call_count, 1)
            argv = cli.call_args.args[0]
            self.assertEqual(argv[argv.index('--max-auto-retry')+1], '0')
            self.assertIn('--protect-from-auto-eviction', argv)
            self.assertEqual(cli.call_args.kwargs['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'], '0')
            with self.assertRaisesRegex(RuntimeError, 'opportunity consumed'):c.submit(budget, node)
            self.assertEqual(cli.call_count, 1)
            self.assertEqual(c.collect(budget)['state'], c.NOT_TERMINAL)
            row.update(status='running', terminal_transition_deferred=True, backend_finished_at=2., exit_code=0,
                exit_status_token='fixed-token', exit_status_path='/tmp/scheduleurm_exit_'+task+'_original', log_path='/tmp/sched_'+task+'.log')
            body = json.dumps(c.expected_complete(budget, task, node)).encode()
            payload = dict(task_id=task, node=node, original_exit_code=0, original_exit_token_matches=True,
                state='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY', remote_path=item['output']+'/complete.json',
                data_base64=base64.b64encode(body).decode(), bytes=len(body))
            reply[0] = SimpleNamespace(returncode=0, stderr='', stdout=json.dumps(payload))
            result = c.collect(budget)
            self.assertEqual(result['budget'], budget);self.assertTrue(result['first_copy_bytes_compared'])
            self.assertEqual((c.destination(budget)/'complete.json').read_bytes(), body)
            with self.assertRaisesRegex(RuntimeError, 'collection consumed'):c.collect(budget)
            self.assertEqual(cli.call_count, 1)

    def test_failed_selected_request_retained_stops_cli_and_clears_four_variables(self):
        parameters, inventory = c.require_release(self.released_read)
        class Session:
            selected_gateway = 'GPU2'
            def __enter__(self):return self
            def __exit__(self, *args):return False
            def node(self, *args, **kwargs):return SimpleNamespace(returncode=1, stderr='synthetic-node-check-failed', stdout='')
        with fixture_directory() as temporary, ExitStack() as stack:
            stack.enter_context(patch.object(c, 'LOCAL', temporary))
            stack.enter_context(patch.object(c.records, 'STATE', temporary/'state'))
            stack.enter_context(patch.object(c, 'require_release', return_value=(parameters, inventory)))
            stack.enter_context(patch.object(c.records, 'queue_tasks', return_value=[]))
            stack.enter_context(patch.object(c.access, 'KeyObservationSession', return_value=Session()))
            stack.enter_context(patch.object(c.protocol, 'keys', return_value={}))
            cli = stack.enter_context(patch.object(c.subprocess, 'run', side_effect=AssertionError('CLI must not run')))
            stack.enter_context(patch.dict(os.environ, {k:'synthetic-only' for k in c.access.PASSWORD_ENVIRONMENTS}))
            before = Path.cwd();os.chdir(temporary)
            try:self.assertEqual(c.main(['submit', '--budget', '15', '--node', 'node002']), 2)
            finally:os.chdir(before)
            result = c.read(c.record_path(15, 'visibility').relative_to(temporary))
            self.assertEqual((result['returncode'], result['stderr']), (1, 'synthetic-node-check-failed'))
            self.assertTrue(c.record_path(15, 'submission_intent').exists())
            self.assertFalse(c.record_path(15, 'receipt').exists());cli.assert_not_called()
            self.assertTrue(all(k not in os.environ for k in c.access.PASSWORD_ENVIRONMENTS))
            with self.assertRaisesRegex(RuntimeError, 'opportunity consumed'):c.submit(15, 'node002')


if __name__ == '__main__':unittest.main()
