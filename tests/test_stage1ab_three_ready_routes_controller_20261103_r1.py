"""First contracts for the new fixed successor descriptor and source interfaces."""
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
SPEC = importlib.util.spec_from_file_location('new_three_ready_control', ROOT / 'scripts/revision/prepare_submit_stage1ab_three_ready_routes_once_20261103_r1.py')
CONTROL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CONTROL)


class NewFixedRoutes(unittest.TestCase):
    def test_first_install_and_node_wire_paths_after_actual_precli_failure(self):
        from unittest.mock import MagicMock
        worker = CONTROL.module('guidance')
        _, inventory = CONTROL.members('guidance')
        session = MagicMock()
        session.__enter__.return_value = session
        session.selected_gateway = 'GPU2'
        incoming, outgoing, error = MagicMock(), MagicMock(), MagicMock()
        outgoing.read.return_value = b''
        error.read.return_value = b''
        outgoing.channel.recv_exit_status.return_value = 0
        session.hpc.exec_command.return_value = (incoming, outgoing, error)
        installed = dict(state='NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY', members=inventory, first_copy_bytes_compared=True)
        with patch.object(CONTROL, 'save'), patch.object(CONTROL, 'require_reviews', return_value=(worker, worker.binding_definition())), \
                patch.object(CONTROL.access, 'KeyObservationSession', return_value=session), \
                patch.object(CONTROL.access.transport, 'python_command', return_value='wire') as command, \
                patch.object(CONTROL, 'retain', return_value=installed):
            CONTROL.prepare('guidance')
            self.assertEqual(command.call_args.args[1], worker.SNAPSHOT.as_posix())
            self.assertEqual(command.call_args.args[3], worker.OUTPUT.as_posix())
        prepared = dict(state='NEW_SUCCESSOR_SOURCE_INSTALLED_ONLY', family='guidance', members=inventory, scientific_execution=False)
        with patch.object(CONTROL, 'save'), patch.object(CONTROL, 'read', return_value=prepared), \
                patch.object(CONTROL, 'require_reviews', return_value=(worker, worker.binding_definition())), \
                patch.object(CONTROL, 'require_unattempted'), patch.object(CONTROL.access, 'KeyObservationSession', return_value=session), \
                patch.object(CONTROL.access.transport, 'python_command', return_value='wire') as command, \
                patch.object(CONTROL, 'retain', side_effect=RuntimeError('stop_after_new_wire_capture')), \
                patch.object(CONTROL.subprocess, 'run') as cli:
            with self.assertRaisesRegex(RuntimeError, 'stop_after_new_wire_capture'):
                CONTROL.submit('guidance', 'guidance', 'node002')
            self.assertEqual(command.call_args.args[2], worker.SNAPSHOT.as_posix())
            self.assertEqual(command.call_args.args[3], worker.OUTPUT.as_posix())
            self.assertEqual(command.call_args.args[4], worker.PYTHON.as_posix())
            cli.assert_not_called()

    def test_first_actual_windows_remote_descriptor_uses_posix_paths(self):
        import shlex
        for family in CONTROL.FAMILIES:
            worker = CONTROL.module(family)
            case = next(iter(worker.CASES)) if family == 'controls' else family
            item = CONTROL.descriptor(family, case, 'node002')
            self.assertTrue(item['cwd'].startswith('/home/zhengliang01/'))
            self.assertTrue(item['output'].startswith('/home/zhengliang01/'))
            self.assertNotIn('\\', item['command'])
            self.assertNotIn('\\', item['cwd'])
            self.assertNotIn('\\', item['output'])
            command = shlex.split(item['command'])
            self.assertIn(worker.PYTHON.as_posix(), command)
            self.assertIn((worker.SNAPSHOT / (worker.NAME + '.py')).as_posix(), command)

    def test_exact_eight_unique_successors_and_existing_resource_proposals(self):
        cases = list(CONTROL.module('controls').CASES)
        items = [CONTROL.descriptor('controls', case, 'node003') for case in cases]
        items += [CONTROL.descriptor('guidance', 'guidance', 'node002'), CONTROL.descriptor('seq20', 'seq20', 'node005')]
        self.assertEqual(len(items), 8)
        self.assertEqual(len({item['signature'] for item in items}), 8)
        self.assertEqual(len({item['output'] for item in items}), 8)
        self.assertEqual([item['ram_mib'] for item in items], [4096] * 7 + [1024])
        self.assertTrue(all(item['cpu_cores'] == 1 and item['max_auto_retry'] == 0 and item['result_sync'] is False for item in items))
        self.assertTrue(all('20261103_r1' in item['command'] and '--write' in item['command'] for item in items))

    def test_fixed_source_wire_and_runtime_only_metadata_interfaces(self):
        for family in CONTROL.FAMILIES:
            wire, inventory = CONTROL.members(family)
            self.assertLessEqual(len(wire), 65536)
            self.assertEqual(len(inventory), 2)
            worker = CONTROL.module(family)
            cases = list(worker.CASES) if family == 'controls' else [family]
            for case in cases:
                inputs = worker.source_inputs(case) if family == 'controls' else worker.source_inputs()
                self.assertIsInstance(inputs, dict)
                self.assertGreater(len(inputs), 1)
                for row in inputs.values():
                    self.assertTrue(row['path'].startswith('/home/zhengliang01/'))
                    self.assertNotIn('\\', row['path'])
                    self.assertTrue(row.get('kind') == 'runtime' or row['max_bytes'] > 0)
        with self.assertRaises(ValueError): CONTROL.descriptor('guidance', 'guidance', 'gpu1')

    def test_failed_selected_result_retained_before_parse_and_stops(self):
        reply = type('Reply', (), dict(returncode=1, stdout='not-json', stderr='one actual failure'))()
        with patch.object(CONTROL, 'save') as save:
            with self.assertRaisesRegex(RuntimeError, 'no later remote/CLI/replay'):
                CONTROL.retain('first', reply, 'GPU2')
            save.assert_called_once_with('first', dict(selected_gateway='GPU2', returncode=1, stdout='not-json', stderr='one actual failure'))


if __name__ == '__main__': unittest.main()
