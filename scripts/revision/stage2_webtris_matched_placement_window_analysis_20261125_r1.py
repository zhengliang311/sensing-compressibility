"""Fixed-window WebTRIS contrasts from accepted daily sufficient statistics only."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

import numpy as np

NAME = 'stage2_webtris_matched_placement_window_analysis_20261125_r1'
STATE = 'WEBTRIS_FIXED_WINDOW_PAIRED_ANALYSIS_PUBLISHED_NOT_CONFIRMATION'
CASE = 'webtris_l0'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = ROOT.parent/'conda_envs/scomp-py310/bin/python'
SNAPSHOT, OUTPUT = ROOT/'code_snapshots'/NAME, ROOT/'data'/NAME
NODES = tuple(f'node{i:03d}' for i in range(1,7))
BUDGETS = (15,37,62,74,92,111,123,149,154,185,223,246,369,372,492,520)
PRIMARY = 'multilayer_informed_primary'
CONTROLS = ('physical_degree','spatial_coverage','physical_only_QR','uniform_random_mean')
VIEWS = ('all_network','fixed_sentinel')
RANDOM = tuple(f'uniform_random_{i:02d}' for i in range(99))
DAYS, COUNTS = 21,(1326638,135669)
SOURCE_NAMES = ('stage2_eea_webtris_matched_placement_scoring_20261117_r1',
                'stage2_eea_webtris_matched_placement_random_20261117_r1',
                'stage2_eea_webtris_matched_placement_random_remaining_20261117_r1')
SOURCE_STATES = ('EEA_WEBTRIS_MATCHED_PLACEMENT_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE',
                 'EEA_WEBTRIS_RANDOM_PLACEMENT_BLOCK_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE',
                 'EEA_WEBTRIS_RANDOM_REMAINING_BLOCK_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE')
RANDOM_TASKS = ((30984,4),(30986,5),(30988,4),(30990,6),(30992,5),(30994,4),(30996,6),(30998,5),(31000,4))
GROUPS = [('deterministic',0,'t30982','node004',(PRIMARY,*CONTROLS[:3]))]+[
    (f'random{i*11:02d}_{i*11+10:02d}',1 if i==0 else 2,f't{task}',f'node{node:03d}',RANDOM[i*11:(i+1)*11])
    for i,(task,node) in enumerate(RANDOM_TASKS)]
PAIRED_COLUMNS = ('control_index','budget_index','view_index','primary_MSE','control_MSE','control_minus_primary_MSE','control_RMSE')
RANDOM_COLUMNS = ('budget_index','view_index','min_MSE','rank25_MSE','rank50_MSE','rank75_MSE','max_MSE',
                  'equal_mean_MSE','random_lower_MSE_count','equal_MSE_count','random_higher_MSE_count')


def definition():
    source=Path(__file__).resolve()
    path=source.with_suffix('.json') if source.parent.name==NAME else source.parents[2]/'configs'/(NAME+'.json')
    value=json.loads(path.read_text(encoding='utf-8'))
    expected=dict(schema=NAME,case=CASE,state='FIXED_WINDOW_ANALYSIS_DEFINED_BEFORE_NEW_AGGREGATION',
        calendar=['2024-02-12T00:00:00','2024-03-04T00:00:00'],calendar_days=DAYS,
        budgets=list(BUDGETS),primary=PRIMARY,controls=list(CONTROLS),views=list(VIEWS),
        random_placement_count=99,contrast_count=128,week_slices=[[0,7],[7,14],[14,21]],
        empirical_order_statistics_one_based=[1,25,50,75,99],bootstrap_replicates=0,
        raw_truth_read=False,prediction_recomputed=False,future_read=False,deployment_selection=False,
        confidence_intervals=False,MAE_available=False)
    if any(value.get(k)!=v for k,v in expected.items()):raise ValueError('fixed WebTRIS window definition differs')
    return value


def load_math():
    if np.__version__!='2.1.3':raise ValueError('original numerical runtime differs')
    return dict(numpy=np.__version__)


def specification():
    return dict(case=CASE,output=(OUTPUT/CASE).as_posix(),complete=(OUTPUT/CASE/'complete.json').as_posix())


def source_inputs():
    out={}
    for shard,kind,_,_,orders in GROUPS:
        path=ROOT/'data'/SOURCE_NAMES[kind]/CASE/shard;cols=2*len(orders)*len(BUDGETS)
        for name,bound in (('complete.json',32768),('ledger.json',1024*1024),('columns.json',65536),
                ('point_totals.json',131072),('day_start_us.npy',DAYS*8+512),
                ('model_sse.npy',DAYS*cols*8+512),('valid_count.npy',DAYS*cols*8+512)):
            out[shard+'/'+name]=dict(path=(path/name).as_posix(),max_bytes=bound)
    return out


def check_block(group,report,ledger,columns,points,arrays):
    shard,kind,task,node,orders=group;n=len(orders)*len(BUDGETS);ncols=2*n
    path=(ROOT/'data'/SOURCE_NAMES[kind]/CASE/shard).as_posix()
    stats=dict(computed=n-(16 if kind==0 else 0),exact_set_alias=0)
    if kind==0:stats['primary_saved_prediction']=16
    expected=dict(schema=SOURCE_NAMES[kind],state=SOURCE_STATES[kind],case=CASE,shard=shard,scheduler_task_id=task,
        node=node,uid=1004,gid=1008,output=path,order_names=list(orders),budgets=list(BUDGETS),views=list(VIEWS),
        status_counts=stats,ledger_rows=n,daily_columns=ncols,calendar_days=DAYS,native_rows=2016,native_step_minutes=15,
        time_basis='original_report_calendar_no_timezone_conversion',unit='vehicles_per_15_minute_reporting_interval',
        placement_task='t30980',primary_task='t30945',fit_task='t30921',partition_task='t30932',
        common_day_view_raw_mask_counts=True,exact_set_alias_owners_resolved=True,future_read=False,retraining=False,
        primary_prediction_recomputed=False,inference_or_count_selection=False,scientific_acceptance=False)
    if kind:
        start=RANDOM.index(orders[0]);expected.update(random_range=[start,start+11],external_owner_sources=[])
        if kind==2:expected['owner_publication_facts']=[]
    else:expected['primary_original_totals_checked']=True
    if any(report.get(k)!=v for k,v in expected.items()) or (len(ledger),len(columns),len(points))!=(n,ncols,ncols):
        raise ValueError('accepted WebTRIS block identity/axes differ: '+shard)
    for key,shape,dtype in (('day_start_us',(DAYS,),'int64'),('model_sse',(DAYS,ncols),'float64'),('valid_count',(DAYS,ncols),'int64')):
        array=arrays[key]
        if array.shape!=shape or array.dtype!=np.dtype(dtype) or report['artifacts'][key+'.npy']!=dict(shape=list(shape),dtype=dtype):
            raise ValueError('accepted daily artifact differs: '+shard+'/'+key)
    epoch=np.datetime64('2024-02-12T00:00:00','us').astype(np.int64)
    if not np.array_equal(arrays['day_start_us'],epoch+np.arange(DAYS,dtype=np.int64)*86400000000):
        raise ValueError('original report calendar differs')
    losses,counts=arrays['model_sse'],arrays['valid_count'];common=counts[:,:2].copy()
    if (not np.array_equal(counts,np.tile(common,(1,n))) or tuple(common.sum(axis=0))!=COUNTS or np.any(counts<0)
            or not np.isfinite(losses).all() or np.any(losses<0) or np.any((counts==0)&(losses!=0))):
        raise ValueError('shared valid counts or stored squared errors differ')
    totals=losses.sum(axis=0);scores={};sets=set()
    for i,(order,budget) in enumerate((o,b) for o in orders for b in BUDGETS):
        row=ledger[i];key=f'{CASE}/{order}/k{budget}'
        expected_owner=dict(coordinate_key=key,case=CASE,order_name=order,budget=budget,owner_key=key,
            status='primary_saved_prediction' if order==PRIMARY else 'computed',daily_columns=dict(zip(VIEWS,(2*i,2*i+1))))
        if kind:expected_owner.update(owner_shard=shard,daily_source=path)
        selected=row.get('selected_rows',[]);set_key=(budget,tuple(sorted(selected)))
        if (any(row.get(k)!=v for k,v in expected_owner.items()) or len(selected)!=budget or len(set(selected))!=budget
                or any(type(x) is not int or not 0<=x<743 for x in selected) or set_key in sets):
            raise ValueError('original direct owner or physical-row set differs: '+key)
        sets.add(set_key)
        for j,view in enumerate(VIEWS):
            col=2*i+j;identity=dict(coordinate_key=key,view=view)
            if (columns[col]!=identity or any(points[col].get(k)!=v for k,v in identity.items())
                    or points[col].get('valid_count')!=COUNTS[j]
                    or not np.isclose(totals[col],points[col]['model_sse'],rtol=1e-12,atol=1e-8)):
                raise ValueError('accepted pooled SSE or column attribution differs: '+key)
        scores[order,budget]=losses[:,2*i:2*i+2].copy()
    return scores,common,sets


def merge_blocks(blocks):
    scores={};common=None;owners=set()
    for group,report,ledger,columns,points,arrays in blocks:
        new,counts,sets=check_block(group,report,ledger,columns,points,arrays)
        if set(new)&set(scores) or sets&owners or common is not None and not np.array_equal(counts,common):
            raise ValueError('across-block coordinate/owner duplicate or common calendar-count mismatch')
        scores.update(new);owners.update(sets);common=counts
    expected={(order,budget) for order in (PRIMARY,*CONTROLS[:3],*RANDOM) for budget in BUDGETS}
    if set(scores)!=expected or len(owners)!=1648:raise ValueError('4+99 fixed WebTRIS placement panel incomplete')
    return scores,common


def analyze(scores,common,*,budgets=BUDGETS,random_orders=RANDOM):
    """Paired conditional arithmetic, not time resampling or confidence inference."""
    if (common.shape!=(21,2) or np.any(common<0) or not np.isfinite(common).all()
            or np.any(common.sum(axis=0)<=0) or len(random_orders)!=99):
        raise ValueError('fixed21-day/two-view/99-placement arithmetic scope differs')
    denominator=common.sum(axis=0)
    paired=[];weeks=[];dominant=[];random_rows=[];random_all=[];primary_rmse=[];daily_contributions=[]
    for bi,budget in enumerate(budgets):
        primary=scores[PRIMARY,budget]
        if primary.shape!=(21,2) or not np.isfinite(primary).all() or np.any(primary<0):
            raise ValueError('primary stored loss differs')
        primary_mse=primary.sum(axis=0)/denominator
        primary_rmse.append(np.sqrt(primary_mse).tolist())
        random_losses=np.stack([scores[order,budget] for order in random_orders])
        if random_losses.shape!=(99,21,2) or not np.isfinite(random_losses).all() or np.any(random_losses<0):
            raise ValueError('original random loss panel differs')
        member_mse=random_losses.sum(axis=1)/denominator
        random_all.append(member_mse.tolist())
        ordered=np.sort(member_mse,axis=0)
        for vi in range(2):
            less=int(np.count_nonzero(member_mse[:,vi]<primary_mse[vi]))
            equal=int(np.count_nonzero(member_mse[:,vi]==primary_mse[vi]))
            random_rows.append([bi,vi,*ordered[[0,24,49,74,98],vi].tolist(),float(member_mse[:,vi].mean()),less,equal,99-less-equal])
    for ci,control in enumerate(CONTROLS):
        for bi,budget in enumerate(budgets):
            primary=scores[PRIMARY,budget]
            other=np.mean(np.stack([scores[o,budget] for o in random_orders]),axis=0) if ci==3 else scores[control,budget]
            if other.shape!=(21,2) or not np.isfinite(other).all() or np.any(other<0):raise ValueError('control loss differs')
            pmse,cmse=primary.sum(axis=0)/denominator,other.sum(axis=0)/denominator
            difference=other-primary
            for vi in range(2):
                delta=float(difference[:,vi].sum()/denominator[vi])
                paired.append([ci,bi,vi,float(pmse[vi]),float(cmse[vi]),delta,float(np.sqrt(cmse[vi]))])
                weekly=[]
                for start in (0,7,14):
                    count=int(common[start:start+7,vi].sum())
                    weekly.append(float(difference[start:start+7,vi].sum()/count) if count else None)
                weeks.append(weekly)
                contribution=difference[:,vi]/denominator[vi]
                mass=float(np.abs(contribution).sum())
                day=int(np.argmax(np.abs(contribution))) if mass else None
                dominant.append([ci,bi,vi,day,None if day is None else float(contribution[day]),
                    None if day is None else float(abs(contribution[day])/mass)])
                daily_contributions.append(contribution.tolist())
    return dict(paired_rows=paired,weekly_delta_rows=weeks,primary_rmse_by_budget_view=primary_rmse,
        random_distribution_rows=random_rows,dominant_day_rows=dominant,
        daily_contribution_rows=daily_contributions,random_member_mse_by_budget=random_all)


def run(task,node):
    config=definition();inputs=source_inputs()
    def path(key):
        row=inputs[key];result=Path(row['path'])
        if not result.is_file() or not 0<result.stat().st_size<=row['max_bytes']:
            raise ValueError('accepted sufficient-statistic input absent or oversized: '+key)
        return result
    def blocks():
        for group in GROUPS:
            shard=group[0]
            js=[json.loads(path(shard+'/'+key+'.json').read_text(encoding='utf-8')) for key in ('complete','ledger','columns','point_totals')]
            arrays={key:np.load(path(shard+'/'+key+'.npy'),mmap_mode='r',allow_pickle=False) for key in ('day_start_us','model_sse','valid_count')}
            yield (group,*js,arrays)
    scores,counts=merge_blocks(blocks());result=analyze(scores,counts)
    details=dict(schema=NAME,case=CASE,axes=dict(controls=list(CONTROLS),budgets=list(BUDGETS),views=list(VIEWS),
            random_placements=list(RANDOM)),calendar=config['calendar'],common_valid_counts_by_day=counts.tolist(),
        daily_contribution_row_order='same control-budget-view order as complete.paired_rows',
        daily_contribution_definition='(control_daily_SSE-primary_daily_SSE)/full_window_shared_count; signed contributions sum to the full-window difference',
        dominant_day_columns=['control_index','budget_index','view_index','zero_based_day','signed_MSE_contribution','share_of_sum_absolute_daily_contributions'],
        dominant_day_rows=result['dominant_day_rows'],daily_contribution_rows=result['daily_contribution_rows'],
        random_member_mse_axes=['budget','original_random_id','view'],random_member_mse_by_budget=result['random_member_mse_by_budget'],
        confidence_intervals=False,raw_truth_read=False,future_read=False)
    report=dict(schema=NAME,state=STATE,case=CASE,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        output=specification()['output'],closure=dict(task_ids=[g[2] for g in GROUPS],scoring_blocks=10,random_placements=99,
            placement_budget_coordinates=1648,view_columns=3296,exact_set_aliases=0,calendar_days=21,
            common_valid_counts=list(COUNTS),complete_unique_direct_ownership=True,point_totals_close=True),
        axes=dict(controls=list(CONTROLS),budgets=list(BUDGETS),views=list(VIEWS)),
        calendar=config['calendar'],unit_squared='(vehicles_per_15_minute_reporting_interval)^2',
        paired_columns=list(PAIRED_COLUMNS),paired_rows=result['paired_rows'],
        primary_rmse_by_budget_view=result['primary_rmse_by_budget_view'],
        weekly_delta_same_paired_row_order=result['weekly_delta_rows'],week_slices=config['week_slices'],
        random_distribution_columns=list(RANDOM_COLUMNS),random_distribution_rows=result['random_distribution_rows'],
        high_budget_full_network_dominant_days=[row for row in result['dominant_day_rows'] if BUDGETS[row[1]] in (492,520) and row[2]==0],
        dominant_day_columns=details['dominant_day_columns'],
        details_server_file=(OUTPUT/CASE/'conditioned_details.json').as_posix(),
        estimand=config['estimand'],limitations=config['limitations'],
        MAE='UNAVAILABLE_FROM_STORED_SSE',confidence_intervals=False,bootstrap_replicates=0,
        raw_truth_read=False,prediction_recomputed=False,training_recomputed=False,future_read=False,deployment_selection=False,
        original_adverse_results_preserved=True)
    return report,details


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--write',action='store_true');args=parser.parse_args()
    if not args.write:parser.error('only the new fixed Scheduleurm worker mode is supported')
    node=socket.gethostname().split('.',1)[0];task=os.environ.get('SCHEDULEURM_TASK_ID','');out=Path(specification()['output'])
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve()!=Path(ROOT).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve() or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or sys.version.split()[0]!='3.10.14' or out.exists()
            or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('new exclusive Scheduleurm output or original runtime differs')
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,)*2)
    started=time.monotonic();load_math();report,details=run(task,node)
    report['elapsed_seconds']=time.monotonic()-started
    report['peak_rss_kib']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    body=(json.dumps(report,separators=(',',':'),allow_nan=False)+'\n').encode()
    detail_body=(json.dumps(details,separators=(',',':'),allow_nan=False)+'\n').encode()
    if len(body)>32768 or len(detail_body)>262144:raise ValueError('new summary/details exceed fixed small-output bounds')
    out.mkdir(parents=True,exist_ok=False)
    with (out/'conditioned_details.json').open('xb') as stream:stream.write(detail_body)
    with (out/'complete.json').open('xb') as stream:stream.write(body)
    print(json.dumps(dict(state=STATE,task=task,contrasts=len(report['paired_rows']),complete_bytes=len(body),confidence_intervals=False)))


if __name__=='__main__':main()
