"""One compute-node scalar-only selection of three training-inner layer families."""
from __future__ import annotations
import argparse
import copy
from datetime import datetime
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = 'stage1b_three_case_train_inner_layer_selection_20261106_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
SNAPSHOT, OUTPUT = ROOT / 'code_snapshots' / NAME, ROOT / 'data' / NAME
NODES = tuple('node%03d' % index for index in range(1, 7))
CASE, CASES, TIE_TOLERANCE = 'three_cases', ('three_cases',), 1e-8
PROTOCOL = 'logs/stage1b_three_case_train_inner_single_layer_protocol_20261106_r1.json'
ADOPTION = 'logs/stage1b_three_case_train_inner_single_layer_rule_adopted_20261106_r1.json'
SCALAR_SOURCE = 'logs/stage1b_all_single_layer_samek_scalar_merge_20261020_r3.json'
ACCEPTANCES = ['logs/stage1b_all_single_layer_samek_scientific_acceptance_20261020_r3.json',
               'logs/stage1b_all_single_layer_samek_independent_qualification_20261020_r3.json']
AIR_LAYERS = ['W_dist', 'W_corr', 'W_mi', 'W_gran', 'W_layer5']
ROAD_LAYERS = ['W_road', 'W_corr', 'W_mi', 'W_gran', 'W_layer5']
DEFINITIONS = {
 'eea_l0': dict(N=146, K=103, outer_training=['2018-01-01', '2022-01-01'], candidate_order=AIR_LAYERS,
   folds=[dict(case='eea_train2018_hold2019', task_id='t12194', N=149, K=99, held=['2019-01-01', '2020-01-01']),
          dict(case='eea_train2018_2019_hold2020', task_id='t12196', N=147, K=100, held=['2020-01-01', '2021-01-01']),
          dict(case='eea_train2018_2020_hold2021', task_id='t12198', N=144, K=99, held=['2021-01-01', '2022-01-01'])]),
 'webtris_l0': dict(N=743, K=123, outer_training=['2024-01-01', '2024-02-12'], candidate_order=ROAD_LAYERS,
   folds=[dict(case='webtris_train2w_hold2w', task_id='t12200', N=749, K=73, held=['2024-01-15', '2024-01-29']),
          dict(case='webtris_train4w_hold2w', task_id='t12202', N=746, K=109, held=['2024-01-29', '2024-02-12'])]),
 'tamu_load_l0': dict(N=1125, K=951, outer_training=['2016-01-01', '2016-07-01'], candidate_order=AIR_LAYERS,
   folds=[dict(case='tamu_janfeb', task_id='t12206', N=1125, K=956, held=['2016-03-01', '2016-05-01']),
          dict(case='tamu_janapr', task_id='t12208', N=1125, K=954, held=['2016-05-01', '2016-07-01'])])}
POINTS = {
 'eea_train2018_hold2019': dict(task_id='t12194', N=149, K=99, full_held_denominator=1259824.005824894, all_points_identified=True,
   fractions=dict(W_dist=0.8783557609889108, W_corr=0.8803016871506399, W_mi=0.8838217821772628, W_gran=0.8503191381984428, W_layer5=0.87726937019583)),
 'eea_train2018_2019_hold2020': dict(task_id='t12196', N=147, K=100, full_held_denominator=1006063.9043249759, all_points_identified=True,
   fractions=dict(W_dist=0.888103603961645, W_corr=0.9223014569279345, W_mi=0.9254673936825306, W_gran=0.8777759828736551, W_layer5=0.9305192802217618)),
 'eea_train2018_2020_hold2021': dict(task_id='t12198', N=144, K=99, full_held_denominator=791055.5749849634, all_points_identified=True,
   fractions=dict(W_dist=0.8808120717490435, W_corr=0.9040937386056273, W_mi=0.9159025754665477, W_gran=0.8569279078356912, W_layer5=0.9198335138497997)),
 'webtris_train2w_hold2w': dict(task_id='t12200', N=749, K=73, full_held_denominator=1145230.31442872, all_points_identified=True,
   fractions=dict(W_road=0.8932707769967982, W_corr=0.8994205856045133, W_mi=0.8897658232647492, W_gran=0.8683168580599147, W_layer5=0.8988207901841853)),
 'webtris_train4w_hold2w': dict(task_id='t12202', N=746, K=109, full_held_denominator=1167298.6212697574, all_points_identified=True,
   fractions=dict(W_road=0.9004547374525081, W_corr=0.9188505952159014, W_mi=0.9026669897361006, W_gran=0.8568382879288788, W_layer5=0.906663271580078)),
 'tamu_janfeb': dict(task_id='t12206', N=1125, K=956, full_held_denominator=173558580.87155357, all_points_identified=True,
   fractions=dict(W_dist=0.8962768735268183, W_corr=0.9340259305776755, W_mi=0.9417265007125082, W_gran=0.7587086788918919, W_layer5=0.940628713194512)),
 'tamu_janapr': dict(task_id='t12208', N=1125, K=954, full_held_denominator=432166095.67543495, all_points_identified=True,
   fractions=dict(W_dist=0.9290680110184896, W_corr=0.9474667555972233, W_mi=0.949827742407803, W_gran=0.8695190258435451, W_layer5=0.9447998040836834))}


def specification(case=CASE):
    if case != CASE: raise ValueError('one fixed three-case scalar task only')
    return dict(case=case, source_scalar_coordinates=35, selected_family_cases=list(DEFINITIONS),
                output=(OUTPUT / case).as_posix())


def binding_definition():
    return dict(schema=NAME, case=specification(), protocol=PROTOCOL, adopted_rule=ADOPTION,
        source=SCALAR_SOURCE, source_acceptances=ACCEPTANCES,
        input_definitions=copy.deepcopy(DEFINITIONS), accepted_scalar_points=copy.deepcopy(POINTS),
        input_delivery='Explicit fixed35 accepted scalar coordinates in this new installed config; no remote old artifact reread',
        objective='equal_fold_arithmetic_mean_captured_fraction_at_original_inner_K', tie_tolerance=TIE_TOLERANCE,
        tie_order='original primary layer order, first score within tolerance of maximum',
        unidentified='SELECTION_NOT_IDENTIFIED; no missing-point substitution or outer-validation choice',
        execution=dict(cpu_cores=1, ram_mib=1024, virtual_limit_bytes=1024**3, timeout_seconds=300,
            blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        outer_cohort_K_basis_denominator_or_validation_score_transferred=False,
        outer_validation_arrays_or_scores_read=False, new_graphs_or_eigensolves=False)


def source_inputs(case=CASE):
    specification(case)
    return {}  # Scientific input is the fixed small installed config, not old arrays or remote paths.


def select_case(case, definition, points):
    layers, folds = definition['candidate_order'], definition['folds']
    if len(layers) != len(set(layers)) or not folds or len({fold['case'] for fold in folds}) != len(folds):
        raise ValueError('distinct declared primary layers and inner folds required')
    start, stop = map(datetime.fromisoformat, definition['outer_training'])
    previous = start
    for fold in folds:
        lower, upper = map(datetime.fromisoformat, fold['held'])
        if not start <= lower < upper <= stop or lower < previous:
            raise ValueError('inner calendar must remain disjoint and wholly inside outer training')
        previous = upper
    values, provenance = {layer: [] for layer in layers}, []
    for fold in folds:
        record = points.get(fold['case'])
        if record is None or record.get('all_points_identified') is not True or set(record.get('fractions', {})) != set(layers):
            return dict(case=case, state='SELECTION_NOT_IDENTIFIED', selected_layer=None,
                reason='missing_or_non_point_identified_required_coordinate', outer_validation_used=False)
        if any(record.get(key) != fold[key] for key in ('task_id', 'N', 'K')):
            raise ValueError('accepted original inner coordinate identity differs')
        denominator = record['full_held_denominator']
        if not math.isfinite(denominator) or denominator <= 0: raise ValueError('own full inner denominator required')
        for layer in layers:
            value = record['fractions'][layer]
            if not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError('accepted inner layer fraction differs')
            values[layer].append(value)
        provenance.append(dict(fold, own_full_held_denominator=denominator, accepted_fractions=dict(record['fractions'])))
    scores = {layer: math.fsum(values[layer]) / len(folds) for layer in layers}
    maximum = max(scores.values()); ties = [layer for layer in layers if maximum - scores[layer] <= TIE_TOLERANCE]
    chosen = ties[0]
    return dict(case=case, state='TRAIN_INNER_LAYER_FAMILY_SELECTED_ONLY', selected_layer=chosen,
        all_family_scores=scores, tied_layers_in_original_order=ties, candidate_order=list(layers),
        objective='equal_fold_arithmetic_mean_not_pooled_energy', fold_count=len(folds),
        each_fold_weight=1.0 / len(folds), tie_tolerance=TIE_TOLERANCE, inner_coordinates=provenance,
        outer_full_training_N=definition['N'], outer_full_training_K=definition['K'],
        outer_validation_used=False, old_basis_cohort_K_or_denominator_transferred=False,
        chosen_full_training_comparison_still_required=True,
        existing_matching_outer_physical_result_may_be_referenced=case in ('eea_l0', 'tamu_load_l0') and chosen == 'W_dist')


def publish(*, task, node):
    results = [select_case(case, item, POINTS) for case, item in DEFINITIONS.items()]
    report = dict(schema=NAME, state='THREE_TRAIN_INNER_LAYER_FAMILY_SELECTIONS_PUBLISHED_ONLY', case=CASE,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, runtime=dict(python=sys.version.split()[0]),
        target=specification(), results=results, selection_cases=3, accepted_scalar_coordinates=35,
        source_scalar_record=SCALAR_SOURCE, source_acceptances=ACCEPTANCES, adopted_rule=ADOPTION,
        old_winner_borrowed=False, inner_denominators_pooled=False, independent_networks_or_formal_inference=False,
        outer_validation_or_future_read=False, arrays_read=False, old_science_or_tests_replayed=False,
        main_K_or_ranking_changed=False, best_outer_validation_layer_claimed=False,
        new_eigensolve_or_projection=False, complete_Stage1B_or_formal_Stage2_promoted=False, scientific_acceptance=False)
    body = json.dumps(report, sort_keys=True, allow_nan=False).encode('utf-8') + b'\n'
    if len(body) > 32768: raise RuntimeError('three-case scalar result exceeds32KiB')
    output = Path(specification()['output']); output.mkdir(parents=True)
    with (output / 'complete.json').open('xb') as stream: stream.write(body)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--case', choices=CASES, required=True)
    parser.add_argument('--write', action='store_true'); args = parser.parse_args(argv)
    if not args.write: print(json.dumps(dict(state='PREPARED_NOT_EXECUTED', target=specification(args.case)))); return 0
    if json.loads(Path(SNAPSHOT / (NAME + '.json')).read_text(encoding='utf-8')) != binding_definition():
        raise RuntimeError('new fixed scalar input/config differs')
    node, task = socket.gethostname().split('.', 1)[0], os.environ.get('SCHEDULEURM_TASK_ID', '')
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r't\d+', task) is None
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + '.py')).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or sys.version.split()[0] != '3.10.14'):
        raise RuntimeError('original compute-node Scheduleurm/source/runtime context required')
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    report = publish(task=task, node=node)
    print(json.dumps(report, sort_keys=True, allow_nan=False)); return 0


if __name__ == '__main__': raise SystemExit(main())
