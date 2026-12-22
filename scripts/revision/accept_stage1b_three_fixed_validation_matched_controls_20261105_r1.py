"""First local scalar disposition of the three new, copied original controls."""
import json
import math
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage1b_three_fixed_validation_matched_controls_20261105_r1 as worker

LOCAL = Path(__file__).resolve().parents[2]
NAME = worker.NAME
TASKS = {'eea_l0':('t28741','node003'), 'webtris_l0':('t28742','node004'), 'tamu_load_l0':('t28743','node005')}


def close(actual, expected):
    return isinstance(actual, (int,float)) and math.isfinite(actual) and abs(actual-expected)<=1e-12


def qualify(case, value, *, definition=worker, task_binding=TASKS,
            publication_state='THREE_FIXED_VALIDATION_SAME_K_CONTROLS_PUBLISHED_ONLY'):
    item = definition.specification(case); task,node = task_binding[case]
    expected = dict(schema=definition.NAME, state=publication_state, case=case,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, target=item,
        physical_nodes=item['N'], held_rows=item['rows'], fixed_K=item['K'],
        accepted_main_numerator=item['numerator'], accepted_main_fraction=item['fraction'],
        accepted_full_held_denominator=item['denominator'], control_full_held_denominator=item['denominator'])
    if any(value.get(k)!=v for k,v in expected.items()): raise ValueError('new control identity/own denominator differs: '+case)
    true_flags = ('original_main_summary_referenced_not_modified',)
    false_flags = ('main_method_rescored','main_basis_refit','main_K_reselected','held_mean_reestimated',
        'rolling_controls_replayed','operational_filled_signal_is_raw_truth','raw_archives_future_or_new_observations_read',
        'ranking_sampling_SVD_or_budget_repeated','independent_network_replicates_or_formal_p_values',
        'decoder_service_or_sensor_count_result','scientific_acceptance')
    if any(value.get(k) is not True for k in true_flags) or any(value.get(k) is not False for k in false_flags):
        raise ValueError('new control result scope differs: '+case)
    physical,random,main = value['physical'],value['random'],item['fraction']
    residual=physical['maximum_relative_residual']
    if not math.isfinite(residual) or residual>1e-7 or physical.get('complete_spectrum') is not True or physical.get('fixed_K')!=item['K']:
        raise ValueError('new physical control numerical publication differs')
    low,high=physical['captured_fraction_lower'],physical['captured_fraction_upper']
    if not (math.isfinite(low) and math.isfinite(high) and -1e-8<=low<=high<=1+1e-8): raise ValueError('physical energy bounds differ')
    bounds=physical['delta_physical_bounds']
    if len(bounds)!=2 or not all(close(a,b) for a,b in zip(bounds,(main-high,main-low))): raise ValueError('physical paired differences differ')
    if physical['exact_rank_K_status']=='identified':
        if (physical['lower_complete_block_rank']!=item['K'] or physical['upper_complete_block_rank']!=item['K']
                or not close(physical['captured_fraction_at_fixed_K'],low)
                or not close(physical['delta_physical_at_fixed_K'],main-low)):
            raise ValueError('identified physical rank differs')
    elif (physical['exact_rank_K_status']!='not_identified'
            or not physical['lower_complete_block_rank']<item['K']<physical['upper_complete_block_rank']
            or physical['captured_fraction_at_fixed_K'] is not None or physical['delta_physical_at_fixed_K'] is not None):
        raise ValueError('unidentified physical cut was not preserved')
    if random['degenerate_fixed_subspace']:
        if random['zero_block_dimension']!=item['K'] or random['replicate_count']!=0 or random['replicate_indices'] or random['replicates']:
            raise ValueError('degenerate control fabricates random repetitions')
        mean=random['fixed_subspace_fraction']
    else:
        records=random['replicates']
        if (random['root_seed']!=item['root_seed'] or random['family_index']!=item['family_index']
                or random['fold_index']!=3 or random['replicate_count']!=99
                or random['replicate_indices']!=list(range(99)) or [r['replicate'] for r in records]!=list(range(99))):
            raise ValueError('frozen99 random coordinates differ')
        fractions=[r['fraction'] for r in records]
        if any(not math.isfinite(f) or not -1e-8<=f<=1+1e-8 for f in fractions): raise ValueError('random fractions differ')
        if any(not close(r['delta'],main-r['fraction']) for r in records): raise ValueError('random paired differences differ')
        mean=sum(fractions)/99
        if not close(random['mean_fraction'],mean): raise ValueError('random mean differs')
    if not close(random['delta_random'],main-mean): raise ValueError('paired random summary differs')
    return dict(case=case,task_id=task,N=item['N'],K=item['K'],main_fraction=main,
        physical_rank_status=physical['exact_rank_K_status'],physical_fraction=physical['captured_fraction_at_fixed_K'],
        physical_delta=physical['delta_physical_at_fixed_K'],physical_delta_bounds=bounds,
        physical_residual_max=residual,random_replicates=random['replicate_count'],random_mean=mean,random_delta=main-mean)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--case',choices=tuple(TASKS));args=parser.parse_args()
    selected={args.case:TASKS[args.case]} if args.case else TASKS
    rows=[]; originals=[]
    for case,(task,node) in selected.items():
        path=LOCAL/'logs'/(NAME+'_originals')/'controls'/case/'complete.json'
        first=json.loads((LOCAL/'logs'/(NAME+'.dispatch.controls.'+case+'.first_copy.json')).read_text(encoding='utf-8'))
        if (first.get('task_id'),first.get('case'),first.get('original'),first.get('first_copy_bytes_compared'))!=(task,case,path.relative_to(LOCAL).as_posix(),True):
            raise ValueError('the sole successful first copy record differs')
        rows.append(qualify(case,json.loads(path.read_text(encoding='utf-8'))));originals.append(path.relative_to(LOCAL).as_posix())
    report=dict(main='PASS_FIXED_VALIDATION_CONTROLS_WITHIN_SELECTED_CASES_ONLY',rows=rows,originals=originals,
        unique_cases=len(selected),random_indices_reused_as_independent_networks=False,cross_case_energy_denominators_pooled=False,
        main_bases_K_rankings_or_accepted_copies_reverified=False,complete_stage1b_or_service_claimed=False,
        formal_stage2_count_changed=False,manuscript_changed=False)
    suffix='_'+args.case if args.case else ''
    with (LOCAL/'logs'/(NAME+suffix+'_main_acceptance.json')).open('x',encoding='utf-8') as stream:
        json.dump(report,stream,sort_keys=True,allow_nan=False);stream.write('\n')
    print(json.dumps(report,sort_keys=True));return 0


if __name__=='__main__':raise SystemExit(main())
