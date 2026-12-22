"""Verify the first random block's persisted losses and direct owners on its node."""
import argparse
import base64
import json
import os
from pathlib import Path
import shlex

import prepare_submit_stage2_eea_webtris_matched_placement_random_first_once_20261117_r1 as first

ENV, LOCAL, w = first.ENV, first.LOCAL, first.worker
NAME = 'stage2_eea_webtris_matched_placement_random_verification_20261117_r1'
REVIEW = 'logs/stage2_eea_webtris_matched_placement_random_verifier_20261117_r1_independent_review.json'

REMOTE = r'''
import importlib.util,json,os,pathlib,socket,sys,types
import numpy as np
case,node,task,module_path,output=sys.argv[1:6]; expected_complete=json.loads(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise ValueError('compute identity differs')
out=pathlib.Path(output)
def j(p,bound):
    with pathlib.Path(p).open('rb') as f:b=f.read(bound+1)
    if not 0<len(b)<=bound:raise ValueError('metadata outside bound: '+str(p))
    return json.loads(b)
spec=importlib.util.spec_from_file_location('random_record_verifier_worker',module_path)
w=importlib.util.module_from_spec(spec);sys.modules[spec.name]=w;spec.loader.exec_module(w)
s=w.CASES[case];shard='random00_10';complete=j(out/'complete.json',32768)
if complete!=expected_complete or (complete['case'],complete['scheduler_task_id'],complete['node'])!=(case,task,node):
    raise ValueError('publication differs from original small first copy')
fixed=dict(schema=w.NAME,state=w.STATE,shard=shard,uid=1004,gid=1008,random_range=[0,11],
    order_names=['uniform_random_%02d'%i for i in range(11)],budgets=s['budgets'],views=list(w.VIEWS),
    calendar_days=s['days'],native_rows=s['rows'],native_step_minutes=s['step_minutes'],unit=s['unit'],time_basis=s['time_basis'],
    placement_task=s['placement_task'],fit_task=s['fit_task'],primary_task=s['primary_task'],partition_task='t30932',
    primary_prediction_recomputed=False,retraining=False,random_redraw=False,future_read=False,
    random_scoring_performed=True,inference_or_count_selection=False,scientific_acceptance=False)
if any(complete.get(k)!=v for k,v in fixed.items()):raise ValueError('frozen random block publication differs')
inputs=w.source_inputs(case)
def entry(role):
    x=inputs[role];p=pathlib.Path(x['path'])
    if not 0<p.stat().st_size<=x['max_bytes']:raise ValueError('source size differs: '+role)
    a=np.load(p,mmap_mode='r',allow_pickle=False)
    if list(a.shape)!=x['shape'] or a.dtype!=np.dtype(x['dtype']):raise ValueError('source declaration differs: '+role)
    return a
binding=types.SimpleNamespace(physical_ids=entry('validation_ids'),complete_ranking=entry('ranking'),sentinel_rows=entry('sentinel_rows'))
if not np.array_equal(binding.physical_ids[binding.sentinel_rows],entry('sentinel_ids')):raise ValueError('fixed sentinel IDs differ')
orders=w.base.bind_orders(case,j(inputs['placement_complete']['path'],32768),
    j(inputs['placement_orders']['path'],512*1024),binding)
raw=entry('mask');t=entry('timestamps');days=s['days'];steps=1440//s['step_minutes']
counts=w.common_day_counts(case,types.SimpleNamespace(mask=raw,timestamps=t,binding=binding))
global_ledger=w.build_global_ledger(case,orders);want=w.group_ledger(global_ledger,shard)
# These accepted small owner publications bind direct reuse; no old loss array is opened.
owners=w.load_owner_metadata(case,'deterministic',global_ledger,reader=j)
ledger=j(out/'ledger.json',1024*1024);cols=j(out/'columns.json',131072);totals=j(out/'point_totals.json',262144)
n=complete['daily_columns']
if len(ledger)!=len(want) or len(ledger)!=complete['ledger_rows'] or len(cols)!=n or len(totals)!=n:
    raise ValueError('published full random coordinate or column count differs')
actual={}
for f,shape,dtype in [('day_start_us',(days,),'int64'),('model_sse',(days,n),'float64'),
        ('matched_reference_sse',(days,n),'float64'),('valid_count',(days,n),'int64')]:
    p=out/(f+'.npy')
    if not 0<p.stat().st_size<=int(np.prod(shape))*8+512:raise ValueError('published array size differs: '+f)
    a=np.load(p,mmap_mode='r',allow_pickle=False)
    if a.shape!=shape or a.dtype!=np.dtype(dtype) or complete['artifacts'][f+'.npy']!=dict(shape=list(shape),dtype=dtype):
        raise ValueError('published array declaration differs: '+f)
    actual[f]=a
if not np.array_equal(actual['day_start_us'],t[::steps]):raise ValueError('output day axis differs')
status_counts=dict(computed=0,exact_set_alias=0);next_col=0;external=set();within=0
for a,b in zip(ledger,want):
    if any(a.get(k)!=v for k,v in b.items() if k!='daily_columns'):
        raise ValueError('original random physical prefix or direct owner differs')
    key=a['coordinate_key'];state=a['status'];status_counts[state]+=1
    if state=='exact_set_alias':
        if a['owner_key'] not in owners:raise ValueError('alias owner absent or not direct')
        owner=owners[a['owner_key']]
        if a['daily_source']!=owner['daily_source'] or a['daily_columns']!=owner['daily_columns']:
            raise ValueError('alias source or columns differ')
        for v,view in enumerate(w.VIEWS):
            if owner['point_totals'][view]['valid_count']!=int(counts[:,v].sum()):raise ValueError('alias count differs')
        if a['owner_shard']=='deterministic':external.add(a['daily_source'])
        elif a['owner_shard']==shard:within+=1
        else:raise ValueError('unreleased external random owner')
        continue
    inds=dict(zip(w.VIEWS,(next_col,next_col+1)))
    if a['daily_columns']!=inds:raise ValueError('owned daily columns missing or duplicate')
    point={}
    for v,view in enumerate(w.VIEWS):
        c=inds[view];p=totals[c];identity=dict(coordinate_key=key,view=view)
        if cols[c]!=identity or any(p.get(k)!=x for k,x in identity.items()):raise ValueError('column/total key differs')
        ns=actual['valid_count'][:,c]
        if not np.array_equal(ns,counts[:,v]) or int(ns.sum())!=p['valid_count']:raise ValueError('day-level raw-valid count differs')
        for kind in ('model_sse','matched_reference_sse'):
            loss=actual[kind][:,c]
            if not np.all(np.isfinite(loss)&(loss>=0)) or np.any((ns==0)&(loss!=0)) or not np.isclose(loss.sum(),p[kind],rtol=1e-12,atol=1e-8):
                raise ValueError('daily loss closure differs: '+kind)
        point[view]=p
    d=a['numerical_diagnostics']
    for k,limit in [('maximum_normalized_backward_error',1e-10),('maximum_conservative_forward_error_bound',1e-4)]:
        if not np.isfinite(d[k]) or not 0<=d[k]<=limit:raise ValueError('original numerical constraint differs')
    owners[key]=dict(daily_source=a['daily_source'],daily_columns=inds,point_totals=point)
    next_col+=2
if next_col!=n or status_counts!=complete['status_counts'] or sorted(external)!=complete['external_owner_sources']:
    raise ValueError('random coverage or direct ownership incomplete')
print(json.dumps(dict(state='RANDOM_FIRST_PERSISTED_DAILY_AND_DIRECT_OWNERS_VERIFIED',case=case,node=node,
    task_id=task,shard=shard,random_range=[0,11],days=days,ledger_rows=len(ledger),daily_columns=n,
    status_counts=status_counts,external_owner_sources=sorted(external),within_shard_aliases=within,
    valid_counts=counts.sum(axis=0).tolist(),prediction_recomputed=False,old_daily_arrays_read=False,
    future_read=False,inference=False),sort_keys=True))
'''


def write(case,label,value):
    with (LOCAL/'logs'/(NAME+'.'+case+'.'+label+'.json')).open('x',encoding='utf-8') as f:
        json.dump(value,f,sort_keys=True,allow_nan=False);f.write('\n')


def verify(case):
    if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical cwd required')
    review=first.read(REVIEW)
    if (review.get('independent'),review.get('verifier'))!=('PASS_PERSISTED_RANDOM_FIRST_VALIDATION_ONLY',
            'scripts/revision/'+Path(__file__).name):raise RuntimeError('new persisted verifier independent review required')
    prefix=str(first.BASE.relative_to(LOCAL))+'.'+case
    receipt=first.read(prefix+'.receipt.json');copy=first.read(prefix+'.first_copy.json')
    summary=first.read(copy['original']);task,node=receipt['task_id'],receipt['node']
    if (copy.get('case'),copy.get('shard'),copy.get('task_id'),copy.get('node'),copy.get('original_exit_code'),
            copy.get('original_exit_token_matches'),copy.get('first_copy_bytes_compared'))!=(case,first.SHARD,task,node,0,True,True):
        raise RuntimeError('new original first-copy identity not established')
    if receipt['output']!=w.specification(case)['output']:raise RuntimeError('first-block path differs')
    write(case,'intent',dict(task_id=task,node=node,scope='new random losses and direct owner metadata only'))
    payload=base64.b64encode(REMOTE.encode()).decode()
    cmd=shlex.join(['env',*[k+'='+v for k,v in ENV.items()],w.PYTHON.as_posix(),'-B','-c',
        'import base64;exec(compile(base64.b64decode('+repr(payload)+'),"<random-verifier>","exec"))',
        case,node,task,(w.SNAPSHOT/(w.NAME+'.py')).as_posix(),receipt['output'],json.dumps(summary,separators=(',',':'))])
    with first.access.KeyObservationSession(first.protocol.keys()) as s:
        r=s.node(node,cmd,timeout=45)
        write(case,'result',dict(gateway=s.selected_gateway,returncode=r.returncode,stdout=r.stdout,stderr=r.stderr))
    if r.returncode or r.stderr or len(r.stdout.encode())>8192:raise RuntimeError('selected verifier incomplete; no later request or replay')
    out=json.loads(r.stdout)
    if (out.get('state'),out.get('case'),out.get('task_id'),out.get('node'))!=(
            'RANDOM_FIRST_PERSISTED_DAILY_AND_DIRECT_OWNERS_VERIFIED',case,task,node):raise RuntimeError('persisted verification identity differs')
    write(case,'verified',out);return out


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--case',choices=w.CASES,required=True)
    try:out=verify(p.parse_args(argv).case);code=0
    except Exception as ex:out=dict(state='HOLD_NO_EXTRA_REQUEST_OR_REPLAY',error=str(ex));code=2
    finally:
        for name in first.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    print(json.dumps(out,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
