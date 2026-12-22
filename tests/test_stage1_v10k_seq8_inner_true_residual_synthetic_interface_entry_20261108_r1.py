"""FIRST new caller contracts; no probe, remote session, CLI or scientific data."""
import ast
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / 'scripts/revision/prepare_submit_stage1_v10k_seq8_inner_true_residual_synthetic_interface_once_20261108_r1.py'
spec = importlib.util.spec_from_file_location('new_synthetic_interface_caller', PATH)
caller = importlib.util.module_from_spec(spec); spec.loader.exec_module(caller)
worker = caller.worker


def prepared_values():
    libraries = dict(new_slepc_mapped=caller.NEW_LIBRARY, original_petsc_mapped=caller.PETSC_LIBRARY)
    return {
        caller.REVIEW: dict(independent='PASS', reviewed_worker='scripts/revision/' + worker.NAME + '.py',
            reviewed_config='configs/' + worker.NAME + '.json', reviewed_controller=caller.CONTROLLER),
        caller.FIRST: dict(state='PASS_FIRST_NEW_SYNTHETIC_INTERFACE_CONTRACTS_ONLY', python_exit=0),
        caller.BUILD_MAIN: dict(state='PASS_NEW_EXCLUSIVE_SLEPC_BUILD_AND_IMPORT_BINDING_SOFTWARE_ONLY',
            task_id='t30790', original_exit_code=0, accepted_scope=libraries),
        caller.BUILD_INDEPENDENT: dict(independent='PASS', state='PASS_SOFTWARE_ONLY', task_id='t30790',
            software_acceptance=dict(accepted=True, **libraries)),
        'configs/' + worker.NAME + '.json': worker.binding_definition(),
    }


class FirstSyntheticInterfaceEntry(unittest.TestCase):
    def test_new_review_first_and_accepted_build_before_any_session(self):
        values = prepared_values()
        with patch.object(caller, 'read', side_effect=values.__getitem__), patch.object(caller.access, 'KeyObservationSession') as session:
            caller.require_prepared()
            values[caller.FIRST] = dict(state='PREPARED_NOT_RUN', python_exit=None)
            with self.assertRaisesRegex(RuntimeError, 'review and FIRST'): caller.require_prepared()
            values = prepared_values()
            values[caller.BUILD_INDEPENDENT]['software_acceptance']['new_slepc_mapped'] = '/old/libslepc.so'
            with patch.object(caller, 'read', side_effect=values.__getitem__):
                with self.assertRaisesRegex(RuntimeError, 'accepted t30790'): caller.require_prepared()
            session.assert_not_called()

    def test_one_software_descriptor_and_consumed_identity_do_not_rebuild(self):
        item = caller.descriptor('node003')
        self.assertEqual((item['case'], item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']),
            ('interface', 1, 4096, 0, False))
        self.assertEqual(item['output'], (worker.OUTPUT / 'interface').as_posix())
        self.assertIn(worker.NAME, item['signature'])
        self.assertTrue(item['command'].startswith('/usr/bin/timeout --kill-after=30s 300s '))
        self.assertIn('--case interface --write', item['command'])
        self.assertNotIn('exclusive_build_20261108_r1.py', item['command'])
        self.assertNotIn('stage1_slepc_spectrum_slice.py', item['command'])
        with self.assertRaises(ValueError): caller.descriptor('node007')
        with patch.object(Path, 'exists', return_value=True), patch.object(caller.records, 'queue_tasks') as queue:
            with self.assertRaisesRegex(RuntimeError, 'already consumed'): caller.require_unattempted(item)
            queue.assert_not_called()
        with patch.object(Path, 'exists', return_value=False), patch.object(caller.records, 'queue_tasks', return_value=[dict(signature=item['signature'])]):
            with self.assertRaisesRegex(RuntimeError, 'original queue'): caller.require_unattempted(item)
        ast.parse(caller.NODE, feature_version=(3, 10))
        self.assertIn('pathlib.Path(output).exists()', caller.NODE)
        self.assertNotIn('pathlib.Path(base).exists()', caller.NODE)
        self.assertIn('resource_ready=mem>=4096*1024 and affinity>=1 and load<=affinity-1', caller.NODE)

    def test_selected_admission_failure_is_retained_before_parse_and_stops_cli(self):
        inventory = [dict(name=worker.NAME + '.py', bytes=1), dict(name=worker.NAME + '.json', bytes=2)]
        captured = []
        with patch.object(caller, 'require_prepared'), patch.object(caller, 'require_unattempted'), \
                patch.object(caller, 'members', return_value=(b'', inventory)), \
                patch.object(caller, 'read', return_value=caller.prepared_record(inventory)), \
                patch.object(caller, 'save', side_effect=lambda label, value: captured.append((label, value))), \
                patch.object(caller.access, 'KeyObservationSession') as session_type, \
                patch.object(caller.subprocess, 'run') as cli:
            session = session_type.return_value.__enter__.return_value
            session.selected_gateway = 'GPU2'
            session.node.return_value = SimpleNamespace(returncode=1, stdout='unparsed original failure', stderr='small failure')
            with self.assertRaisesRegex(RuntimeError, 'selected interface-control request failed'):
                caller.submit('node003')
            session.node.assert_called_once()
            cli.assert_not_called()
        self.assertEqual([label for label, _ in captured], ['submission_intent', 'visibility'])
        self.assertEqual(captured[-1][1]['stdout'], 'unparsed original failure')
        self.assertEqual(captured[-1][1]['returncode'], 1)

    def test_nonterminal_collection_has_no_session_and_success_scope_is_synthetic(self):
        item = caller.descriptor('node002')
        receipt = dict(item, state='SYNTHETIC_INNER_INTERFACE_SUBMITTED_NOT_ACCEPTED', task_id='t900001', scientific_acceptance=False)
        task = dict(id='t900001', status='running', signature=item['signature'], cmd=item['command'],
            cwd=item['cwd'], allowed_nodes=['node002'], cpu_cores=1, ram_mb=4096, max_auto_retry=0)
        with patch.object(caller, 'require_prepared'), patch.object(caller, 'read', return_value=receipt), \
                patch.object(caller.records, 'exact_queue_records', return_value={'t900001': task}), \
                patch.object(caller.access, 'KeyObservationSession') as session, patch.object(caller, 'save') as save:
            self.assertEqual(caller.collect()['state'], 'INTERFACE_NOT_TERMINAL_NO_SESSION')
            session.assert_not_called(); save.assert_not_called()
        wanted = caller.expected_complete('t900001', 'node002')
        self.assertEqual((wanted['schema'], wanted['case'], wanted['scheduler_task_id']), (worker.NAME, 'interface', 't900001'))
        for key in ('inner_runtime_observed', 'synthetic_only', 'EPS_PC_matrix_constructed', 'synthetic_solve_executed'):
            self.assertIs(wanted[key], True)
        for key in ('scientific_arrays_read', 'scientific_solve_executed', 'scientific_solve_released', 'scientific_acceptance'):
            self.assertIs(wanted[key], False)


if __name__ == '__main__': unittest.main()
