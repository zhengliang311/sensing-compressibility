"""FIRST5 memory contracts for the new existing-JSON localization request."""
from contextlib import redirect_stdout
import copy
import io
import json
import math
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from scripts.revision import observe_webtris_high_budget_site_errors_once_20261113_r1 as consumer


def fixture():
    ids = ['%05d' % i for i in range(743)]
    sentinel = ids[668:]
    missing = set(ids[645:649])
    scores, sources = [], []
    for k, start in zip((372,492,520),(400,500,600)):
        selected = ids[:k]
        sites = []
        for i, site_id in enumerate(ids):
            count = 0 if site_id in missing else 2016
            if not count:
                row = dict(physical_id=site_id, observed_count=0, rmse=None, mae=None,
                    sum_squared_error=None, matched_reference_sum_squared_error=None,
                    skill=None, skill_undefined_reason='no_observed_truth')
            else:
                error = 0.0 if i < k else (1e8*(i-start+1) if start <= i < start+5 else float(i+1))
                ref = 0.0 if i < k else 100000.0
                rmse = math.sqrt(error/count)
                row = dict(physical_id=site_id, observed_count=count, rmse=rmse, mae=rmse/2,
                    sum_squared_error=error, matched_reference_sum_squared_error=ref,
                    skill=1-error/ref if ref else None,
                    skill_undefined_reason=None if ref else 'zero_matched_reference_SSE')
            sites.append(row)
        views = {}
        for name, population in (('all_network',ids),('fixed_sentinel',sentinel),('dynamic_unretained',ids[k:])):
            available = [s for s in sites if s['physical_id'] in population and s['observed_count']]
            n = sum(s['observed_count'] for s in available)
            sse = math.fsum(s['sum_squared_error'] for s in available)
            reference = math.fsum(s['matched_reference_sum_squared_error'] for s in available)
            views[name] = dict(target_observation_count=n, prediction_on_observed_count=n,
                requested_target_count=len(population)*2016, prediction_coverage_given_observed_truth=1.0,
                sum_squared_error=sse, matched_reference_sum_squared_error=reference,
                matched_reference_rmse_original=math.sqrt(reference/n), skill=1-sse/reference,
                skill_undefined_reason=None, rmse_original=math.sqrt(sse/n),
                mae_original=math.fsum(s['mae']*s['observed_count'] for s in available)/n,
                zero_observation_node_count=len(population)-len(available))
        score = dict(case='webtris_l0', budget=k, unit='vehicles_per_15_minute_reporting_interval',
                     selected_physical_ids=selected, fixed_sentinel_physical_ids=sentinel, views=views, sites=sites)
        scores.append(json.loads(json.dumps(score)))
        sources.append(dict(budget=k,path=consumer.OUTPUT+'/k%04d/score.json'%k,views=copy.deepcopy(views)))
    scope = dict(case='webtris_l0',budgets=[372,492,520],N=743,sentinel_count=75,validation_rows=2016,
                 unit='vehicles_per_15_minute_reporting_interval',sources=sources,max_source_bytes=2097152,max_response_bytes=32768)
    return scores, scope


class ExistingSiteScoreLocalization(unittest.TestCase):
    def test_real_743_site_json_shape_preserves_null_rows_and_cross_budget_membership(self):
        scores, scope = fixture()
        result = consumer.summarize(scores, scope)
        self.assertEqual(len(result['results']), 3)
        self.assertEqual(len(result['top5_union']), 15)
        self.assertEqual([r['views']['all_network']['zero_observation_node_count'] for r in result['results']], [4]*3)
        self.assertEqual([r['views']['fixed_sentinel']['zero_observation_node_count'] for r in result['results']], [0]*3)
        self.assertEqual(result['results'][0]['top5'][0]['physical_id'], '00404')
        crossing = next(r for r in result['top5_union'] if r['physical_id']=='00404')
        self.assertEqual([r['selected'] for r in crossing['by_budget']], [False,True,True])
        self.assertEqual(crossing['by_budget'][1]['sum_squared_error'], 0.0)
        self.assertLess(len(json.dumps(result,allow_nan=False).encode()),32768)
        self.assertFalse(result['arrays_read'])
        self.assertFalse(result['remote_files_written'])
        self.assertFalse(result['prediction_or_model_recomputed'])

    def test_supported_incomplete_or_wrong_site_axis_case_prefix_and_missingness_stop(self):
        mutations = (
            lambda s: s[1]['sites'].pop(),
            lambda s: s[1]['sites'][1].update(physical_id=s[1]['sites'][0]['physical_id']),
            lambda s: s[1].update(case='eea_l0'),
            lambda s: s[1]['selected_physical_ids'].reverse(),
            lambda s: s[1]['sites'][645].update(sum_squared_error=0.0),
        )
        for mutation in mutations:
            scores, scope = fixture(); mutation(scores)
            with self.assertRaises(ValueError):consumer.summarize(scores,scope)

    def test_new_per_site_sum_must_agree_with_retained_complete_and_score_views(self):
        for target in ('score','complete'):
            scores, scope = fixture()
            destination = scores[2] if target=='score' else scope['sources'][2]
            destination['views']['all_network']['sum_squared_error'] += 1000000
            with self.assertRaisesRegex(ValueError,'scalar mismatch'):
                consumer.summarize(scores,scope)

    def test_exact_generated_remote_program_only_reads_three_bounded_json_files(self):
        scores, scope = fixture()
        bodies = {r['path']:json.dumps(score).encode() for score,r in zip(scores,scope['sources'])}
        source=consumer.remote_source();opened=[]
        def opening(path,mode):
            key=path.as_posix()
            self.assertEqual(mode,'rb');opened.append(key);return io.BytesIO(bodies[key])
        output=io.StringIO()
        with patch.object(Path,'open',opening), patch('socket.gethostname',return_value='node004'), \
                patch('os.getuid',return_value=1004,create=True), patch('os.getgid',return_value=1008,create=True), \
                patch('sys.argv',['json-only',json.dumps(scope)]), redirect_stdout(output):
            exec(source,{})
        result=json.loads(output.getvalue())
        self.assertEqual(opened,[r['path'] for r in scope['sources']])
        self.assertEqual(result['source_bytes'],[len(bodies[x]) for x in opened])
        self.assertEqual(result['node'],'node004')
        self.assertLessEqual(len(output.getvalue().encode()),32768)
        # The second input exceeds the declared real-JSON bound: the third must not be opened.
        opened.clear();bodies[scope['sources'][1]['path']]=b'x'*(2097152+1)
        with patch.object(Path,'open',opening), patch('socket.gethostname',return_value='node004'), \
                patch('os.getuid',return_value=1004,create=True), patch('os.getgid',return_value=1008,create=True), \
                patch('sys.argv',['json-only',json.dumps(scope)]):
            with self.assertRaisesRegex(RuntimeError,'2MiB'):exec(source,{})
        self.assertEqual(opened,[r['path'] for r in scope['sources'][:2]])

    def test_selected_request_result_retained_before_parse_failure_no_extra_request(self):
        _,scope=fixture();saved=[];session=MagicMock();session.selected_gateway='GPU2'
        session.node.return_value=SimpleNamespace(returncode=1,stdout='retained partial',stderr='failed')
        factory=MagicMock();factory.return_value.__enter__.return_value=session
        with patch.object(consumer,'load_scope',return_value=scope), \
                patch.object(consumer,'save',side_effect=lambda label,value:saved.append((label,value))), \
                patch.object(consumer.protocol,'keys',return_value={}), \
                patch.object(consumer.access,'KeyObservationSession',factory):
            with self.assertRaisesRegex(RuntimeError,'failed/incomplete'):consumer.observe()
        self.assertEqual([r[0] for r in saved],['intent','capture'])
        self.assertEqual(saved[1][1],dict(selected_gateway='GPU2',returncode=1,stdout='retained partial',stderr='failed'))
        factory.assert_called_once();session.node.assert_called_once()


if __name__=='__main__':unittest.main()
