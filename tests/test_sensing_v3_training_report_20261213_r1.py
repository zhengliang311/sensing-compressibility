"""Synthetic receipt and scalar contracts; no original result files."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'/'revision'))
import sensing_v3_training_report_20261213_r1 as review

worker = review.worker
PLAN = json.loads((ROOT/'configs'/'sensing_v3_response_sources_20261213_r1.json').read_text(encoding='utf8'))


def sample(case):
    s = worker.CASES[case]
    spec = worker.specification(case)
    first = s['first_timestamp_us'] if 'first_timestamp_us' in s else review.timestamp_us(s['first'])
    report = dict(spec['expected_complete'], scheduler_task_id='t1', node='node003', uid=1004,gid=1008,
                  runtime=dict(python='3.10.14', numpy='2.1.3'), physical_partition_aligned=True,
                  first_timestamp_us=first,last_timestamp_us_inclusive=first+(s['training_rows']-1)*s['step_minutes']*60000000,
                  source_inputs=worker.source_inputs(case),elapsed_seconds=1.0,max_rss_kib=120000,
                  raw_missing_fraction=1-s['observed_cells']/(s['N']*s['training_rows']),
                  observed_centered_sum_squares=4*s['observed_cells'],s_tr=2.,
                  covariance_trace=s['N'],spherical_variance=1.,covariance_effective_rank=s['N'],
                  covariance_effective_rank_ratio=1.,min_eigenvalue=1.,positive_count=s['N'],
                  negative_eigenvalue_tolerance=1e-11,roundoff_negative_count=0,unavailable=[])
    fit = dict(case_id=case,source_case=s['source_case'],N=s['N'],training_rows=s['training_rows'],
               task_id=s['fit_task'],spherical_variance=1.)
    receipt = dict(task_id='t1', node='node003', case=case, output=spec['output'], no_auto_requeue=True,
                   signature='sensing-compressibility/'+worker.NAME+'/'+case,state='SCHEDULEURM_SUBMITTED_NOT_ACCEPTED')
    copy = dict(task_id='t1',node='node003',original_exit_code=0, original_exit_token_matches=True,
                first_copy_bytes_compared=True,original=f'logs/{worker.NAME}_originals/{case}/complete.json',
                state='FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE')
    return report,fit,receipt,copy


def evaluate(case, report, fit, receipt, copy):
    body = json.dumps(report).encode()
    return review.check_training_report(case,receipt,dict(copy,original_bytes=len(body)),body,
                                        dict(cases=[fit],rtol=1e-12,atol=0),PLAN)


class TrainingReview(unittest.TestCase):
    def test_six_source_calendars_and_feature_whitelist(self):
        for case in worker.CASES:
            with self.subTest(case=case):
                result = evaluate(case,*sample(case))
                self.assertFalse(result['scientific_acceptance'])
                self.assertEqual(set(result['features']), set(review.FEATURE_KEYS))

    def test_mismatches_block_handoff(self):
        case = 'epa_88101_L1'
        row,fit,r,c = sample(case)
        for wrong in (dict(service_labels_read=True), dict(first_timestamp_us=0),dict(covariance_effective_rank_ratio=.5),
                      dict(s_tr=1), dict(raw_missing_fraction=.1),dict(min_eigenvalue=-1)):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                evaluate(case,dict(row,**wrong),fit,r,c)
        for wrong in (dict(task_id='t1'),dict(spherical_variance=1.000001)):
            with self.assertRaises(ValueError):
                evaluate(case,row,dict(fit,**wrong),r,c)
        with self.assertRaises(ValueError):
            evaluate(case,row,fit,r,dict(c,original_exit_token_matches=False))

    def test_zero_variation_not_silently_normalized(self):
        case='webtris_m25_L0'
        row,fit,r,c = sample(case)
        row.update(observed_centered_sum_squares=0,s_tr=None,unavailable=['zero_observed_training_variation'])
        self.assertIsNone(evaluate(case,row,fit,r,c)['features'])
        with self.assertRaises(ValueError):
            evaluate(case,dict(row,s_tr=1e-6),fit,r,c)
