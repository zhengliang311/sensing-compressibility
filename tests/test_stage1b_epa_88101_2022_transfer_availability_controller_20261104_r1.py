"""FIRST3 successor-controller memory contracts; no Session, CLI or arrays."""
import ast
import base64
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
SPEC = importlib.util.spec_from_file_location('new_epa2022_transfer_controller',
    ROOT / 'scripts/revision/prepare_submit_stage1b_epa_88101_2022_fixed_transfer_availability_once_20261104_r1.py')
CONTROL = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(CONTROL)


def prepared():
    worker = CONTROL.worker_module(); _, inventory = CONTROL.members()
    return dict(state='NEW_EPA_TRANSFER_SOURCE_PAIR_INSTALLED_ONLY', members=inventory,
        snapshot=worker.SNAPSHOT.as_posix(), output=worker.OUTPUT.as_posix(), scientific_execution=False)


def session(reply):
    value = MagicMock(); value.__enter__.return_value = value; value.selected_gateway = 'GPU2'
    value.node.return_value = reply; return value


class FirstEPATransferController(unittest.TestCase):
    def test_first_two_cases_input_acceptance_and_POSIX_source_wire_before_Session(self):
        worker = CONTROL.worker_module(); binding = worker.binding_definition()
        authority = json.loads((ROOT / CONTROL.AUTHORITY).read_text(encoding='utf-8'))
        main = dict(state='PASS_FIXED_EPA2022_INPUT_CONSTRUCTION_ONLY', main='PASS', input_acceptance=True, task_id='t28622')
        independent = dict(state='INPUT_ACCEPTED', independent='PASS_FIXED_COHORT_2022_INPUT_ONLY', task_id='t28622')
        review = dict(independent='PASS', reviewed_controller=CONTROL.CONTROLLER,
            reviewed_worker=CONTROL.WORKER, reviewed_config=CONTROL.CONFIG)
        values = {CONTROL.REVIEW: review, CONTROL.AUTHORITY: authority, CONTROL.CONFIG: binding,
            CONTROL.INPUT_MAIN: main, CONTROL.INPUT_INDEPENDENT: independent}
        with patch.object(CONTROL, 'read', side_effect=values.__getitem__):
            self.assertIs(CONTROL.require_reviews(), worker)
        wire, inventory = CONTROL.members()
        self.assertLessEqual(len(wire), 65536); self.assertEqual(len(inventory), 2)
        for case in CONTROL.CASES:
            item = CONTROL.descriptor(case, 'node003')
            self.assertTrue(all('\x5c' not in item[key] for key in ('command', 'cwd', 'output')))
            self.assertIn('--case ' + case, item['command']); self.assertIn('3600s', item['command'])
            self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']), (1, 4096, 0, False))
            inputs = worker.source_inputs(case); self.assertEqual(len(inputs), 15)
            self.assertTrue(all(row['path'].startswith('/home/') and '\x5c' not in row['path'] and row['max_bytes'] > 0 for row in inputs.values()))
        ast.parse(CONTROL.protocol.NODE, feature_version=(3, 10))
        item = CONTROL.descriptor(CONTROL.CASES[0], 'node003')
        peer = CONTROL.descriptor(CONTROL.CASES[1], 'node004')
        with patch.object(CONTROL.Path, 'exists', return_value=False), \
                patch.object(CONTROL.records, 'queue_tasks', return_value=[dict(signature=peer['signature'])]):
            CONTROL.require_unattempted(item)
        with patch.object(CONTROL.Path, 'exists', return_value=False), \
                patch.object(CONTROL.records, 'queue_tasks', return_value=[dict(signature=item['signature'])]):
            with self.assertRaisesRegex(RuntimeError, 'original queue'): CONTROL.require_unattempted(item)
        archive = CONTROL.records.STATE / 'queue_archive.jsonl'
        with patch.object(CONTROL.Path, 'exists', autospec=True, side_effect=lambda path: path == archive), \
                patch.object(CONTROL.Path, 'open', return_value=io.StringIO(json.dumps(dict(signature=item['signature'])) + '\n')), \
                patch.object(CONTROL.records, 'queue_tasks', return_value=[]):
            with self.assertRaisesRegex(RuntimeError, 'archived'): CONTROL.require_unattempted(item)
        for key, bad in ((CONTROL.REVIEW, dict(review, independent='HOLD')),
                         (CONTROL.INPUT_INDEPENDENT, dict(independent, task_id='t28621'))):
            with patch.object(CONTROL, 'read', side_effect=dict(values, **{key: bad}).__getitem__), \
                    patch.object(CONTROL.access, 'KeyObservationSession') as opened:
                with self.assertRaises(RuntimeError): CONTROL.prepare()
                opened.assert_not_called()

    def test_first_selected_failure_stops_CLI_retains_Result_and_cleans_environment(self):
        worker = CONTROL.worker_module(); old_prepared = prepared(); case = CONTROL.CASES[0]
        selected = session(SimpleNamespace(returncode=1, stdout='not JSON', stderr='one selected failure'))
        with patch.object(CONTROL, 'require_reviews', return_value=worker), patch.object(CONTROL, 'require_unattempted'), \
                patch.object(CONTROL, 'read', return_value=old_prepared), patch.object(CONTROL, 'save') as save, \
                patch.object(CONTROL.access, 'KeyObservationSession', return_value=selected), \
                patch.object(CONTROL.access.transport, 'python_command', return_value='wire') as command, \
                patch.object(CONTROL.subprocess, 'run') as cli, patch.object(CONTROL.json, 'loads') as parse, \
                patch.object(CONTROL.protocol, 'submit', side_effect=AssertionError('retired actual submit')):
            with self.assertRaisesRegex(RuntimeError, 'no later remote/CLI/replay'): CONTROL.submit(case, 'node003')
            self.assertEqual(selected.node.call_count, 1); cli.assert_not_called(); parse.assert_not_called()
            self.assertEqual(save.call_args_list[-1].args, (case + '.visibility',
                dict(selected_gateway='GPU2', returncode=1, stdout='not JSON', stderr='one selected failure')))
            self.assertEqual(command.call_args.args[2], worker.SNAPSHOT.as_posix())
            self.assertEqual(command.call_args.args[4], worker.PYTHON.as_posix())
        with patch.dict(CONTROL.os.environ, {key: 'temporary-synthetic-only' for key in CONTROL.access.PASSWORD_ENVIRONMENTS}), \
                patch.object(CONTROL, 'submit', side_effect=RuntimeError('held')), patch.object(CONTROL, 'save'), redirect_stdout(io.StringIO()):
            self.assertEqual(CONTROL.main(['submit', '--case', case, '--node', 'node003']), 2)
            self.assertTrue(all(key not in CONTROL.os.environ for key in CONTROL.access.PASSWORD_ENVIRONMENTS))

    def test_first_sole_CLI_and_case_specific_original_token_small_copy(self):
        worker = CONTROL.worker_module(); case = CONTROL.CASES[1]; item = CONTROL.descriptor(case, 'node003'); old_prepared = prepared()
        task = dict(id='t90012', signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=1,
            ram_mb=4096, allowed_nodes=['node003'], max_auto_retry=0, node='node003', status='done', exit_code=0,
            exit_status_token='original-synthetic-token', exit_status_path='/tmp/scheduleurm_exit_t90012_fixed', log_path='/tmp/sched_t90012.log')
        facts = dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', case=case, node='node003', uid=1004, gid=1008,
            resource_ready=True, arrays_read=False, scientific_execution=False, captured_epoch=999.,
            runtime=dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1'),
            inputs=[dict(role=role, path=row['path'], ready=True) for role, row in worker.source_inputs(case).items()])
        selected = session(SimpleNamespace(returncode=0, stdout=json.dumps(facts), stderr=''))
        with patch.object(CONTROL, 'require_reviews', return_value=worker), patch.object(CONTROL, 'require_unattempted'), \
                patch.object(CONTROL, 'read', return_value=old_prepared), patch.object(CONTROL, 'save'), \
                patch.object(CONTROL.access, 'KeyObservationSession', return_value=selected), \
                patch.object(CONTROL.access.transport, 'python_command', return_value='wire'), patch.object(CONTROL.time, 'time', return_value=1000.), \
                patch.object(CONTROL.records, 'exact_queue_records', return_value={'t90012': task}), \
                patch.object(CONTROL.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stdout='submitted t90012\n', stderr='')) as cli:
            receipt = CONTROL.submit(case, 'node003'); argv = cli.call_args.args[0]
            self.assertEqual(cli.call_count, 1); self.assertEqual(argv[argv.index('--max-auto-retry') + 1], '0')
            self.assertIn('--protect-from-auto-eviction', argv); self.assertIn('--skip-launch-staging', argv)
            self.assertEqual(cli.call_args.kwargs['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'], '0')
            self.assertTrue(all(key not in cli.call_args.kwargs['env'] for key in CONTROL.access.PASSWORD_ENVIRONMENTS))
            self.assertFalse(receipt['scientific_acceptance'])
        body = json.dumps(dict(schema=worker.NAME, scheduler_task_id='t90012', case=case, node='node003', uid=1004, gid=1008)).encode()
        observed = dict(task_id='t90012', node='node003', original_exit_code=0, original_exit_token_matches=True,
            data_base64=base64.b64encode(body).decode(), bytes=len(body))
        selected = session(SimpleNamespace(returncode=0, stdout=json.dumps(observed), stderr=''))
        with patch.object(CONTROL, 'require_reviews', return_value=worker), patch.object(CONTROL, 'read', return_value=receipt), \
                patch.object(CONTROL, 'save'), patch.object(CONTROL.records, 'exact_queue_records', return_value={'t90012': task}), \
                patch.object(CONTROL.access, 'KeyObservationSession', return_value=selected), \
                patch.object(CONTROL.access.transport, 'python_command', return_value='wire') as command, \
                patch.object(CONTROL.Path, 'mkdir'), patch.object(CONTROL.Path, 'open') as opened, \
                patch.object(CONTROL.Path, 'read_bytes', return_value=body):
            report = CONTROL.collect(case)
            self.assertIs(command.call_args.args[0], CONTROL.protocol.SMALL_SOURCE)
            self.assertEqual(command.call_args.args[4], task['exit_status_token'])
            opened.assert_called_once_with('xb'); self.assertLessEqual(report['original_bytes'], 32768)
            self.assertEqual(report['case'], case); self.assertTrue(report['first_copy_bytes_compared'])
            self.assertFalse(report['scientific_acceptance'])


if __name__ == '__main__': unittest.main()
