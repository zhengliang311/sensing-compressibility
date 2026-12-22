"""One frozen 24-member decoder comparison from accepted EEA daily statistics."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

import numpy as np

NAME = 'stage2_eea_decoder_inference_20261205_r1'
STATE = 'EEA_24_PAIRED_DECODER_INTERVALS_PUBLISHED_NOT_SELECTION'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = ROOT.parent/'conda_envs/scomp-py310/bin/python'
SNAPSHOT, OUTPUT = ROOT/'code_snapshots'/NAME, ROOT/'data'/NAME
CASE, DAYS = 'eea_l0', 365
BUDGETS = (3,7,15,22,29,44,52,73,77,102,103,129)
VIEWS, COUNTS = ('all_network','fixed_sentinel'), (1259446,129892)
TASKS = ('t39083','t42173','t42174','t42175','t42176','t42177','t42178','t42179','t42180','t42181','t42182','t42183')
SOURCE_NODES = ('node002','node002','node005','node002','node005','node002','node005','node002','node005','node002','node005','node005')
CALIBRATION_TASKS = ('t38208','t38234','t38235','t38236','t38237','t38403','t38393','t38404','t38405','t38406','t38407','t38408')
NODES = tuple(f'node{i:03d}' for i in range(1,7))
TIK_NAME = 'stage2_eea_tikhonov_validation_20261126_r1'
SAMPLE_NAME = 'stage2_eea_webtris_matched_placement_scoring_20261117_r1'
SAMPLE = ROOT/'data'/SAMPLE_NAME/CASE/'deterministic'
MATH_NAME = 'stage2_eea_matched_placement_inference_20261120_r1'
MATH_SOURCE = ROOT/'code_snapshots'/MATH_NAME/(MATH_NAME+'.py')
PRIMARY = 'multilayer_informed_primary'
QUARTERS, BLOCK, REPLICATES, SEED, RANK = (90,91,92,92),14,9999,20261120,9500
MEMORY_BYTES = 4*1024**3


def targets():
    return [dict(budget=b,task_id=t,node=n,calibration_task=c,
                 output=(ROOT/'data'/TIK_NAME/('k%04d'%b)).as_posix(),
                 sample_daily_columns=dict(zip(VIEWS,(2*i,2*i+1))))
            for i,(b,t,n,c) in enumerate(zip(BUDGETS,TASKS,SOURCE_NODES,CALIBRATION_TASKS))]


def definition():
    source=Path(__file__).resolve()
    path=source.with_suffix('.json') if source.parent.name==NAME else source.parents[2]/'configs'/(NAME+'.json')
    value=json.loads(path.read_text(encoding='utf-8'))
    expected=dict(schema=NAME,case=CASE,state='FROZEN_ORIGINAL_24_DECODER_DESIGN_BOUND_TO_ACCEPTED_DAILY_PAIRS',
        frozen_design='configs/stage2_eea_decoder_comparison_20261126_r1.json',budgets=list(BUDGETS),views=list(VIEWS),
        targets=targets(),sample_source=SAMPLE.as_posix(),sample_task='t30981',calendar_days=DAYS,
        expected_valid_counts=list(COUNTS),quarter_day_counts=list(QUARTERS),block_days=BLOCK,replicates=REPLICATES,
        seed=SEED,critical_order_one_based=RANK,confidence_two_sided=.95,contrast_count=24,
        contrast='sample_lmmse_minus_tikhonov_hourly_mse',raw_truth_read=False,prediction_recomputed=False,
        future_read=False,deployment_selection=False)
    if any(value.get(k)!=v for k,v in expected.items()):raise ValueError('frozen 24-member decoder definition differs')
    return value


def numerical_module(production=True):
    path=Path(MATH_SOURCE) if production else Path(__file__).with_name(MATH_NAME+'.py')
    spec=importlib.util.spec_from_file_location('eea24_original_pure_math',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def expected_source_bindings():
    return dict(inference_math=MATH_SOURCE.as_posix(),numpy='2.1.3')


def load_math():
    module=numerical_module()
    if np.__version__!='2.1.3' or str(Path(module.__file__).resolve())!=MATH_SOURCE.as_posix():
        raise ValueError('original accepted pure-math runtime differs')
    return expected_source_bindings()


def specification():
    return dict(case=CASE,output=(OUTPUT/CASE).as_posix())


def source_inputs():
    out={'source_math':dict(path=MATH_SOURCE.as_posix(),max_bytes=65536)}
    for label,directory,columns in [('sample',SAMPLE,96)]+[(str(t['budget']),PurePosixPath(t['output']),2) for t in targets()]:
        for name,bound in [('complete.json',32768),('day_start_us.npy',DAYS*8+512),
                ('model_sse.npy',DAYS*columns*8+512),('valid_count.npy',DAYS*columns*8+512),
                ('matched_reference_sse.npy',DAYS*columns*8+512)]:
            out[label+'/'+name]=dict(path=(directory/name).as_posix(),max_bytes=bound)
    for name,bound in [('ledger.json',524288),('columns.json',65536)]:
        out['sample/'+name]=dict(path=(SAMPLE/name).as_posix(),max_bytes=bound)
    return out


def bind_pairs(sample_report,ledger,columns,sample,pairs):
    """Join accepted own-budget columns; do not call a scoring or old acceptance worker."""
    expected=dict(schema=SAMPLE_NAME,state='EEA_WEBTRIS_MATCHED_PLACEMENT_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE',
        shard='deterministic',case=CASE,scheduler_task_id='t30981',node='node003',uid=1004,gid=1008,
        output=SAMPLE.as_posix(),budgets=list(BUDGETS),views=list(VIEWS),calendar_days=DAYS,daily_columns=96,
        primary_task='t30944',fit_task='t30920',partition_task='t30932',future_read=False)
    if any(sample_report.get(k)!=v for k,v in expected.items()) or len(columns)!=96:
        raise ValueError('original sample publication/axis differs')
    if [r[0].get('budget') for r in pairs]!=list(BUDGETS):raise ValueError('twelve unique original budgets required in frozen order')
    calendar=np.arange(1640995200000000,1672531200000000,86400000000,dtype=np.int64)
    def daily(a,cols):
        for name,dtype,shape in [('day_start_us',np.int64,(DAYS,)),('valid_count',np.int64,(DAYS,cols)),
                ('model_sse',np.float64,(DAYS,cols)),('matched_reference_sse',np.float64,(DAYS,cols))]:
            if a[name].dtype!=dtype or a[name].shape!=shape:raise ValueError('daily dtype/shape differs: '+name)
        if not np.array_equal(a['day_start_us'],calendar):raise ValueError('original daily calendar differs')
    daily(sample,96)
    left=[];right=[];counts=[];used=set();sentinels=None;last_ids=[]
    for target,(report,arrays) in zip(targets(),pairs):
        budget=target['budget'];key=f'{CASE}/{PRIMARY}/k{budget}'
        wanted=dict(schema=TIK_NAME,state='EEA_FIXED_LAMBDA_VALIDATION_DAILY_SCORES_PUBLISHED_NOT_INFERENCE',
            case=CASE,budget=budget,scheduler_task_id=target['task_id'],node=target['node'],uid=1004,gid=1008,
            output=target['output'],calibration_task=target['calibration_task'],selected_lambda=.0001,
            sample_daily_task='t30981',sample_daily_source=SAMPLE.as_posix(),sample_daily_columns=target['sample_daily_columns'],
            calendar_days=DAYS,validation_rows=8760,paired_daily_counts_equal=True,matched_reference_equal=True,
            sample_prediction_recomputed=False,future_read=False)
        if any(report.get(k)!=v for k,v in wanted.items()):raise ValueError('own-budget accepted Tikhonov binding differs')
        ids=report['selected_physical_ids'];sent=report['fixed_sentinel_physical_ids']
        if (len(ids)!=budget or len(set(ids))!=budget or ids[:len(last_ids)]!=last_ids or len(sent)!=15
                or len(set(sent))!=15 or set(ids)&set(sent) or sentinels is not None and sent!=sentinels):
            raise ValueError('physical prefixes/fixed sentinel identity differs')
        last_ids=ids;sentinels=sent
        own=[r for r in ledger if r.get('coordinate_key')==key]
        if len(own)!=1:raise ValueError('sample coordinate missing or duplicated')
        owner=own[0];indices=[target['sample_daily_columns'][v] for v in VIEWS]
        if (owner.get('owner_key')!=key or owner.get('status')!='primary_saved_prediction'
                or owner.get('daily_columns')!=target['sample_daily_columns'] or used.intersection(indices)
                or any(columns[c]!=dict(coordinate_key=key,view=v) for c,v in zip(indices,VIEWS))):
            raise ValueError('budget/view column ownership differs')
        used.update(indices);daily(arrays,2)
        count=sample['valid_count'][:,indices]
        if (not np.array_equal(arrays['valid_count'],count) or tuple(count.sum(axis=0))!=COUNTS or np.any(count<0)):
            raise ValueError('paired original daily counts differ')
        reference=sample['matched_reference_sse'][:,indices]
        if not np.allclose(arrays['matched_reference_sse'],reference,rtol=1e-12,atol=1e-8):
            raise ValueError('paired same-information reference differs')
        sse=sample['model_sse'][:,indices]
        for values in (sse,arrays['model_sse'],reference,arrays['matched_reference_sse']):
            if not np.isfinite(values).all() or np.any(values<0) or np.any(values[count==0]!=0):
                raise ValueError('nonfinite/negative loss or loss on empty day')
        left.append(arrays['model_sse']);right.append(sse);counts.append(count)
    if len(used)!=24:raise ValueError('24 distinct original sample columns required')
    return np.concatenate(left,axis=1),np.concatenate(right,axis=1),np.concatenate(counts,axis=1)


def infer(tikhonov,sample,count,math):
    weights=math.common_draw_weights(quarter_days=QUARTERS,length=BLOCK,replicates=REPLICATES,seed=SEED)
    point,sd,variable,critical=math.simultaneous(tikhonov,sample,count,weights,RANK)
    denominator=count.sum(axis=0);tik=tikhonov.sum(axis=0)/denominator;sam=sample.sum(axis=0)/denominator
    rows=[]
    for i,(budget,view) in enumerate((b,v) for b in BUDGETS for v in VIEWS):
        lo,hi=(float(point[i]-critical*sd[i]),float(point[i]+critical*sd[i])) if variable[i] else (None,None)
        rows.append(dict(budget=budget,view=view,tikhonov_mse=float(tik[i]),sample_lmmse_mse=float(sam[i]),
            sample_minus_tikhonov_mse=float(point[i]),bootstrap_sd=float(sd[i]) if variable[i] else 0.,
            simultaneous_lower=lo,simultaneous_upper=hi,
            interval_status='estimated' if variable[i] else 'unavailable_zero_variance',
            classification='unavailable' if lo is None else 'tikhonov_lower_mse' if lo>0 else 'sample_lmmse_lower_mse' if hi<0 else 'includes_zero'))
    return rows,critical


def run(task,node):
    started=time.monotonic();config=definition();inputs=source_inputs()
    def path(role):
        entry=inputs[role];p=Path(entry['path'])
        if not 0<p.stat().st_size<=entry['max_bytes']:raise ValueError('missing/oversized inference input: '+role)
        return p
    def js(role):return json.loads(path(role).read_text(encoding='utf-8'))
    def arrays(label):
        return {n:np.load(path(label+'/'+n+'.npy'),mmap_mode='r',allow_pickle=False)
                for n in ('day_start_us','model_sse','matched_reference_sse','valid_count')}
    pair=bind_pairs(js('sample/complete.json'),js('sample/ledger.json'),js('sample/columns.json'),arrays('sample'),
        [(js(str(t['budget'])+'/complete.json'),arrays(str(t['budget']))) for t in targets()])
    rows,critical=infer(*pair,numerical_module())
    import resource
    return dict(schema=NAME,state=STATE,case=CASE,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        output=specification()['output'],source_targets=targets(),sample_task='t30981',contrast_count=24,calendar_days=DAYS,
        common_valid_counts=list(COUNTS),daily_counts_exact=True,same_information_reference_equal=True,
        original_column_ownership_equal=True,interval_rows=rows,joint_critical_value=critical,
        quarter_day_counts=list(QUARTERS),block_days=BLOCK,replicates=REPLICATES,seed=SEED,critical_order_one_based=RANK,
        confidence_two_sided=.95,contrast=config['contrast'],limitations=config['limitations'],
        elapsed_seconds=time.monotonic()-started,worker_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        raw_truth_read=False,prediction_recomputed=False,future_read=False,deployment_selection=False,replicate_arrays_written=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--write',action='store_true');a=p.parse_args()
    if not a.write:p.error('only fixed Scheduleurm worker execution is supported')
    node=socket.gethostname().split('.',1)[0];task=os.environ.get('SCHEDULEURM_TASK_ID','');out=Path(specification()['output'])
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve()!=Path(ROOT).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve() or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or sys.version.split()[0]!='3.10.14' or out.exists()
            or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('fixed Scheduleurm runtime or exclusive output differs')
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,)*2);load_math();report=run(task,node)
    body=(json.dumps(report,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    if len(body)>32768:raise ValueError('24-row small summary exceeds32768 bytes')
    out.mkdir(parents=True,exist_ok=False)
    with (out/'complete.json').open('xb') as stream:stream.write(body)
    print(json.dumps(dict(state=STATE,task=task,rows=24,complete_bytes=len(body))))


if __name__=='__main__':main()
