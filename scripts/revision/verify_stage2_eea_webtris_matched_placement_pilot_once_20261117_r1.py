"""Check persisted pilot controls and the common raw mask; return scalars only."""
import argparse
import base64
import json
import os
from pathlib import Path
import shlex

import prepare_submit_stage2_eea_webtris_matched_placement_pilots_once_20261117_r1 as pilot

ENV, LOCAL, w = pilot.ENV, pilot.LOCAL, pilot.worker
REVIEW = 'logs/stage2_eea_webtris_matched_placement_pilot_verifier_20261117_r1_independent_review.json'
NAME = 'stage2_eea_webtris_matched_placement_pilot_verification_20261117_r1'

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
spec=importlib.util.spec_from_file_location('pilot_record_verifier_worker',module_path)
w=importlib.util.module_from_spec(spec);sys.modules[spec.name]=w;spec.loader.exec_module(w)
s=w.CASES[case]; complete=j(out/'complete.json',32768)
if complete!=expected_complete or (complete['case'],complete['scheduler_task_id'],complete['node'])!=(case,task,node):
    raise ValueError('publication differs from original small first copy')
inputs=w.source_inputs(case)
def entry(role):
    x=inputs[role];p=pathlib.Path(x['path'])
    if not 0<p.stat().st_size<=x['max_bytes']:raise ValueError('source size differs: '+role)
    a=np.load(p,mmap_mode='r',allow_pickle=False)
    if list(a.shape)!=x['shape'] or a.dtype!=np.dtype(x['dtype']):raise ValueError('source declaration differs: '+role)
    return a
binding=types.SimpleNamespace(physical_ids=entry('validation_ids'),complete_ranking=entry('ranking'),
    sentinel_rows=entry('sentinel_rows'))
if not np.array_equal(binding.physical_ids[binding.sentinel_rows],entry('sentinel_ids')):raise ValueError('fixed sentinel IDs differ')
orders=w.bind_orders(case,j(inputs['placement_complete']['path'],32768),
    j(inputs['placement_orders']['path'],512*1024),binding)
old=w.bind_primary(case,j(inputs['primary_complete']['path'],32768))
raw=entry('mask'); t=entry('timestamps'); days,steps=s['days'],1440//s['step_minutes']
ticks=np.arange(np.datetime64(s['start'],'us'),np.datetime64(s['stop'],'us'),
    np.timedelta64(s['step_minutes'],'m')).astype(np.int64)
if not np.array_equal(t,ticks):raise ValueError('native validation calendar differs')
counts=[tuple(raw[:,v].reshape(days,steps,-1).sum(axis=(1,2),dtype=np.int64))
    for v in (np.arange(s['N']),binding.sentinel_rows)]
ledger=j(out/'ledger.json',512*1024); cols=j(out/'columns.json',65536); totals=j(out/'point_totals.json',131072)
want=w.build_ledger(case,orders); n=complete['daily_columns']
if len(want)!=len(ledger) or len(cols)!=len(totals) or len(cols)!=n:raise ValueError('published counts differ')
actual_arrays={}
for f,shape,dtype in [('day_start_us',(days,),'int64'),('model_sse',(days,n),'float64'),
    ('matched_reference_sse',(days,n),'float64'),('valid_count',(days,n),'int64')]:
    path=out/(f+'.npy')
    if not 0<path.stat().st_size<=int(np.prod(shape))*8+512:raise ValueError('published array size differs: '+f)
    a=np.load(path,mmap_mode='r',allow_pickle=False)
    if a.shape!=shape or a.dtype!=np.dtype(dtype) or complete['artifacts'][f+'.npy']!=dict(shape=list(shape),dtype=dtype):
        raise ValueError('published array declaration differs: '+f)
    actual_arrays[f]=a
if not np.array_equal(actual_arrays['day_start_us'],t[::steps]):raise ValueError('output day axis differs')
owners={}; next_col=0; primary=0
status_counts={k:0 for k in ('primary_saved_prediction','computed','exact_set_alias')}
for a,b in zip(ledger,want):
    if any(a.get(k)!=v for k,v in b.items() if k!='daily_columns'):raise ValueError('frozen physical prefix or direct owner differs')
    key=a['coordinate_key'];state=a['status'];status_counts[state]+=1
    inds=a['daily_columns']
    if state=='exact_set_alias':
        if a['owner_key'] not in owners or inds!=owners[a['owner_key']]:raise ValueError('alias owner or columns differ')
        continue
    if inds!=dict(zip(w.VIEWS,(next_col,next_col+1))):raise ValueError('owned daily columns missing or duplicate')
    owners[key]=inds;point={}
    for v,view in enumerate(w.VIEWS):
        c=inds[view];p=totals[c];col_identity=dict(coordinate_key=key,view=view)
        if cols[c]!=col_identity or any(p.get(k)!=x for k,x in col_identity.items()):raise ValueError('column/total key differs')
        ns=actual_arrays['valid_count'][:,c]
        if tuple(ns)!=counts[v] or int(ns.sum())!=p['valid_count']:raise ValueError('day-level raw-valid count differs')
        for kind in ('model_sse','matched_reference_sse'):
            loss=actual_arrays[kind][:,c]
            if not np.all(np.isfinite(loss)&(loss>=0)) or np.any((ns==0)&(loss!=0)) or not np.isclose(loss.sum(),p[kind],rtol=1e-12,atol=1e-8):
                raise ValueError('daily loss closure differs: '+kind)
        point[view]=p
    if state=='primary_saved_prediction':
        w.compare_primary(point,old[a['budget']]);primary+=1
    else:
        d=a['numerical_diagnostics']
        for k,limit in [('maximum_normalized_backward_error',1e-10),('maximum_conservative_forward_error_bound',1e-4)]:
            if not np.isfinite(d[k]) or not 0<=d[k]<=limit:raise ValueError('original numerical constraint differs')
    next_col+=2
if next_col!=n or primary!=len(s['budgets']) or status_counts!=complete['status_counts']:
    raise ValueError('full collection or primary closure incomplete')
print(json.dumps(dict(state='DETERMINISTIC_PILOT_PERSISTED_DAILY_AND_OWNERS_VERIFIED',case=case,node=node,
    task_id=task,days=days,ledger_rows=len(ledger),daily_columns=n,status_counts=status_counts,primary_coordinates=primary,
    valid_counts=[int(sum(v)) for v in counts],prediction_recomputed=False,future_read=False,random_scoring=False,
    inference=False),sort_keys=True))
'''


def write(case, label, result):
    with (LOCAL/'logs'/(NAME+'.'+case+'.'+label+'.json')).open('x',encoding='utf-8') as f:
        json.dump(result,f,sort_keys=True,allow_nan=False);f.write('\n')


def verify(case):
    if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical cwd required')
    review=pilot.read(REVIEW)
    if (review.get('independent'),review.get('verifier'))!=('PASS_PERSISTED_PILOT_VALIDATION_ONLY',
            'scripts/revision/'+Path(__file__).name):
        raise RuntimeError('verifier independent review required')
    base=str(pilot.BASE.relative_to(LOCAL))+'.'+case
    receipt=pilot.read(base+'.receipt.json');first=pilot.read(base+'.first_copy.json')
    summary=pilot.read(first['original']);task,node=receipt['task_id'],receipt['node']
    if (first.get('case'),first.get('task_id'),first.get('node'),first.get('original_exit_code'),
            first.get('original_exit_token_matches'),first.get('first_copy_bytes_compared'))!=(case,task,node,0,True,True):
        raise ValueError('original first-copy identity not established')
    if receipt['output']!=w.specification(case)['output']:raise ValueError('pilot path differs')
    write(case,'intent',dict(task_id=task,node=node,scope='persisted pilot losses and original mask only'))
    payload=base64.b64encode(REMOTE.encode()).decode()
    cmd=shlex.join(['env',*[k+'='+v for k,v in ENV.items()],w.PYTHON.as_posix(),'-B','-c',
        'import base64;exec(compile(base64.b64decode('+repr(payload)+'),"<pilot-verifier>","exec"))',
        case,node,task,(w.SNAPSHOT/(w.NAME+'.py')).as_posix(),receipt['output'],json.dumps(summary,separators=(',',':'))])
    with pilot.access.KeyObservationSession(pilot.protocol.keys()) as s:
        r=s.node(node,cmd,timeout=45)
        write(case,'result',dict(gateway=s.selected_gateway,returncode=r.returncode,stdout=r.stdout,stderr=r.stderr))
    if r.returncode or r.stderr or len(r.stdout.encode())>8192:raise RuntimeError('selected verifier request incomplete; do not replay')
    out=json.loads(r.stdout)
    if (out.get('state'),out.get('case'),out.get('task_id'),out.get('node'))!=(
            'DETERMINISTIC_PILOT_PERSISTED_DAILY_AND_OWNERS_VERIFIED',case,task,node):
        raise RuntimeError('persisted verification identity differs')
    write(case,'verified',out);return out


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--case',choices=w.CASES,required=True)
    try:
        out=verify(p.parse_args().case);code=0
    except Exception as ex:
        out=dict(state='HOLD_NO_EXTRA_REQUEST_OR_REPLAY',error=str(ex));code=2
    finally:
        for name in pilot.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    print(json.dumps(out,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
