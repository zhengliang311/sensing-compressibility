"""Verify one remaining L2 batch using its original variable-size ownership scope."""
import argparse
import inspect
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage2_epa_l2_fault_remaining_once_20261127_r1 as original

LOCAL,access,protocol=original.LOCAL,original.access,original.protocol
NAME='stage2_epa_l2_fault_remaining_stored_verification_20261127_r1'
BASE=LOCAL/'logs'/NAME
SCRIPT='scripts/revision/'+Path(__file__).name
REVIEW='logs/'+NAME+'_independent_review.json'


def verify_stored(spec):
    """Unchanged saved-SSE/count arithmetic with actual remaining-plan counts."""
    import json
    import math
    from pathlib import Path
    import time
    import numpy as np
    started=time.monotonic();max_abs=max_rel=0.
    case='L2__full_training';views=('all_network','fixed_sentinel');methods=('sample_lmmse','tikhonov')
    budgets=(6,16,31,47,62,94,136,156,204,218,272)
    retired={'k0006_p000','k0031_p000','k0272_p000'}
    frozen_lambdas={6:1.,16:10.,31:10.,**{k:.0001 for k in budgets[3:]}}

    def require(value,message):
        if not value:raise ValueError(message)

    def read_json(path,limit):
        path=Path(path);require(0<path.stat().st_size<=limit,'stored JSON size differs: '+path.name)
        return json.loads(path.read_text(encoding='utf-8'))

    def array(directory,name,declaration,shape,dtype):
        path=Path(directory)/(name+'.npy')
        require(declaration==dict(shape=list(shape),dtype=dtype),'array declaration differs: '+name)
        require(0<path.stat().st_size<=math.prod(shape)*8+65536,'array file size differs: '+name)
        value=np.load(path,mmap_mode='r',allow_pickle=False)
        require(value.shape==shape and str(value.dtype)==dtype,'array shape/dtype differs: '+name)
        return value

    def rounded(actual,expected,label):
        nonlocal max_abs,max_rel
        require(math.isfinite(float(actual)) and math.isfinite(float(expected)),'nonfinite '+label)
        difference=abs(float(actual)-float(expected));max_abs=max(max_abs,difference)
        max_rel=max(max_rel,difference/max(1.,abs(float(expected))))
        require(math.isclose(float(actual),float(expected),rel_tol=1e-12,abs_tol=1e-8),'stored aggregation differs: '+label)

    batch=spec['batch'];require(batch not in retired,'accepted first batch is retired')
    budget=spec['expected']['original_budget'];owner_count=spec['expected']['computed_owner_coordinates']
    require(budget in budgets and type(owner_count) is int and 0<owner_count<=32,'remaining batch scope differs')
    lam=frozen_lambdas[budget];column_count=2*owner_count;directory=Path(spec['output'])
    complete=read_json(directory/'complete.json',32768)
    require(complete==spec['expected'],'original batch summary differs from first copy')
    require((complete['batch'],complete['case'],complete['original_budget'],complete['selected_lambda'],complete['owner_plan_task'])==
        (batch,case,budget,lam,'t39085'),'original batch case/budget/lambda differs')
    plan=read_json(Path(spec['plan'])/'owner_plan.json',16777216)
    plan_complete=read_json(Path(spec['plan'])/'complete.json',32768)
    require((plan_complete['scheduler_task_id'],plan_complete['case'],plan_complete['nominal_fault_coordinates'],
        plan_complete['validation_payload_read'],plan_complete['all_random_weights_preserved'])==('t39085',case,8800,False,True)
        and (plan['case'],plan['all_random_replicates_retained'],plan['future_read'])==(case,99,False),'original L2 plan differs')
    lambdas={r['budget']:r['selected_lambda'] for r in plan_complete['original_lambda_by_budget']}
    require(lambdas==frozen_lambdas and plan['original_lambda_by_budget']==plan_complete['original_lambda_by_budget'],
        'accepted plan calibration binding differs')
    require({r[0]:r[1:] for r in plan_complete['batch_rows']}[batch]==[budget,owner_count],'original variable owner count differs')
    part=plan['batches'][batch];keys=part['owner_keys'];keyset=set(keys)
    require((part['original_budget'],part['new_owner_coordinates'],part['output'],len(keys),len(keyset))==
        (budget,owner_count,str(directory),owner_count,owner_count),'original variable owner output differs')
    owners=[plan['owners'][key] for key in keys];ledger=[r for r in plan['ledger'] if r['owner_key'] in keyset]
    identities=set();ids=plan['physical_ids'];prefix=set(plan['complete_training_ranking'][:budget])
    for key,owner in zip(keys,owners):
        require((owner['owner_key'],owner['case'],owner['original_budget'],owner['owner_batch'],owner['source_directory'])==
            (key,case,budget,batch,str(directory)) and owner['method'] in methods and owner['daily_columns'] is None,'direct owner scope differs')
        failed=owner['failed_rows'];physical=owner['failed_physical_ids']
        require(len(failed)==len(set(failed)) and set(failed).issubset(prefix) and sorted(ids[r] for r in failed)==physical,
            'failed rows versus original physical IDs differ')
        identity=(case,budget,owner['method'],tuple(physical));require(identity not in identities,'duplicate direct physical owner');identities.add(identity)
    require({r['owner_key'] for r in ledger}==keyset and len({r['coordinate_key'] for r in ledger})==len(ledger),
        'nominal references incomplete or duplicate')
    for row in ledger:
        owner=plan['owners'][row['owner_key']]
        require((row['case'],row['original_budget'],row['method'],row['owner_batch'])==(case,budget,owner['method'],batch)
            and row['family'] in ('random','leverage') and row['nominal_percent'] in (5,10,20,30)
            and (row['weight_numerator'],row['weight_denominator'])==(1,99 if row['family']=='random' else 1),
            'nominal direct-owner reuse or99-weight differs')
    aliases=sum(r['owner_key']!=r['coordinate_key'] for r in ledger)
    require(len(ledger)==owner_count+aliases and complete['nominal_references_to_batch']==len(ledger)
        and complete['aliased_nominal_references']==aliases,'nominal/alias totals differ')
    manifest=read_json(directory/'batch_manifest.json',8388608)
    require(manifest==dict(schema=complete['schema'],batch=batch,owner_plan_task='t39085',owners=owners,
        nominal_ledger=ledger,random_weight_denominator=99,leverage_separate=True,future_read=False),'stored batch manifest differs')
    columns=read_json(directory/'columns.json',65536);records=read_json(directory/'owner_records.json',8388608)
    require(len(columns)==complete['daily_columns']==column_count and len(records)==complete['computed_owner_coordinates']==owner_count
        and [r['owner_key'] for r in records]==keys,'stored owner/column coverage differs')
    normal=read_json(Path(spec['normal'])/'complete.json',32768)
    require(normal['scheduler_task_id']=='t30919' and normal['future_read'] is False,'original normal reference differs')
    normal_arrays={name:array(spec['normal'],name,normal['artifacts'][name+'.npy'],
        (365,) if name=='day_start_us' else (365,88),'float64' if name=='model_sse' else 'int64')
        for name in ('model_sse','valid_count','day_start_us')}
    normal_columns={}
    for row in normal['ledger_rows']:
        if row[0]==case and row[1] in methods and row[2] in budgets and row[3] in views:
            key=(row[2],row[1],row[3]);require(key not in normal_columns and row[4]=='available' and type(row[5]) is int,'normal coordinate differs')
            normal_columns[key]=row[5]
    require(set(normal_columns)=={(k,m,v) for k in budgets for m in methods for v in views}
        and len(set(normal_columns.values()))==44,'original L2 normal coordinate coverage differs')
    arrays={name:array(directory,name,complete['artifacts'][name+'.npy'],(365,) if name=='day_start_us' else (365,column_count),
        'int64' if name in ('valid_count','day_start_us') else 'float64')
        for name in ('model_sse','matched_reference_sse','valid_count','fault_minus_normal_sse','day_start_us')}
    calendar=np.arange(1640995200000000,1672531200000000,86400000000,dtype=np.int64)
    require(np.array_equal(arrays['day_start_us'],calendar) and np.array_equal(normal_arrays['day_start_us'],calendar),'original2022 calendar differs')
    for name in ('model_sse','matched_reference_sse','valid_count'):
        require(np.isfinite(arrays[name]).all() and (arrays[name]>=0).all(),'nonfinite or negative stored '+name)
    require(np.isfinite(arrays['fault_minus_normal_sse']).all(),'nonfinite fault-normal differences')
    for name in ('model_sse','matched_reference_sse'):
        require((arrays[name][arrays['valid_count']==0]==0).all(),'stored loss on zero-count day')
    for index,(owner,record) in enumerate(zip(owners,records)):
        require((record['original_budget'],record['method'],record['failed_count'],record['daily_columns'])==
            (budget,owner['method'],len(owner['failed_rows']),[2*index,2*index+1]),'owner record mapping differs')
        limits={'maximum_solve_backward_error':1e-9} if owner['method']=='tikhonov' else {
            'maximum_normalized_backward_error':1e-10,'maximum_conservative_forward_error_bound':1e-4}
        require(all(math.isfinite(record['diagnostics'][k]) and 0<=record['diagnostics'][k]<=limit for k,limit in limits.items()),
            'original numerical quality limit exceeded')
        if owner['method']=='tikhonov':require(record['diagnostics']['lambda']==lam,'owner nominal-budget lambda differs')
        for j,(view,total_count) in enumerate(zip(views,(2561885,328882))):
            column=2*index+j;normal_column=normal_columns[(budget,owner['method'],view)]
            require(columns[column]==dict(column=column,owner_key=owner['owner_key'],case=case,original_budget=budget,
                method=owner['method'],view=view,normal_daily_column=normal_column),'stored L2 daily column ownership differs')
            count=arrays['valid_count'][:,column]
            require(np.array_equal(count,normal_arrays['valid_count'][:,normal_column]),'daily truth counts differ from original normal')
            require(np.array_equal(arrays['fault_minus_normal_sse'][:,column],arrays['model_sse'][:,column]-normal_arrays['model_sse'][:,normal_column]),
                'stored fault-normal differences differ')
            total=record['totals'][view];n=int(count.sum())
            require(n==total_count==total['valid_count'] and total['prediction_coverage']==1.,'original annual truth count/coverage differs')
            sums={name:float(arrays[name][:,column].sum()) for name in ('model_sse','matched_reference_sse')}
            for name,value in sums.items():rounded(value,total[name],name)
            rounded(math.sqrt(sums['model_sse']/n),total['rmse_original'],'RMSE')
            rounded((sums['matched_reference_sse']-sums['model_sse'])/n,total['matched_gain_MSE'],'matched gain')
    compact=[]
    for method in methods:
        rows=[r for r in records if r['method']==method]
        if not rows:continue
        limits=('maximum_solve_backward_error',) if method=='tikhonov' else (
            'maximum_normalized_backward_error','maximum_conservative_forward_error_bound')
        compact.append(dict(method=method,computed_owners=len(rows),numerical_maxima={k:max(r['diagnostics'][k] for r in rows) for k in limits},
            views={v:dict(valid_count_values=sorted({r['totals'][v]['valid_count'] for r in rows}),
                minimum_model_rmse=min(r['totals'][v]['rmse_original'] for r in rows),maximum_model_rmse=max(r['totals'][v]['rmse_original'] for r in rows),
                positive_matched_gain=sum(r['totals'][v]['matched_gain_MSE']>0 for r in rows),
                negative_matched_gain=sum(r['totals'][v]['matched_gain_MSE']<0 for r in rows)) for v in views}))
    require(compact==complete['by_method'],'stored compact method summary differs')
    require(time.monotonic()-started<30,'short stored check exceeded30 seconds; no extension/replay')
    return dict(state='PASS_ORIGINAL_L2_BATCH_STORED_STATISTICS_ONLY',batch=batch,task_id=complete['scheduler_task_id'],
        original_budget=budget,selected_lambda=lam,owner_plan_task='t39085',checked_direct_owners=owner_count,checked_daily_columns=column_count,
        checked_nominal_references=len(ledger),checked_alias_references=aliases,original_random_weight_denominator=99,
        leverage_kept_separate=True,calendar_days=365,original_total_valid_counts=dict(zip(views,(2561885,328882))),
        stored_daily_counts_exact=True,stored_fault_minus_normal_exact=True,original_column_ownership_equal=True,
        aggregation_roundoff=dict(relative_tolerance=1e-12,absolute_tolerance=1e-8,max_absolute_difference=max_abs,max_relative_difference=max_rel),
        elapsed_seconds=time.monotonic()-started,original_exits_reread=False,pilot_or_peer_results_read=False,
        prediction_or_training_recomputed=False,raw_truth_or_predictions_read=False,future_read=False,full_panel_assembled=False)


REMOTE='''import json,os,signal,socket,sys
import numpy as np
node=sys.argv[1];spec=json.loads(sys.argv[2])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('original node/account differs')
if sys.version.split()[0]!='3.10.14' or np.__version__!='2.1.3':raise RuntimeError('original runtime differs')
if any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')):raise RuntimeError('one-thread check required')
def expired(signum,frame):raise TimeoutError('short stored check exceeded35 seconds; no replay')
signal.signal(signal.SIGALRM,expired);signal.alarm(35)
'''+inspect.getsource(verify_stored)+'''
report=verify_stored(spec);report.update(node=node,uid=1004,gid=1008)
signal.alarm(0)
body=json.dumps(report,sort_keys=True,allow_nan=False)
if len(body.encode())>32768:raise RuntimeError('small report bound exceeded')
print(body)
'''


def bindings(batch,read_record=None):
    read_record=original.read if read_record is None else read_record
    original.worker.specification(batch)
    plan=original.require_plan(read_record)
    receipt=read_record(Path(f'{original.BASE}.{batch}.receipt.json').relative_to(LOCAL))
    copied=read_record(Path(f'{original.BASE}.{batch}.first_copy.json').relative_to(LOCAL))
    path=(original.DESTINATIONS/batch/'complete.json').relative_to(LOCAL).as_posix();complete=read_record(path)
    task,node=receipt['task_id'],receipt['node'];item=original.descriptor(batch,node,plan)
    if (receipt!=dict(item,state=original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
        or (copied.get('task_id'),copied.get('node'),copied.get('batch'),copied.get('original'),copied.get('original_exit_code'),
            copied.get('original_exit_token_matches'),copied.get('first_copy_bytes_compared'))!=(task,node,batch,path,0,True,True)
        or any(complete.get(k)!=v for k,v in original.expected_complete(batch,task,node,plan).items())):
        raise RuntimeError('original batch receipt/first copy/complete identity differs')
    return dict(batch=batch,node=node,output=receipt['output'],expected=complete,plan=original.worker.PLAN.as_posix(),
        normal=(original.worker.ROOT/'data/stage2_epa_88101_validation_daily_statistics_20261110_r2/two_cases').as_posix())


def save(batch,suffix,value):
    with Path(f'{BASE}.{batch}.{suffix}.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def command_for(spec):
    command='timeout 40s '+access.transport.python_command(REMOTE,spec['node'],json.dumps(spec,separators=(',',':')),environment=original.ENV)
    if len(command.encode())>65536:raise RuntimeError('fixed stored-check wire exceeds64KiB')
    return command


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--batch',choices=original.worker.BATCHES,required=True)
    parser.add_argument('--execute',action='store_true');args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        review=original.read(REVIEW)
        if (review.get('independent'),review.get('reviewed_consumer'))!=('PASS',SCRIPT):raise RuntimeError('new stored-scope independent review required')
        spec=bindings(args.batch);command=command_for(spec)
        if not args.execute:report=dict(state='PREPARED_READ_ONLY_NOT_EXECUTED',batch=args.batch,command_bytes=len(command.encode()))
        else:
            save(args.batch,'intent',dict(state='CONSUMED_BEFORE_ONE_ORIGINAL_BATCH_STORED_REQUEST',batch=args.batch,
                task_id=spec['expected']['scheduler_task_id'],node=spec['node'],command_bytes=len(command.encode()),remote_writes=False))
            with access.KeyObservationSession(protocol.keys()) as session:
                reply=session.node(spec['node'],command,timeout=45)
                save(args.batch,'result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode())>32768:raise RuntimeError('selected request failed/uncertain; no later request/replay')
            report=json.loads(reply.stdout)
            if (report.get('state'),report.get('batch'),report.get('task_id'),report.get('node'),report.get('uid'),report.get('gid'),
                report.get('checked_direct_owners'),report.get('checked_daily_columns'))!=(
                'PASS_ORIGINAL_L2_BATCH_STORED_STATISTICS_ONLY',args.batch,spec['expected']['scheduler_task_id'],spec['node'],1004,1008,spec['expected']['computed_owner_coordinates'],spec['expected']['daily_columns']):
                raise RuntimeError('stored batch result identity differs')
            save(args.batch,'verified',report)
        code=0
    except Exception as exc:report=dict(state='HOLD_NO_FURTHER_REMOTE_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
