"""First new progress-build controller contracts with no Session or CLI effects."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from scripts.revision import prepare_submit_stage1_v10k_seq8_inner_progress_exclusive_build_once_20261112_r1 as control


class ProgressBuildController(unittest.TestCase):
    def test_new_specific_authority_source_pair_and_fixed_software_task(self):
        w = control.worker
        values = {
            control.REVIEW: dict(independent='PASS',reviewed_worker='scripts/revision/'+w.NAME+'.py',
                reviewed_config='configs/'+w.NAME+'.json',reviewed_controller=control.CONTROLLER),
            control.FIRST: dict(state='PASS_FIRST_NEW_PROGRESS_BUILD_CONTRACTS_ONLY',python_exit=0),
            control.AUTHORITY: dict(state='HUMAN_AUTHORIZED_INDEPENDENT_BOUNDED_INNER_DIAGNOSTIC_COPY_AND_SINGLE_RUN',
                interval=[.9875,.9890625],preserved=dict(old_environment_untouched=True,old_tasks_not_replayed=True,
                    solver_tolerance=1e-9,final_residual_max=1e-7,boundary_exclusion=1e-8,watchdog_seconds=82800,resource_policy_unchanged=True)),
            control.PREVIOUS: dict(scheduler_task_id='t30790',
                state='EXCLUSIVE_SLEPC_BUILD_AND_IMPORT_BINDING_COMPLETE_INNER_RUNTIME_STILL_UNOBSERVED',patch_marker=w.PREVIOUS_MARKER,
                binding=dict(new_slepc_mapped=(w.ORIGINAL/w.ARCH/'lib/libslepc.so.3.14.2').as_posix(),original_petsc_mapped=w.PETSC_LIBRARY.as_posix())),
            control.SOURCE_FACTS: dict(state='NEW_INSTALLED_SOURCE_FACTS_ACCEPTED_NO_NEW_SOLVER_OR_LIBRARY_CHANGE',main_source_disposition='PASS'),
            'configs/'+w.NAME+'.json': w.binding_definition()}
        with patch.object(control,'read',side_effect=values.__getitem__), patch.object(control.access,'KeyObservationSession') as session:
            control.require_prepared()
            values[control.AUTHORITY]['interval']=[.9875,.990625]
            with self.assertRaisesRegex(RuntimeError,'direct diagnostic authority'):
                control.require_prepared()
            values[control.FIRST]['python_exit']=None
            with self.assertRaisesRegex(RuntimeError,'review and FIRST'):
                control.require_prepared()
            session.assert_not_called()
        item=control.descriptor('node002')
        self.assertEqual((item['cpu_cores'],item['ram_mib'],item['max_auto_retry'],item['result_sync']),(4,8192,0,False))
        self.assertTrue(item['command'].startswith('/usr/bin/timeout --kill-after=30s 7200s env '))
        self.assertIn('--case build --write',item['command'])
        self.assertNotIn('spectrum_slice.py',item['command'])
        with self.assertRaises(ValueError): control.descriptor('node007')
        wire,inventory=control.members()
        self.assertLessEqual(len(wire),65536)
        self.assertEqual([r['name'] for r in json.loads(wire)],[w.NAME+'.py',w.NAME+'.json'])
        self.assertEqual(len(inventory),2)
        ast.parse(control.NODE,feature_version=(3,10))
        self.assertIn("('expected_derived_size' not in row or size==row['expected_derived_size'])",control.NODE)

    def test_failed_selected_admission_retains_original_result_before_cli(self):
        wire,inventory=control.members()
        session=MagicMock(); session.selected_gateway='GPU1'
        session.node.return_value=SimpleNamespace(returncode=1,stdout='partial actual admission',stderr='source unavailable')
        factory=MagicMock(); factory.return_value.__enter__.return_value=session
        saved=[]
        with patch.object(control,'require_prepared'), patch.object(control,'require_unattempted'), \
                patch.object(control,'members',return_value=(wire,inventory)), \
                patch.object(control,'read',return_value=control.prepared_record(inventory)), \
                patch.object(control,'save',side_effect=lambda label,value:saved.append((label,value))), \
                patch.object(control.access,'KeyObservationSession',factory), \
                patch.object(control.subprocess,'run') as cli:
            with self.assertRaisesRegex(RuntimeError,'no later remote/CLI/replay'):
                control.submit('node002')
            self.assertEqual([label for label,_ in saved],['submission_intent','visibility'])
            self.assertEqual(saved[-1][1],dict(selected_gateway='GPU1',returncode=1,stdout='partial actual admission',stderr='source unavailable'))
            factory.assert_called_once(); session.node.assert_called_once(); cli.assert_not_called()
        self.assertFalse(control.terminal_exit_candidate(dict(status='running',exit_code=0)))
        self.assertFalse(control.terminal_exit_candidate(dict(status='running',exit_code=0,terminal_transition_deferred=True)))
        self.assertTrue(control.terminal_exit_candidate(dict(status='running',exit_code=0,terminal_transition_deferred=True,backend_finished_at=1.0)))


if __name__=='__main__': unittest.main()
