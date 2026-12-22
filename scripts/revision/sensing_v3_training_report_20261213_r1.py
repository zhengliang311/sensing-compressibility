"""Qualify first-copied V3 scalar summaries, not the underlying training arrays."""
from datetime import datetime
import json
from math import isclose, isfinite, sqrt
import re

import sensing_v3_training_scalars_20261213_r1 as worker
from sensing_v3_fold_predict_20261213_r1 import FEATURE_KEYS


def timestamp_us(text):
    # Source calendars use their own recorded time basis; never convert via local TZ.
    delta = datetime.fromisoformat(text) - datetime(1970, 1, 1)
    return (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds


def check_training_report(case, receipt, first_copy, original_bytes, fit_refs, response_plan):
    """Return a candidate only. Scientific acceptance still requires independent review."""
    spec = worker.specification(case)
    s = worker.CASES[case]
    task, node = receipt['task_id'], receipt['node']
    if (not re.fullmatch(r't\d+', task) or node not in worker.NODES
            or receipt['state'] != 'SCHEDULEURM_SUBMITTED_NOT_ACCEPTED'
            or receipt['case'] != case or receipt['output'] != spec['output']
            or receipt['signature'] != 'sensing-compressibility/' + worker.NAME + '/' + case
            or receipt['no_auto_requeue'] is not True
            or first_copy['state'] != 'FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE'
            or (first_copy['task_id'], first_copy['node']) != (task, node)
            or first_copy['original'] != f'logs/{worker.NAME}_originals/{case}/complete.json'
            or first_copy['original_exit_code'] != 0 or first_copy['original_exit_token_matches'] is not True
            or first_copy['first_copy_bytes_compared'] is not True
            or not 0 < len(original_bytes) == first_copy['original_bytes'] <= 32768):
        raise ValueError('training submission, first copy or exit mismatch')
    row = json.loads(original_bytes)
    expect = dict(spec['expected_complete'], scheduler_task_id=task, node=node, uid=1004, gid=1008,
                  physical_partition_aligned=True, source_inputs=worker.source_inputs(case),
                  runtime=dict(python='3.10.14', numpy='2.1.3'))
    if any(type(row.get(k)) is not type(v) or row[k] != v for k,v in expect.items()):
        raise ValueError('runtime, input roles, axis or case mismatch')
    fit, = [r for r in fit_refs['cases'] if r['case_id']==case]
    target, = [r for r in response_plan['cases'] if r['case_id']==case]
    if ((fit['task_id'], fit['source_case'], fit['training_rows'], fit['N']) !=
            (s['fit_task'], s['source_case'], s['training_rows'], s['N'])
            or (target['source_case'], target['holdout_family'], target['unit']) !=
            (s['source_case'], s['holdout_family'], s['unit'])):
        raise ValueError('reference fit or service axis mismatch')
    start = s['first_timestamp_us'] if 'first_timestamp_us' in s else timestamp_us(s['first'])
    step = s['step_minutes'] * 60_000_000
    valid_start = (target['validation_first_timestamp_us'] if 'validation_first_timestamp_us' in target
                   else timestamp_us((target.get('validation_GMT') or target['validation_interval'])[0]))
    if (row['first_timestamp_us'] != start or row['last_timestamp_us_inclusive']+step != valid_start
            or start + step*s['training_rows'] != valid_start):
        raise ValueError('training calendar does not match the original pre-validation interval')
    if not (isfinite(row['elapsed_seconds']) and 0 < row['elapsed_seconds'] <= spec['resources']['timeout_seconds']
            and 0 < row['max_rss_kib'] <= spec['resources']['ram_mib']*1024):
        raise ValueError('training elapsed time or peak RSS inconsistent')
    n, count = s['N'], s['observed_cells']
    if (not 0 < count <= n*s['training_rows']
            or row['raw_missing_fraction'] != 1 - count/(s['training_rows']*n)):
        raise ValueError('original observed count or missing rate mismatch')
    ss, trace = row['observed_centered_sum_squares'], row['covariance_trace']
    if not (isfinite(ss) and ss >= 0 and isfinite(trace) and trace >= 0):
        raise ValueError('invalid observed variation or covariance trace')
    rank = row['covariance_effective_rank']
    missing = []
    if ss == 0:
        if row['s_tr'] is not None:
            raise ValueError('normalization cannot be padded')
        missing.append('zero_observed_training_variation')
    elif not isclose(row['s_tr'], sqrt(ss/count), rel_tol=1e-12):
        raise ValueError('expected observed-cell RMS, not model RMS')
    if trace == 0:
        if rank is not None or row['covariance_effective_rank_ratio'] is not None or row['positive_count']:
            raise ValueError('zero covariance must have unavailable rank')
        missing.append('zero_training_covariance_trace')
    elif (not 1 <= row['positive_count'] <= n or not 1-1e-12 <= rank <= row['positive_count']*(1+1e-12)
          or not isclose(row['covariance_effective_rank_ratio'], rank/n, rel_tol=1e-12)):
        raise ValueError('invalid entropy rank or physical-site denominator')
    tol, low = row['negative_eigenvalue_tolerance'], row['min_eigenvalue']
    negatives = row['roundoff_negative_count']
    if (not isfinite(tol) or tol < 0 or not isfinite(low) or low < -tol
            or not 0 <= negatives <= n-row['positive_count'] or (low<0) != (negatives>0)
            or row['unavailable'] != missing):
        raise ValueError('spectrum or unavailability mismatch')
    reference = fit['spherical_variance']
    same_fit = (fit_refs['rtol']==1e-12 and fit_refs['atol']==0 and isfinite(reference) and reference > 0
                and isclose(row['spherical_variance'], trace/n, rel_tol=1e-12)
                and abs(row['spherical_variance']-reference) <= fit_refs['rtol']*abs(reference))
    if not same_fit:
        raise ValueError('training variance differs from the accepted fit; investigate before use')
    features = None if missing else {name:row[name] for name in FEATURE_KEYS}
    return dict(case_id=case, task_id=task, fit_task=fit['task_id'], unavailable=missing, features=features,
                elapsed_seconds=row['elapsed_seconds'], max_rss_kib=row['max_rss_kib'],
                scientific_acceptance=False, same_fit_variance=True)
