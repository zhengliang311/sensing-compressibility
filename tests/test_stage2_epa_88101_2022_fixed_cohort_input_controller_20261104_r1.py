"""FIRST3 controller-only memory contracts; no Session, CLI or scientific I/O."""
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
SPEC = importlib.util.spec_from_file_location('new_shared_epa2022_controller',
    ROOT / 'scripts/revision/prepare_submit_stage2_epa_88101_2022_fixed_cohort_inputs_once_20261104_r1.py')
CONTROL = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(CONTROL)


def prepared():
    worker = CONTROL.worker_module(); _, inventory = CONTROL.members()
    return dict(state='NEW_SHARED_EPA_INPUT_SOURCE_INSTALLED_ONLY', members=inventory,
        snapshot=worker.SNAPSHOT.as_posix(), output=worker.OUTPUT.as_posix(), scientific_execution=False)


def session(reply):
    value = MagicMock(); value.__enter__.return_value = value; value.selected_gateway = 'GPU2'
    value.node.return_value = reply; return value


class FirstSharedEPAController(unittest.TestCase):
    def test_first_real_worker_wire_POSIX_dependencies_and_review_before_Session(self):
        worker = CONTROL.worker_module(); binding = worker.binding_definition()
        authority = json.loads((ROOT / CONTROL.AUTHORITY).read_text(encoding='utf-8'))
        review = dict(independent='PASS', reviewed_controller=CONTROL.CONTROLLER,
            reviewed_worker=CONTROL.WORKER, reviewed_config=CONTROL.CONFIG)
        def read(path): return review if path == CONTROL.REVIEW else authority if path == CONTROL.AUTHORITY else binding
        with patch.object(CONTROL, 'read', side_effect=read):
            self.assertIs(CONTROL.require_reviews(), worker)
        item = CONTROL.descriptor('node003')
        self.assertTrue(all('\x5c' not in item[key] for key in ('command', 'cwd', 'output')))
        self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']), (1, 8192, 0, False))
        self.assertNotIn('--case', item['command']); self.assertIn('7200s', item['command'])
        wire, inventory = CONTROL.members()
        self.assertLessEqual(len(wire), 65536); self.assertEqual(len(inventory), 2)
        inputs = worker.source_inputs(); self.assertEqual(len(inputs), 18)
        self.assertTrue(all(row['path'].startswith('/home/') and '\x5c' not in row['path'] and row['max_bytes'] > 0 for row in inputs.values()))
        ast.parse(CONTROL.NODE, feature_version=(3, 10))
        self.assertIn('pandas.__version__', CONTROL.NODE); self.assertIn("'2.2.3'", CONTROL.NODE)
        bad = dict(review, independent='HOLD')
        with patch.object(CONTROL, 'read', side_effect=lambda path: bad if path == CONTROL.REVIEW else authority), \
                patch.object(CONTROL.access, 'KeyObservationSession') as opened:
            with self.assertRaisesRegex(RuntimeError, 'independent'): CONTROL.prepare()
            opened.assert_not_called()

    def test_first_selected_failure_stops_CLI_and_main_propagates_cleanup(self):
        worker = CONTROL.worker_module(); old_prepared = prepared()
        selected = session(SimpleNamespace(returncode=1, stdout='not JSON', stderr='one selected failure'))
        with patch.object(CONTROL, 'require_reviews', return_value=worker), patch.object(CONTROL, 'require_unattempted'), \
                patch.object(CONTROL, 'read', return_value=old_prepared), patch.object(CONTROL, 'save') as save, \
                patch.object(CONTROL.access, 'KeyObservationSession', return_value=selected), \
                patch.object(CONTROL.access.transport, 'python_command', return_value='wire') as command, \
                patch.object(CONTROL.subprocess, 'run') as cli, patch.object(CONTROL.json, 'loads') as parse, \
                patch.object(CONTROL.protocol, 'submit', side_effect=AssertionError('retired actual submit')):
            with self.assertRaisesRegex(RuntimeError, 'no later remote/CLI/replay'): CONTROL.submit('node003')
            self.assertEqual(selected.node.call_count, 1); cli.assert_not_called(); parse.assert_not_called()
            self.assertEqual(save.call_args_list[-1].args, ('visibility', dict(selected_gateway='GPU2', returncode=1, stdout='not JSON', stderr='one selected failure')))
            self.assertEqual(command.call_args.args[2], worker.SNAPSHOT.as_posix())
            self.assertEqual(command.call_args.args[4], worker.PYTHON.as_posix())
        with patch.dict(CONTROL.os.environ, {key: 'temporary-synthetic-only' for key in CONTROL.access.PASSWORD_ENVIRONMENTS}), \
                patch.object(CONTROL, 'submit', side_effect=RuntimeError('held')), patch.object(CONTROL, 'save'), redirect_stdout(io.StringIO()):
            self.assertEqual(CONTROL.main(['submit', '--node', 'node003']), 2)
            self.assertTrue(all(key not in CONTROL.os.environ for key in CONTROL.access.PASSWORD_ENVIRONMENTS))

    def test_first_sole_CLI_controls_and_original_token_small_exclusive_copy(self):
        worker = CONTROL.worker_module(); item = CONTROL.descriptor('node003'); old_prepared = prepared()
        task = dict(id='t90011', signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=1,
            ram_mb=8192, allowed_nodes=['node003'], max_auto_retry=0, node='node003', status='done', exit_code=0,
            exit_status_token='original-synthetic-token', exit_status_path='/tmp/scheduleurm_exit_t90011_fixed', log_path='/tmp/sched_t90011.log')
        facts = dict(state='EPA2022_SHARED_INPUT_METADATA_RESOURCE_ONLY', node='node003', uid=1004, gid=1008,
            resource_ready=True, measurement_arrays_or_archives_opened=False, scientific_execution=False, captured_epoch=999.,
            runtime=dict(python='3.10.14', numpy='2.1.3', pandas='2.2.3', scipy='1.13.1'),
            inputs=[dict(role=role, path=row['path'], ready=True) for role, row in worker.source_inputs().items()])
        selected = session(SimpleNamespace(returncode=0, stdout=json.dumps(facts), stderr=''))
        with patch.object(CONTROL, 'require_reviews', return_value=worker), patch.object(CONTROL, 'require_unattempted'), \
                patch.object(CONTROL, 'read', return_value=old_prepared), patch.object(CONTROL, 'save'), \
                patch.object(CONTROL.access, 'KeyObservationSession', return_value=selected), \
                patch.object(CONTROL.access.transport, 'python_command', return_value='wire'), patch.object(CONTROL.time, 'time', return_value=1000.), \
                patch.object(CONTROL.records, 'exact_queue_records', return_value={'t90011': task}), \
                patch.object(CONTROL.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stdout='submitted t90011\n', stderr='')) as cli:
            receipt = CONTROL.submit('node003'); argv = cli.call_args.args[0]
            self.assertEqual(cli.call_count, 1); self.assertEqual(argv[argv.index('--max-auto-retry') + 1], '0')
            self.assertIn('--protect-from-auto-eviction', argv); self.assertIn('--skip-launch-staging', argv)
            self.assertEqual(cli.call_args.kwargs['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'], '0')
            self.assertTrue(all(key not in cli.call_args.kwargs['env'] for key in CONTROL.access.PASSWORD_ENVIRONMENTS))
            self.assertFalse(receipt['scientific_acceptance'])
        body = json.dumps(dict(schema=worker.NAME, scheduler_task_id='t90011', node='node003', uid=1004, gid=1008)).encode()
        observed = dict(task_id='t90011', node='node003', original_exit_code=0, original_exit_token_matches=True,
            data_base64=base64.b64encode(body).decode(), bytes=len(body))
        selected = session(SimpleNamespace(returncode=0, stdout=json.dumps(observed), stderr=''))
        with patch.object(CONTROL, 'require_reviews', return_value=worker), patch.object(CONTROL, 'read', return_value=receipt), \
                patch.object(CONTROL, 'save'), patch.object(CONTROL.records, 'exact_queue_records', return_value={'t90011': task}), \
                patch.object(CONTROL.access, 'KeyObservationSession', return_value=selected), \
                patch.object(CONTROL.access.transport, 'python_command', return_value='wire') as command, \
                patch.object(CONTROL.Path, 'mkdir'), patch.object(CONTROL.Path, 'open') as opened, \
                patch.object(CONTROL.Path, 'read_bytes', return_value=body):
            report = CONTROL.collect()
            self.assertIs(command.call_args.args[0], CONTROL.protocol.SMALL_SOURCE)
            self.assertEqual(command.call_args.args[4], task['exit_status_token'])
            opened.assert_called_once_with('xb'); self.assertLessEqual(report['original_bytes'], 32768)
            self.assertTrue(report['first_copy_bytes_compared']); self.assertFalse(report['scientific_acceptance'])


if __name__ == '__main__': unittest.main()
