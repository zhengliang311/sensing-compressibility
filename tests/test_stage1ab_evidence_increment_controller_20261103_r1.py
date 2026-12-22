"""FIRST3 for this new fixed controller only; memory mocks, no remote or CLI."""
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
SPEC = importlib.util.spec_from_file_location('new_evidence_increment_controller',
    ROOT / 'scripts/revision/prepare_submit_stage1ab_evidence_increment_once_20261103_r1.py')
CONTROL = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(CONTROL)


def worker(family):
    name = CONTROL.FAMILIES[family]
    root = Path('/home/zhengliang01/scheduleurm_work/fixed-synthetic-controller-case')
    output = root / 'data' / name
    ram = 1024 if family == 'energy' else 4096
    return SimpleNamespace(NAME=name, ROOT=root, OUTPUT=output, SNAPSHOT=root / 'code_snapshots' / name,
        PYTHON=Path('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'),
        NODES=tuple('node%03d' % i for i in range(1, 7)),
        binding_definition=lambda: dict(execution=dict(cpu_cores=1, ram_mib=ram, timeout_seconds=300,
            max_auto_retry=0, result_sync=False)),
        specification=lambda case: dict(output=(output / case).as_posix()),
        source_inputs=lambda *args: dict(canonical=dict(path=(root / 'fixed.json').as_posix(), max_bytes=65536)))


def inventory(family):
    return b'new paired source wire', [dict(name=CONTROL.FAMILIES[family] + ext, bytes=21) for ext in ('.py', '.json')]


def prepared(family):
    return dict(state='NEW_INCREMENT_SOURCE_PAIR_INSTALLED_ONLY', family=family, members=inventory(family)[1],
        snapshot=worker(family).SNAPSHOT.as_posix(), scientific_execution=False)


def session(reply):
    value = MagicMock(); value.__enter__.return_value = value; value.selected_gateway = 'GPU2'
    value.node.return_value = reply
    return value


class FirstEvidenceIncrementController(unittest.TestCase):
    def test_first_five_distinct_POSIX_identities_and_two_new_source_placements(self):
        with patch.object(CONTROL, 'worker_module', side_effect=worker):
            items = [CONTROL.descriptor(family, case, 'node002') for family, cases in CONTROL.CASES.items() for case in cases]
        self.assertEqual(len(items), 5)
        self.assertEqual(len({item['signature'] for item in items}), 5)
        self.assertEqual(len({item['output'] for item in items}), 5)
        self.assertTrue(all('\x5c' not in item['command'] + item['cwd'] + item['output'] for item in items))
        self.assertTrue(all(item['max_auto_retry'] == 0 and item['result_sync'] is False and '--write' in item['command'] for item in items))
        self.assertEqual(CONTROL.CONTROLLER, 'scripts/revision/prepare_submit_stage1ab_evidence_increment_once_20261103_r1.py')
        selected = MagicMock(); selected.__enter__.return_value = selected; selected.selected_gateway = 'GPU2'
        stdin, stdout, stderr = MagicMock(), MagicMock(), MagicMock()
        selected.hpc.exec_command.return_value = stdin, stdout, stderr
        stdout.channel.recv_exit_status.return_value = 0; stderr.read.return_value = b''
        with patch.object(CONTROL, 'require_reviews', side_effect=worker), patch.object(CONTROL, 'members', side_effect=inventory), \
                patch.object(CONTROL, 'save'), patch.object(CONTROL.access, 'KeyObservationSession', return_value=selected), \
                patch.object(CONTROL.access.transport, 'python_command', return_value='wire') as command, \
                patch.object(CONTROL.protocol, 'prepare', side_effect=AssertionError('retired actual prepare')):
            for family in CONTROL.FAMILIES:
                stdout.read.return_value = json.dumps(dict(state='NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY',
                    members=inventory(family)[1], first_copy_bytes_compared=True)).encode()
                self.assertEqual(CONTROL.prepare(family), prepared(family))
            self.assertEqual(command.call_count, 2)
            for call, family in zip(command.call_args_list, CONTROL.FAMILIES):
                self.assertEqual(call.args[1], worker(family).SNAPSHOT.as_posix())
                self.assertEqual(call.args[3], worker(family).OUTPUT.as_posix())
                self.assertIs(call.args[0], CONTROL.protocol.INSTALL)

    def test_first_failed_node_Result_retained_stops_CLI_and_main_cleans_four_names(self):
        selected = session(SimpleNamespace(returncode=1, stdout='not JSON', stderr='one selected failure'))
        with patch.object(CONTROL, 'require_reviews', return_value=worker('energy')), \
                patch.object(CONTROL, 'worker_module', side_effect=worker), patch.object(CONTROL, 'require_unattempted'), \
                patch.object(CONTROL, 'members', side_effect=inventory), patch.object(CONTROL, 'read', return_value=prepared('energy')), \
                patch.object(CONTROL, 'save') as save, patch.object(CONTROL.access, 'KeyObservationSession', return_value=selected), \
                patch.object(CONTROL.access.transport, 'python_command', return_value='wire') as command, \
                patch.object(CONTROL.subprocess, 'run') as cli, patch.object(CONTROL.json, 'loads') as parse, \
                patch.object(CONTROL.protocol, 'submit', side_effect=AssertionError('retired actual submit')):
            with self.assertRaisesRegex(RuntimeError, 'no later remote/CLI/replay'):
                CONTROL.submit('energy', 'energy', 'node002')
            self.assertEqual(selected.node.call_count, 1); cli.assert_not_called(); parse.assert_not_called()
            self.assertEqual(save.call_args_list[-1].args, ('energy.energy.visibility',
                dict(selected_gateway='GPU2', returncode=1, stdout='not JSON', stderr='one selected failure')))
            self.assertEqual(command.call_args.args[2], worker('energy').SNAPSHOT.as_posix())
            self.assertEqual(command.call_args.args[4], worker('energy').PYTHON.as_posix())
        with patch.dict(CONTROL.os.environ, {name: 'temporary-synthetic-only' for name in CONTROL.access.PASSWORD_ENVIRONMENTS}), \
                patch.object(CONTROL, 'submit', side_effect=RuntimeError('held')), patch.object(CONTROL, 'save'), redirect_stdout(io.StringIO()):
            self.assertEqual(CONTROL.main(['submit', '--family', 'energy', '--node', 'node002']), 2)
            self.assertTrue(all(name not in CONTROL.os.environ for name in CONTROL.access.PASSWORD_ENVIRONMENTS))

    def test_first_sole_CLI_flags_actual_receipt_and_small_original_token_copy(self):
        with patch.object(CONTROL, 'worker_module', side_effect=worker):
            item = CONTROL.descriptor('energy', 'energy', 'node002')
        task = dict(id='t90001', signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=1,
            ram_mb=1024, allowed_nodes=['node002'], max_auto_retry=0, node='node002', status='done', exit_code=0,
            exit_status_token='original-synthetic-token', exit_status_path='/tmp/scheduleurm_exit_t90001_fixed', log_path='/tmp/sched_t90001.log')
        facts = dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node='node002', case='energy', uid=1004, gid=1008,
            resource_ready=True, arrays_read=False, scientific_execution=False, captured_epoch=999.,
            runtime=dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1'),
            inputs=[dict(role=role, path=row['path'], ready=True) for role, row in worker('energy').source_inputs().items()])
        selected = session(SimpleNamespace(returncode=0, stdout=json.dumps(facts), stderr=''))
        with patch.object(CONTROL, 'require_reviews', return_value=worker('energy')), patch.object(CONTROL, 'worker_module', side_effect=worker), \
                patch.object(CONTROL, 'require_unattempted'), patch.object(CONTROL, 'members', side_effect=inventory), \
                patch.object(CONTROL, 'read', return_value=prepared('energy')), patch.object(CONTROL, 'save'), \
                patch.object(CONTROL.access, 'KeyObservationSession', return_value=selected), \
                patch.object(CONTROL.access.transport, 'python_command', return_value='wire'), patch.object(CONTROL.time, 'time', return_value=1000.), \
                patch.object(CONTROL.records, 'exact_queue_records', return_value={'t90001': task}), \
                patch.object(CONTROL.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stdout='submitted t90001\n', stderr='')) as cli:
            receipt = CONTROL.submit('energy', 'energy', 'node002')
            self.assertEqual(cli.call_count, 1); argv = cli.call_args.args[0]
            self.assertEqual(argv[argv.index('--max-auto-retry') + 1], '0')
            self.assertIn('--protect-from-auto-eviction', argv); self.assertIn('--skip-launch-staging', argv)
            self.assertEqual(cli.call_args.kwargs['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'], '0')
            self.assertTrue(all(name not in cli.call_args.kwargs['env'] for name in CONTROL.access.PASSWORD_ENVIRONMENTS))
            self.assertFalse(receipt['scientific_acceptance'])
        original = dict(schema=worker('energy').NAME, scheduler_task_id='t90001', node='node002', uid=1004, gid=1008)
        body = json.dumps(original).encode()
        observed = dict(task_id='t90001', node='node002', original_exit_code=0, original_exit_token_matches=True,
            data_base64=base64.b64encode(body).decode(), bytes=len(body))
        selected = session(SimpleNamespace(returncode=0, stdout=json.dumps(observed), stderr=''))
        with patch.object(CONTROL, 'require_reviews', return_value=worker('energy')), patch.object(CONTROL, 'worker_module', side_effect=worker), \
                patch.object(CONTROL, 'read', return_value=receipt), patch.object(CONTROL, 'save'), \
                patch.object(CONTROL.records, 'exact_queue_records', return_value={'t90001': task}), \
                patch.object(CONTROL.access, 'KeyObservationSession', return_value=selected), \
                patch.object(CONTROL.access.transport, 'python_command', return_value='wire') as command, \
                patch.object(CONTROL.Path, 'mkdir'), patch.object(CONTROL.Path, 'open') as opened, \
                patch.object(CONTROL.Path, 'read_bytes', return_value=body):
            result = CONTROL.collect('energy', 'energy')
            self.assertEqual(selected.node.call_count, 1)
            self.assertIs(command.call_args.args[0], CONTROL.protocol.SMALL_SOURCE)
            self.assertEqual(command.call_args.args[4], task['exit_status_token'])
            opened.assert_called_once_with('xb')
            self.assertEqual(result['original_bytes'], len(body)); self.assertFalse(result['scientific_acceptance'])


if __name__ == '__main__': unittest.main()
