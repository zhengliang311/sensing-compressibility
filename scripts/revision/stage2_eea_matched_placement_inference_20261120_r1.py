"""Merge only the accepted EEA daily sufficient statistics and apply the frozen design."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

import numpy as np

NAME = 'stage2_eea_matched_placement_inference_20261120_r1'
STATE = 'EEA_MATCHED_PLACEMENT_INFERENCE_PUBLISHED_NOT_SELECTION'
CASE = 'eea_l0'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = ROOT.parent/'conda_envs/scomp-py310/bin/python'
SNAPSHOT, OUTPUT = ROOT/'code_snapshots'/NAME, ROOT/'data'/NAME
NODES = tuple(f'node{i:03d}' for i in range(1,7))
BUDGETS = (3,7,15,22,29,44,52,73,77,102,103,129)
PRIMARY = 'multilayer_informed_primary'
CONTROLS = ('physical_degree','spatial_coverage','physical_only_QR','uniform_random_mean')
VIEWS = ('all_network','fixed_sentinel')
RANDOM = tuple(f'uniform_random_{i:02d}' for i in range(99))
DAYS, QUARTERS, BLOCK, REPLICATES, SEED, RANK = 365,(90,91,92,92),14,9999,20261120,9500
COUNTS = (1259446,129892)
INTERVAL_COLUMNS = ('control_index','budget_index','view_index','interval_status','primary_mse','control_mse',
                    'mse_difference','bootstrap_sd','simultaneous_lower','simultaneous_upper','classification',
                    'source_set_identical','undefined_reason')
SOURCE_NAMES = ('stage2_eea_webtris_matched_placement_scoring_20261117_r1',
                'stage2_eea_webtris_matched_placement_random_20261117_r1',
                'stage2_eea_webtris_matched_placement_random_remaining_20261117_r1')
SOURCE_STATES = ('EEA_WEBTRIS_MATCHED_PLACEMENT_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE',
                 'EEA_WEBTRIS_RANDOM_PLACEMENT_BLOCK_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE',
                 'EEA_WEBTRIS_RANDOM_REMAINING_BLOCK_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE')
RANDOM_TASKS = ((30983,3),(30985,4),(30987,6),(30989,5),(30991,4),(30993,6),(30995,5),(30997,4),(30999,6))
GROUPS = [('deterministic',0,'t30981','node003',(PRIMARY,*CONTROLS[:3]))] + [
    (f'random{i*11:02d}_{i*11+10:02d}',1 if i==0 else 2,f't{task}',f'node{node:03d}',RANDOM[i*11:(i+1)*11])
    for i,(task,node) in enumerate(RANDOM_TASKS)]


def definition():
    source=Path(__file__).resolve()
    path=source.with_suffix('.json') if source.parent.name==NAME else source.parents[2]/'configs'/(NAME+'.json')
    d=json.loads(path.read_text(encoding='utf-8'))
    expect=dict(schema=NAME,state='FROZEN_BEFORE_NEW_EEA_CONTRAST_READ_OR_INFERENCE',case=CASE,
        calendar_days=DAYS,quarter_day_counts=list(QUARTERS),validation_calendar_utc=['2022-01-01T00:00:00','2023-01-01T00:00:00'],
        budgets=list(BUDGETS),primary=PRIMARY,controls=list(CONTROLS),views=list(VIEWS),random_placement_count=99,contrast_count=96,
        block_days=BLOCK,replicates=REPLICATES,seed=SEED,simultaneous_alpha_two_sided=.05,critical_order_one_based=RANK,
        raw_truth_read=False,prediction_recomputed=False,future_read=False,deployment_selection=False)
    if any(d.get(k)!=v for k,v in expect.items()):raise ValueError('frozen EEA configuration differs')
    return d


def load_math():
    if np.__version__!='2.1.3':raise ValueError('accepted numerical runtime differs')
    return dict(numpy=np.__version__)


def specification():
    return dict(case=CASE,output=(OUTPUT/CASE).as_posix(),complete=(OUTPUT/CASE/'complete.json').as_posix())


def source_inputs():
    out={}
    for shard,kind,_,_,orders in GROUPS:
        path=ROOT/'data'/SOURCE_NAMES[kind]/CASE/shard
        cols=2*len(orders)*len(BUDGETS)
        for name,bound in (('complete.json',32768),('ledger.json',512*1024),('columns.json',65536),('point_totals.json',131072),
                           ('day_start_us.npy',DAYS*8+512),('model_sse.npy',DAYS*cols*8+512),('valid_count.npy',DAYS*cols*8+512)):
            out[shard+'/'+name]=dict(path=(path/name).as_posix(),max_bytes=bound)
    return out


def check_block(group, report, ledger, columns, points, arrays):
    shard,kind,task,node,orders=group
    n=len(orders)*len(BUDGETS);ncols=2*n
    path=(ROOT/'data'/SOURCE_NAMES[kind]/CASE/shard).as_posix()
    stats=dict(computed=n-(12 if kind==0 else 0),exact_set_alias=0)
    if kind==0:stats['primary_saved_prediction']=12
    wanted=dict(schema=SOURCE_NAMES[kind],state=SOURCE_STATES[kind],case=CASE,shard=shard,scheduler_task_id=task,
                node=node,uid=1004,gid=1008,output=path,order_names=list(orders),budgets=list(BUDGETS),views=list(VIEWS),
                status_counts=stats,ledger_rows=n,daily_columns=ncols,calendar_days=DAYS,native_rows=DAYS*24,native_step_minutes=60,
                time_basis='UTC',unit='ug/m3',placement_task='t30979',primary_task='t30944',fit_task='t30920',partition_task='t30932',
                common_day_view_raw_mask_counts=True,exact_set_alias_owners_resolved=True,future_read=False,retraining=False,
                primary_prediction_recomputed=False,inference_or_count_selection=False,scientific_acceptance=False)
    if kind:
        start=RANDOM.index(orders[0]);wanted.update(random_range=[start,start+11],external_owner_sources=[])
        if kind==2:wanted['owner_publication_facts']=[]
    else: wanted['primary_original_totals_checked']=True
    if any(report.get(k)!=v for k,v in wanted.items()) or len(ledger)!=n or len(columns)!=ncols or len(points)!=ncols:
        raise ValueError('accepted block identity/axes/dimensions differ: '+shard)
    for k,shape,dtype in (('day_start_us',(DAYS,),'int64'),('model_sse',(DAYS,ncols),'float64'),('valid_count',(DAYS,ncols),'int64')):
        a=arrays[k]
        if a.shape!=shape or a.dtype!=np.dtype(dtype) or report['artifacts'][k+'.npy']!=dict(shape=list(shape),dtype=dtype):
            raise ValueError('accepted daily declaration differs: '+shard+'/'+k)
    epoch=np.datetime64('2022-01-01T00:00:00','us').astype(np.int64)
    if not np.array_equal(arrays['day_start_us'], epoch+np.arange(DAYS,dtype=np.int64)*86400000000):
        raise ValueError('accepted exact UTC calendar differs')
    losses,counts=arrays['model_sse'],arrays['valid_count']
    common=counts[:,:2].copy()
    if (not np.array_equal(counts, np.tile(common,(1,n))) or tuple(common.sum(axis=0))!=COUNTS or np.any(counts<0)
            or not np.isfinite(losses).all() or np.any(losses<0) or np.any((counts==0)&(losses!=0))):
        raise ValueError('incompatible common-valid counts or invalid stored losses: '+shard)
    total=losses.sum(axis=0)
    result={};sets=set()
    for i,(order,budget) in enumerate((o,b) for o in orders for b in BUDGETS):
        row=ledger[i];key=f'{CASE}/{order}/k{budget}'
        status='primary_saved_prediction' if order==PRIMARY else 'computed'
        direct=dict(coordinate_key=key,case=CASE,order_name=order,budget=budget,owner_key=key,status=status,
                    daily_columns=dict(zip(VIEWS,(2*i,2*i+1))))
        if kind:direct.update(owner_shard=shard,daily_source=path)
        selected=row.get('selected_rows',[]);set_key=(budget,tuple(sorted(selected)))
        if (any(row.get(k)!=v for k,v in direct.items()) or len(selected)!=budget or len(set(selected))!=budget
                or any(type(x) is not int or not 0<=x<146 for x in selected) or set_key in sets):
            raise ValueError('original direct owner/selected coordinate differs: '+key)
        sets.add(set_key)
        for j,view in enumerate(VIEWS):
            c=2*i+j;identity=dict(coordinate_key=key,view=view)
            if (columns[c]!=identity or any(points[c].get(k)!=v for k,v in identity.items())
                    or points[c].get('valid_count')!=COUNTS[j]
                    or not np.isclose(total[c],points[c]['model_sse'],rtol=1e-12,atol=1e-8)):
                raise ValueError('stored column or pooled model SSE differs: '+key)
        result[order,budget]=losses[:,2*i:2*i+2].copy()
    return result,common,sets


def common_draw_weights(quarter_days=QUARTERS, length=BLOCK, replicates=REPLICATES, seed=SEED):
    rng=np.random.Generator(np.random.PCG64(seed))
    offsets=np.arange(length)[None,None,:];pieces=[];offset=0
    for n in quarter_days:
        starts=rng.integers(0,n,size=(replicates,(n+length-1)//length))
        pieces.append(((starts[:,:,None]+offsets)%n).reshape(replicates,-1)[:,:n]+offset)
        offset+=n
    indices=np.concatenate(pieces,axis=1)
    return np.stack([np.bincount(idx,minlength=offset) for idx in indices]).astype(np.float64)


def simultaneous(primary,controls,count,weights,rank):
    denominator=count.sum(axis=0)
    drawn_count=weights@count
    if np.any(denominator<=0) or np.any(drawn_count<=0):raise ValueError('empty original or resampled common denominator')
    difference=controls-primary
    point=difference.sum(axis=0)/denominator
    draws=(weights@difference)/drawn_count
    if not np.isfinite(draws).all() or not np.isfinite(point).all():raise ValueError('nonfinite paired contrast')
    variable=np.max(draws,axis=0)>np.min(draws,axis=0)
    sd=draws.std(axis=0,ddof=1)
    if not np.isfinite(sd).all() or np.any(variable&(sd<=0)):raise ValueError('invalid bootstrap scale')
    maxima=np.max(np.abs((draws[:,variable]-point[variable])/sd[variable]),axis=1) if np.any(variable) else None
    critical=float(np.partition(maxima,rank-1)[rank-1]) if maxima is not None else None
    if critical is not None and not np.isfinite(critical):raise ValueError('invalid simultaneous critical value')
    return point,sd,variable,critical


def analyze(scores, common):
    coords=[];left=[];right=[];counts=[]
    for ci,control in enumerate(CONTROLS):
        for bi,b in enumerate(BUDGETS):
            control_loss=(np.mean(np.stack([scores[o,b] for o in RANDOM]),axis=0) if ci==3 else scores[control,b])
            for vi in range(2):
                coords.append((ci,bi,vi));left.append(scores[PRIMARY,b][:,vi]);right.append(control_loss[:,vi]);counts.append(common[:,vi])
    left,right,count=map(np.column_stack,(left,right,counts))
    point,sd,variable,k=simultaneous(left,right,count,common_draw_weights(),RANK)
    denom=count.sum(axis=0);m1=left.sum(axis=0)/denom;m2=right.sum(axis=0)/denom
    rows=[]
    for j,(ci,bi,vi) in enumerate(coords):
        d=float(point[j]);s=float(sd[j]) if variable[j] else 0.0
        lo,hi=(d-k*s,d+k*s) if variable[j] else (None,None)
        direction=('unavailable' if lo is None else 'primary_lower_mse' if lo>0 else 'control_lower_mse' if hi<0 else 'includes_zero')
        rows.append([ci,bi,vi,'estimated' if lo is not None else 'unavailable_zero_variance',float(m1[j]),float(m2[j]),d,s,lo,hi,
                     direction,False,None if lo is not None else 'nonidentical_zero_variance'])
    return rows,k


def run(task,node):
    config=definition()
    inputs=source_inputs();scores={};owner_sets=set();common=None
    def path(key):
        row=inputs[key];p=Path(row['path'])
        if not 0<p.stat().st_size<=row['max_bytes']:raise ValueError('missing or oversized accepted block input: '+key)
        return p
    for group in GROUPS:
        shard=group[0]
        js=[json.loads(path(shard+'/'+n+'.json').read_text(encoding='utf-8')) for n in ('complete','ledger','columns','point_totals')]
        arrays={n:np.load(path(shard+'/'+n+'.npy'),mmap_mode='r',allow_pickle=False) for n in ('day_start_us','model_sse','valid_count')}
        new,counts,sets=check_block(group,*js,arrays)
        if (set(new)&set(scores) or sets&owner_sets or common is not None and not np.array_equal(counts,common)):
            raise ValueError('across-block duplicate coordinate/direct owner or different day/view counts')
        scores.update(new);owner_sets.update(sets);common=counts
    if len(scores)!=1236 or len(owner_sets)!=1236:raise ValueError('accepted 4+99 by 12 panel not closed')
    rows,critical=analyze(scores,common)
    return dict(schema=NAME,state=STATE,case=CASE,scheduler_task_id=task,node=node,uid=1004,gid=1008,output=specification()['output'],
        closure=dict(task_ids=[g[2] for g in GROUPS],scoring_blocks=10,random_placements=99,original_budget_coordinates=1236,
                     original_daily_view_columns=2472,exact_set_aliases=0,calendar_days=DAYS,common_valid_counts=list(COUNTS),
                     complete_unique_direct_ownership=True,point_totals_close=True),
        axes=dict(controls=list(CONTROLS),budgets=list(BUDGETS),views=list(VIEWS)),interval_rows=rows,interval_columns=list(INTERVAL_COLUMNS),
        contrast_count=len(rows),joint_critical_value=critical,replicates=REPLICATES,seed=SEED,block_days=BLOCK,
        quarter_day_counts=list(QUARTERS),critical_order_one_based=RANK,common_day_draws=True,simultaneous_alpha_two_sided=.05,
        estimand=config['estimand'],limitations=config['limitations'],raw_truth_read=False,prediction_recomputed=False,
        future_read=False,deployment_selection=False,replicate_arrays_written=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--write',action='store_true');a=p.parse_args()
    if not a.write:p.error('only the fixed Scheduleurm worker mode is supported')
    node=socket.gethostname().split('.',1)[0];task=os.environ.get('SCHEDULEURM_TASK_ID','')
    out=Path(specification()['output'])
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve()!=Path(ROOT).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve() or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or sys.version.split()[0]!='3.10.14' or out.exists()
            or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('original Scheduleurm runtime or exclusive output differs')
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,)*2)
    load_math();report=run(task,node)
    body=(json.dumps(report,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    if len(body)>32768:raise ValueError('full 96-row small summary exceeds 32768 bytes')
    out.mkdir(parents=True,exist_ok=False)
    with (out/'complete.json').open('xb') as stream:stream.write(body)
    print(json.dumps(dict(state=STATE,case=CASE,task=task,rows=len(report['interval_rows']),complete_bytes=len(body))))


if __name__=='__main__':main()
