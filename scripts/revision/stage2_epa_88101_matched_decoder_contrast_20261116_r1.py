"""Direct decoder contrasts on the original fixed EPA physical placements."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

import numpy as np

NAME = Path(__file__).stem
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = ROOT.parent/'conda_envs/scomp-py310/bin/python'
SNAPSHOT, OUTPUT = ROOT/'code_snapshots'/NAME, ROOT/'data'/NAME
CASE, STATE = 'two_cases', 'EPA_FIXED_PLACEMENT_DIRECT_DECODER_INFERENCE_PUBLISHED_NOT_SELECTION'
NODES = tuple('node%03d' % i for i in range(1, 7))
SOURCE = ROOT/'data/stage2_epa_88101_validation_daily_statistics_20261110_r2/two_cases'
OLD_NAME = 'stage2_epa_88101_paired_inference_20261110_r1'
READER = ROOT/'code_snapshots'/OLD_NAME/(OLD_NAME+'.py')
SAMPLER = READER.with_name('stage2_epa_88101_paired_inference_math_20261110_r1.py')
MEM = 4294967296
BUDGETS = {'L1__full_training':[2,4,8,11,15,23,32,38,47,53,63],
    'L2__full_training':[6,16,31,47,62,94,136,156,204,218,272]}
VIEWS = ('all_network', 'fixed_sentinel')
METHODS = ('sample_lmmse', 'tikhonov')
KEYS = [(case,k,view) for case,ks in BUDGETS.items() for k in ks for view in VIEWS]
COLUMNS = ('case','budget','view','mse_sample_minus_tikhonov','bootstrap_sd','lower','upper','status')


def source_inputs():
    return dict(daily_complete=dict(path=(SOURCE/'complete.json').as_posix(),max_bytes=32768),
        day_start_us=dict(path=(SOURCE/'day_start_us.npy').as_posix(),max_bytes=365*8+512),
        model_sse=dict(path=(SOURCE/'model_sse.npy').as_posix(),max_bytes=365*88*8+512),
        valid_count=dict(path=(SOURCE/'valid_count.npy').as_posix(),max_bytes=365*88*8+512),
        reader=dict(path=READER.as_posix(),max_bytes=32768), sampler=dict(path=SAMPLER.as_posix(),max_bytes=32768))


def modules():
    def load(role, path):
        spec = importlib.util.spec_from_file_location('scomp_epa_decoder_'+role, path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    reader, sampler = load('reader',READER), load('sampler',SAMPLER)
    if (reader.DAILY_TASK,reader.DAILY_OUTPUT,reader.BUDGETS,reader.VIEWS)!=('t30919',SOURCE,BUDGETS,VIEWS):
        raise ValueError('accepted daily contract changed')
    if (sampler.REPLICATES,sampler.SEED,sampler.QUARTER_DAYS,sampler.BLOCK_DAYS)!=(9999,20261109,(90,91,92,92),(28,21,21,35)):
        raise ValueError('accepted common sampler contract changed')
    return reader,sampler


def validate_design(d):
    expected=dict(schema=NAME,source_task='t30919',methods=list(METHODS),budgets=BUDGETS,views=list(VIEWS),
        validation_GMT=['2022-01-01T00:00:00','2023-01-01T00:00:00'],
        contrast='sample_LMMSE_minus_Tikhonov_hourly_MSE_in_(ug/m3)^2',
        scope=dict(contrasts=44,input_columns=88,strict_bandlimited_outside_family_unavailable_view_coordinates=44),
        resampling=dict(replicates=9999,seed=20261109,quarter_day_counts=[90,91,92,92],block_days=[28,21,21,35],common_day_draw=True),
        execution=dict(cpus=1,ram_mib=4096,virtual_limit_bytes=MEM,timeout_seconds=3600,max_auto_retry=0,result_sync=False),
        future_read=False,deployment_selection=False)
    si=d.get('interval',{})
    if (any(d.get(k)!=v for k,v in expected.items())
        or (si.get('level'),si.get('sides'),si.get('family'),si.get('critical'))!=(
        .95,'two-sided','all estimable case-budget-view contrasts jointly',
        '9500th ordered max absolute centered replicate deviation divided by coordinate bootstrap SD')):
        raise ValueError('frozen comparison binding differs')


def load_math():
    a,b=modules()
    return dict(reader=Path(a.__file__).as_posix(),sampler=Path(b.__file__).as_posix())


def read_daily(reader):
    inputs=source_inputs()
    def bounded(role):
        item=inputs[role];p=Path(item['path'])
        if not 0<p.stat().st_size<=item['max_bytes']: raise ValueError('daily source length differs: '+role)
        return p
    report=json.loads(bounded('daily_complete').read_text(encoding='utf-8'))
    ledger=reader.validate_daily_record(report)
    values=[]
    for role,shape,dtype in [('day_start_us',(365,),'int64'),('model_sse',(365,88),'float64'),('valid_count',(365,88),'int64')]:
        a=np.load(bounded(role),mmap_mode='r',allow_pickle=False)
        if a.shape!=shape or a.dtype!=np.dtype(dtype) or report['artifacts'][role+'.npy']!=dict(shape=list(shape),dtype=dtype):
            raise ValueError('daily array declaration differs: '+role)
        values.append(a)
    day,sse,count=values
    expected=np.arange(np.datetime64('2022-01-01'),np.datetime64('2023-01-01')).astype('datetime64[us]').astype(np.int64)
    if not np.array_equal(day,expected): raise ValueError('original GMT day axis differs')
    return ledger,sse,count


def pair(ledger,sse,count):
    roles={(r[0],r[2],r[3],r[1]):r[5] for r in ledger if r[4]=='available'}
    a,b=([roles[(*key,m)] for key in KEYS] for m in METHODS)
    if len(roles)!=88 or sorted(a+b)!=list(range(88)): raise ValueError('44 unique pairs do not consume all 88 columns')
    if np.any(~np.isfinite(sse)) or np.any(sse<0) or np.any(count<0): raise ValueError('invalid daily sufficient statistics')
    n=count[:,a]
    if not np.array_equal(n,count[:,b]): raise ValueError('paired day-level raw-valid counts differ')
    if np.any((count==0)&(sse!=0)): raise ValueError('nonzero daily loss without valid coordinates')
    return sse[:,a]-sse[:,b],n


def inference(delta,n,complete_draw):
    def pool(a,b):
        return np.divide(a,b,out=np.full(a.shape,np.nan),where=b>0)
    point=pool(delta.sum(0),n.sum(0))
    draws=np.stack([pool(delta[j].sum(0),n[j].sum(0)) for j in map(complete_draw,range(9999))])
    usable=np.isfinite(point)&np.all(np.isfinite(draws),axis=0)
    usable &= np.any(draws!=draws[0],axis=0)
    sd=np.full(len(point),np.nan)
    sd[usable]=draws[:,usable].std(0,ddof=1)
    usable &= np.isfinite(sd)&(sd>0)
    critical=None
    if np.any(usable):
        maxima=np.abs((draws[:,usable]-point[usable])/sd[usable]).max(1)
        critical=float(np.partition(maxima,9499)[9499])
    rows=[]
    for i,key in enumerate(KEYS):
        p=float(point[i]) if np.isfinite(point[i]) else None
        if usable[i]:
            d=float(sd[i]); radius=critical*d
            rows.append([*key,p,d,p-radius,p+radius,'defined'])
        else:
            rows.append([*key,p,None,None,None,'undefined_draw_or_nonpositive_sd'])
    return rows,critical


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    if not parser.parse_args().write: return 0
    import resource
    node=socket.gethostname().split('.',1)[0];task=os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
            or Path.cwd()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve()
            or (sys.version.split()[0],np.__version__)!=('3.10.14','2.1.3')
            or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('original compute/runtime scope required')
    design=json.loads(Path(SNAPSHOT/(NAME+'.json')).read_text(encoding='utf-8'))
    validate_design(design)
    resource.setrlimit(resource.RLIMIT_AS,(MEM,resource.getrlimit(resource.RLIMIT_AS)[1]))
    reader,sampler=modules()
    delta,n=pair(*read_daily(reader))
    rows,critical=inference(delta,n,sampler.day_indices)
    output=Path(OUTPUT/CASE)
    report=dict(schema=NAME,state=STATE,output=output.as_posix(),scheduler_task_id=task,node=node,uid=1004,gid=1008,
        daily_source_task='t30919',columns=list(COLUMNS),rows=rows,critical=critical,
        contrasts=44,input_columns=88,strict_bandlimited_unavailable_view_coordinates=44,matched_daily_counts=True,
        replicates=9999,seed=20261109,block_days=[28,21,21,35],confidence_two_sided=.95,
        tikhonov_lower_mse=sum(r[5] is not None and r[5]>0 for r in rows),
        sample_lmmse_lower_mse=sum(r[6] is not None and r[6]<0 for r in rows),
        daily_statistics_recomputed=False,prediction_or_training=False,future_read=False,deployment_selection=False)
    body=(json.dumps(report,allow_nan=False,separators=(',',':'))+'\n').encode()
    if len(body)>32768: raise ValueError('small publication limit exceeded')
    output.mkdir(parents=True,exist_ok=False)
    with (output/'complete.json').open('xb') as f: f.write(body)
    print(json.dumps(dict(state=STATE,complete=(output/'complete.json').as_posix())))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
