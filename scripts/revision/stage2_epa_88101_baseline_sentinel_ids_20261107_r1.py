"""One training-ID-only binding of the adopted EPA baseline and fixed test tails."""
from __future__ import annotations
import argparse
import copy
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = 'stage2_epa_88101_baseline_sentinel_ids_20261107_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
SNAPSHOT, OUTPUT = ROOT / 'code_snapshots' / NAME, ROOT / 'data' / NAME
NODES = tuple('node%03d' % i for i in range(1, 7))
CASE, CASES = 'two_cases', ('two_cases',)
ADOPTION = 'logs/stage2_epa_88101_baseline_sentinel_rule_adopted_20261107_r1.json'
FIT_NAME = 'stage2_epa_88101_train_only_shrinkage_covariance_20261104_r1'
COHORTS = {
    'L1__full_training': dict(N=76, original_K=63, sentinel_count=13, candidate_capacity=63,
        guidance_name='stage1b_epa_88101_l1_training_guidance_20261102_r1', guidance_task='t26964',
        guidance_state='EPA_L1_COMPLETE_RANKING_AND_TRAIN_ONLY_GUIDANCE_PUBLISHED_ONLY',
        graph_name='stage1b_epa_88101_l1_full_training_graph_20261101_r1', graph_suffix='',
        graph_task='t26934', boundary_task='t26116', fit_task='t28712'),
    'L2__full_training': dict(N=312, original_K=272, sentinel_count=40, candidate_capacity=272,
        guidance_name='stage1b_epa_88101_l2_training_guidance_20261103_r1', guidance_task='t28489',
        guidance_state='EPA_L2_COMPLETE_RANKING_AND_TRAIN_ONLY_GUIDANCE_PUBLISHED_ONLY',
        graph_name='stage1b_epa_88101_seven_training_graphs_20261102_r1', graph_suffix='L2__full_training',
        graph_task='t26960', boundary_task='t26120', fit_task='t28713')}


def specification(case=CASE):
    if case != CASE: raise ValueError('one shared two-cohort training-ID binding only')
    return dict(case=case, output=(OUTPUT / case).as_posix(), cohorts=copy.deepcopy(COHORTS))


def binding_definition():
    return dict(schema=NAME, case=specification(), adoption=ADOPTION,
        role='IDs/rank/capacity only; no scientific observation or prediction input',
        baseline_extra_mandatory_physical_ids=[], real_institutional_constraints_observed=False,
        original_full_ranking_unchanged=True,
        sentinel_rule='last13/40 accepted training-ranked stations; candidates are the preceding unchanged prefix',
        actual_IDs_unobserved_until_this_task=True,
        accepted_guidance_records=['logs/stage1b_epa_88101_l1_guidance_t26964_main_acceptance_20261102_r1.json',
            'logs/stage1ab_two_posix_successors_main_scientific_acceptance_20261103_r1.json'],
        accepted_fit_record='logs/stage2_epa_88101_train_only_shrinkage_covariance_20261104_r1_main_acceptance.json',
        execution=dict(cpu_cores=1, ram_mib=1024, virtual_limit_bytes=1024**3, timeout_seconds=300,
            blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        graph_K_ranking_fit_or_preprocessing_refit=False, validation_or_future_read=False,
        service_threshold_or_sensor_count_selected=False)


def cohort_inputs(case):
    item = COHORTS[case]; guide = ROOT / 'data' / item['guidance_name']
    graph = ROOT / 'data' / item['graph_name'] / item['graph_suffix']
    fit = ROOT / 'data' / FIT_NAME / case
    return dict(guidance_complete=dict(path=(guide / 'complete.json').as_posix(), max_bytes=65536),
        physical_ids=dict(path=(graph / 'node_ids.npy').as_posix(), max_bytes=item['N']*44+65536),
        ranking=dict(path=(guide / 'ranking.npy').as_posix(), max_bytes=item['N']*8+65536),
        ranked_ids=dict(path=(guide / 'ranked_node_ids.npy').as_posix(), max_bytes=item['N']*44+65536),
        fit_complete=dict(path=(fit / 'complete.json').as_posix(), max_bytes=32768),
        fit_physical_ids=dict(path=(fit / 'physical_node_ids.npy').as_posix(), max_bytes=item['N']*44+65536))


def source_inputs(case=CASE):
    specification(case)
    return {cohort + '__' + role: row for cohort in COHORTS for role, row in cohort_inputs(cohort).items()}


def bind_metadata(case, guidance, fitted):
    item = COHORTS[case]
    if ((guidance.get('schema'), guidance.get('scheduler_task_id'), guidance.get('state'), guidance.get('case'),
         guidance.get('N'), guidance.get('K_op'), guidance.get('graph_task'), guidance.get('boundary_task')) !=
            (item['guidance_name'], item['guidance_task'], item['guidance_state'], case,
             item['N'], item['original_K'], item['graph_task'], item['boundary_task'])):
        raise ValueError('own accepted complete-ranking metadata differs')
    target = fitted.get('target', {})
    if ((fitted.get('schema'), fitted.get('scheduler_task_id'), fitted.get('case'), fitted.get('state'),
         fitted.get('source_task'), fitted.get('training_rows'), target.get('N'), target.get('boundary_task')) !=
            (FIT_NAME, item['fit_task'], case, 'TRAIN_ONLY_SHRINKAGE_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE',
             't24652', 35064, item['N'], item['boundary_task'])):
        raise ValueError('own accepted training-fit physical-axis metadata differs')


def bind_ids(case, physical_ids, ranking, ranked_ids, fit_physical_ids, *, np):
    item = COHORTS[case]; n, capacity = item['N'], item['candidate_capacity']
    if (physical_ids.dtype != np.dtype('U11') or physical_ids.shape != (n,)
            or len(np.unique(physical_ids)) != n or fit_physical_ids.dtype != physical_ids.dtype
            or not np.array_equal(fit_physical_ids, physical_ids)
            or ranking.dtype != np.dtype('int64') or ranking.shape != (n,)
            or not np.array_equal(np.sort(ranking), np.arange(n, dtype=np.int64))
            or ranked_ids.dtype != physical_ids.dtype or not np.array_equal(ranked_ids, physical_ids[ranking])):
        raise ValueError('saved physical-ID/fit-axis/original-ranking binding differs')
    if capacity + item['sentinel_count'] != n: raise ValueError('fixed candidate/test partition differs')
    return dict(case=case, original_training_N=n, original_K=item['original_K'],
        guidance_task=item['guidance_task'], fit_task=item['fit_task'],
        physical_ranking_capacity=n, baseline_candidate_capacity=capacity,
        ranking_row_positions=ranking.tolist(), ranked_physical_ids=ranked_ids.tolist(),
        candidate_row_positions=ranking[:capacity].tolist(), candidate_physical_ids=ranked_ids[:capacity].tolist(),
        fixed_sentinel_row_positions=ranking[capacity:].tolist(), fixed_sentinel_physical_ids=ranked_ids[capacity:].tolist(),
        fixed_sentinel_count=item['sentinel_count'], baseline_extra_mandatory_physical_ids=[],
        original_ranking_rebuilt_or_changed=False, actual_IDs_bound=True,
        institutional_constraints_investigated=False, capacity_is_selected_sensor_count=False)


def report_for(rows, *, task, node, numpy_version):
    return dict(schema=NAME, state='ADOPTED_BASELINE_AND_FIXED_SENTINEL_TRAINING_IDS_BOUND_ONLY', case=CASE,
        scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=dict(python=sys.version.split()[0], numpy=numpy_version), adopted_rule=ADOPTION, results=rows,
        scientific_observation_arrays_read=False, training_ID_and_ranking_arrays_read=True,
        fit_mean_or_covariance_read=False, validation_2022_or_future_read=False,
        graph_K_ranking_fit_or_preprocessing_refit=False, prediction_or_scoring_run=False,
        service_thresholds_or_final_sensor_count_selected=False, numpy_array_artifacts_returned_locally=False,
        training_identity_metadata_lists_returned=True,
        real_institutional_constraints_observed=False, scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--case', choices=CASES, required=True)
    parser.add_argument('--write', action='store_true'); args = parser.parse_args(argv)
    if not args.write: print(json.dumps(dict(state='PREPARED_NOT_EXECUTED', target=specification(args.case)))); return 0
    if json.loads(Path(SNAPSHOT / (NAME + '.json')).read_text(encoding='utf-8')) != binding_definition():
        raise RuntimeError('new adopted-rule/source binding differs')
    node, task = socket.gethostname().split('.', 1)[0], os.environ.get('SCHEDULEURM_TASK_ID', '')
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004,1008) or re.fullmatch(r't\d+',task) is None
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + '.py')).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or sys.version.split()[0] != '3.10.14'):
        raise RuntimeError('original compute-node Scheduleurm/source/runtime context required')
    import numpy as np
    if np.__version__ != '2.1.3': raise RuntimeError('original NumPy required')
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3)); rows=[]
    for case in COHORTS:
        inputs=cohort_inputs(case)
        read=lambda role:json.loads(Path(inputs[role]['path']).read_text(encoding='utf-8'))
        bind_metadata(case,read('guidance_complete'),read('fit_complete'))
        arrays={role:np.load(inputs[role]['path'],allow_pickle=False) for role in
            ('physical_ids','ranking','ranked_ids','fit_physical_ids')}
        rows.append(bind_ids(case,**arrays,np=np))
    body=json.dumps(report_for(rows,task=task,node=node,numpy_version=np.__version__),sort_keys=True,allow_nan=False).encode()+b'\n'
    if len(body)>32768: raise RuntimeError('fixed training-ID summary exceeds32KiB')
    output=Path(specification()['output']); output.mkdir(parents=True)
    with (output/'complete.json').open('xb') as stream: stream.write(body)
    print(body.decode(),end=''); return 0


if __name__ == '__main__': raise SystemExit(main())
