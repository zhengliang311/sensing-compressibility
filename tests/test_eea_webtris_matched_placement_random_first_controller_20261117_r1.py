"""New first-random identities only; all remote and CLI actions are synthetic."""
import base64
import contextlib
import io
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.revision import prepare_submit_stage2_eea_webtris_matched_placement_random_first_once_20261117_r1 as c
from tests import test_eea_webtris_matched_placement_pilot_controller_20261117_r1 as fixtures


@contextlib.contextmanager
def environment(case='eea_l0', **kwargs):
    with patch.object(fixtures,'c',c), fixtures.environment(case,**kwargs) as e:
        yield e


class OriginalRandomFirstController(unittest.TestCase):
    def test_new_scope_requires_both_accepted_pilots_and_original_frozen_rules(self):
        read=c.read
        review=dict(independent='PASS_RANDOM_FIRST_BLOCKS_ONLY',reviewed_members=[*c.PATHS,c.FREEZE,c.CONTROLLER])
        def chosen(path):return review if path==c.REVIEW else read(path)
        with patch.object(c,'read',side_effect=chosen),patch.object(c.access,'KeyObservationSession') as remote:
            wire,members=c.checked_bundle()
            self.assertEqual([r['name'] for r in members],[c.NAME+'.py',c.NAME+'.json'])
            self.assertLess(len(wire),65536)
            for case in c.worker.CASES:
                item=c.descriptor(case,'node003')
                self.assertEqual(item['shard'],'random00_10')
                self.assertIn('--shard random00_10',item['cmd'])
                inputs=c.required_inputs(case)
                self.assertNotIn('primary_complete',inputs)
                self.assertFalse(any('prediction' in key or 'score_k' in key for key in inputs))
            review['independent']='PASS_DETERMINISTIC_SCORING_PILOTS_ONLY'
            with self.assertRaisesRegex(RuntimeError,'new random first blocks'):c.require_reviews()
            self.assertFalse(remote.called)

    def test_each_case_has_one_new_measured_submit_and_no_automatic_other_shards(self):
        for case in c.worker.CASES:
            with self.subTest(case=case),environment(case) as e:
                c.prepare();receipt=c.submit(case,'node003')
                self.assertEqual(receipt['state'],c.SUBMITTED)
                self.assertEqual(receipt['shard'],'random00_10')
                self.assertEqual(len(e.cli),1)
                self.assertEqual(e.saved[case+'.fresh_admission']['queue_after']['pending_reserved_ram_mib'],7680)
                self.assertEqual(e.cli[0][1]['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'],'0')
                self.assertTrue(all(k not in e.cli[0][1]['env'] for k in c.access.PASSWORD_ENVIRONMENTS))
                with self.assertRaisesRegex(RuntimeError,'already consumed'):c.submit(case,'node003')
                self.assertEqual(c.collect(case)['state'],'NOT_TERMINAL_NO_SESSION')
                self.assertEqual(len(e.requests),2)

    def test_selected_admission_failure_preserves_result_cleans_environment_and_never_submits(self):
        with environment(node_failure=True) as e:
            c.prepare()
            with patch.dict(os.environ,{k:'synthetic-only' for k in c.access.PASSWORD_ENVIRONMENTS}),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(c.main(['submit','--case','eea_l0','--node','node003']),2)
                self.assertTrue(all(k not in os.environ for k in c.access.PASSWORD_ENVIRONMENTS))
            self.assertEqual(e.saved['eea_l0.visibility']['returncode'],1)
            self.assertFalse(e.cli)
            self.assertEqual(len(e.requests),2)

    def test_original_random_summary_only_is_copied_and_recovery_is_not_replayed(self):
        for case in c.worker.CASES:
            with self.subTest(case=case),environment(case) as e:
                c.prepare();c.submit(case,'node003')
                e.tasks['t999996'].update(status='done',node='node003',exit_code=0,exit_status_token='original-token',
                    exit_status_path='/tmp/scheduleurm_exit_t999996_fixture.status',log_path='/tmp/sched_t999996.log')
                session=c.access.KeyObservationSession
                class RandomSummarySession(session):
                    def node(self,node,command,timeout):
                        r=super().node(node,command,timeout)
                        report=json.loads(r.stdout)
                        body=json.loads(base64.b64decode(report['data_base64']))
                        body.update(shard='random00_10',random_range=[0,11],random_scoring_performed=True,
                            primary_prediction_recomputed=False)
                        raw=json.dumps(body).encode()
                        report.update(bytes=len(raw),data_base64=base64.b64encode(raw).decode())
                        return SimpleNamespace(returncode=0,stderr='',stdout=json.dumps(report))
                with patch.object(c.access,'KeyObservationSession',RandomSummarySession):
                    got=c.collect(case)
                    self.assertEqual(got['state'],'RANDOM_FIRST_ORIGINAL_COPIED_PENDING_SERVER_VERIFICATION')
                    self.assertEqual(got['shard'],'random00_10')
                    self.assertFalse(got['scientific_acceptance'])
                    self.assertTrue(got['first_copy_bytes_compared'])
                    with self.assertRaisesRegex(RuntimeError,'collection already consumed'):c.collect(case)
                self.assertEqual([r[1] for r in e.requests],['install','admission','collect'])


if __name__=='__main__':unittest.main()
