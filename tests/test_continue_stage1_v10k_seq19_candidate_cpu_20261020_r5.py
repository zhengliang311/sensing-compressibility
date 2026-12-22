"""First six-candidate account scope cases; retain node007 UNKNOWN, no remote."""
import ast
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import continue_stage1_v10k_seq19_candidate_cpu_installed_once_20261020_r5 as scope


class CandidateCpuScope(unittest.TestCase):
    def test_noncandidate_unknown_is_preserved_not_promoted_or_allocated(self):
        unknown=dict(id='t12229',node='node007',status='launching',remote_pids=[],process_group=None,
            exit_status_path=None,exit_status_token=None)
        cpu=dict(id='t1',node='node001',status='running',remote_pids=[10],process_group=10,started_at=1,
            exit_status_path='/tmp/t1',exit_status_token='original-token')
        selected=scope.candidate_records([unknown,cpu]);self.assertEqual(selected,[cpu])
        record=scope.excluded_unknowns([unknown,cpu],5)[0]
        self.assertEqual(record['state_at_retained_capture'],'UNKNOWN_LAUNCHING_NO_EXIT_BINDING')
        self.assertFalse(record['terminal_claimed']);self.assertFalse(record['resource_released'])
        self.assertFalse(record['current_state_reobserved'])
        live,needed=scope.retained.classify_records(selected,{'node001':dict(captured_at_epoch=5,processes=[])})
        self.assertEqual(live,[]);self.assertEqual(needed['node001'],[cpu]);self.assertEqual(needed['node007'],[])

    def test_unknown_cpu_candidate_still_holds_before_original_exit_claim(self):
        cpu=dict(id='t2',node='node003',status='launching',remote_pids=[],process_group=None,
            exit_status_path=None,exit_status_token=None)
        with self.assertRaisesRegex(RuntimeError,'no original exit/token binding'):
            scope.retained.classify_records(scope.candidate_records([cpu]),{'node003':dict(captured_at_epoch=5,processes=[])})

    def test_first_request_failure_retained_no_install_or_prepared_write(self):
        ast.parse(Path(scope.__file__).read_bytes(),feature_version=(3,10))
        saved=[]
        class Session:
            selected_gateway='GPU1'
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def login(self,*args,**kwargs):return SimpleNamespace(returncode=1,stdout='partial actual account',stderr='actual failure')
        with patch.object(scope,'prerequisites',return_value=(dict(run_id='original-installed-run'),[],[])), \
             patch.object(scope,'candidate_records',return_value=[]), \
             patch.object(scope,'save',side_effect=lambda label,value:saved.append((label,value))), \
             patch.object(scope.original.access,'KeyObservationSession',return_value=Session()), \
             patch.object(scope.original,'save') as original_save:
            with self.assertRaisesRegex(RuntimeError,'no later request or replay'):scope.run()
        self.assertEqual([label for label,_ in saved],['intent','scheduler_before','preaccount_target'])
        self.assertEqual(saved[-1][1]['stdout'],'partial actual account')
        original_save.assert_not_called()


if __name__=='__main__':unittest.main()
