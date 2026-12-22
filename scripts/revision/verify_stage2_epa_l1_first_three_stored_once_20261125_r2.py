"""One short read-only stored-artifact check for EPA t38238/t38239/t38240."""
import argparse
import inspect
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage2_epa_l1_fault_blocks_once_20261125_r1 as original

LOCAL, access, protocol = original.LOCAL, original.access, original.protocol
NAME = 'stage2_epa_l1_first_three_stored_verification_20261125_r2'
BASE = LOCAL / 'logs' / NAME
SCRIPT = 'scripts/revision/' + Path(__file__).name
REVIEW = 'logs/' + NAME + '_independent_review.json'
TARGETS = (('base', 't38238', 'node003'), ('random01_11', 't38239', 'node002'), ('random12_22', 't38240', 'node001'))


def verify_stored(spec):
    """Inspect original saved summaries and arrays; no model or raw observations."""
    import json
    import math
    from pathlib import Path
    import time
    import numpy as np
    started = time.monotonic()
    json_bytes = array_bytes = 0
    max_sum_abs = max_sum_rel = 0.
    views = ('all_network', 'fixed_sentinel')
    methods = ('sample_lmmse', 'tikhonov')
    budgets = (2, 4, 8, 11, 15, 23, 32, 38, 47, 53, 63)

    def require(ok, text):
        if not ok:
            raise ValueError(text)

    def read_json(path, limit):
        nonlocal json_bytes
        path = Path(path)
        size = path.stat().st_size
        require(0 < size <= limit, 'stored JSON size differs: ' + path.name)
        json_bytes += size
        return json.loads(path.read_text(encoding='utf-8'))

    def array(directory, name, declaration, shape, dtype):
        nonlocal array_bytes
        path = Path(directory) / (name + '.npy')
        require(declaration == dict(shape=list(shape), dtype=dtype), 'array declaration differs: ' + name)
        size = path.stat().st_size
        require(0 < size <= math.prod(shape)*8 + 65536, 'stored NPY size differs: ' + name)
        value = np.load(path, mmap_mode='r', allow_pickle=False)
        require(value.shape == shape and str(value.dtype) == dtype, 'stored NPY shape/dtype differs: ' + name)
        array_bytes += size
        return value

    def rounded(actual, expected, label):
        nonlocal max_sum_abs, max_sum_rel
        require(math.isfinite(float(actual)) and math.isfinite(float(expected)), 'nonfinite ' + label)
        difference = abs(float(actual)-float(expected))
        max_sum_abs = max(max_sum_abs, difference)
        max_sum_rel = max(max_sum_rel, difference/max(1., abs(float(expected))))
        require(math.isclose(float(actual), float(expected), rel_tol=1e-12, abs_tol=1e-8), 'stored aggregation differs: ' + label)

    plan = read_json(Path(spec['plan'])/'owner_plan.json', 16777216)
    plan_complete = read_json(Path(spec['plan'])/'complete.json', 32768)
    require(plan_complete['scheduler_task_id'] == 't38233' and plan_complete['nominal_fault_coordinates'] == 8800
        and plan_complete['validation_payload_read'] is False and plan['future_read'] is False, 'original plan identity differs')
    normal = read_json(Path(spec['normal'])/'complete.json', 32768)
    require(normal['scheduler_task_id'] == 't30919' and normal['future_read'] is False, 'original normal identity differs')
    normal_arrays = {name: array(spec['normal'], name, normal['artifacts'][name+'.npy'],
        (365,) if name == 'day_start_us' else (365,88), 'int64' if name != 'model_sse' else 'float64')
        for name in ('model_sse', 'valid_count', 'day_start_us')}
    calendar = np.arange(1640995200000000, 1672531200000000, 86400000000, dtype=np.int64)
    require(np.array_equal(normal_arrays['day_start_us'], calendar), 'normal validation calendar differs')
    normal_columns = {}
    for row in normal['ledger_rows']:
        if row[0] == 'L1__full_training' and row[1] in methods and row[2] in budgets and row[3] in views:
            key = (row[2], row[1], row[3])
            require(key not in normal_columns and row[4] == 'available' and type(row[5]) is int, 'normal L1 coordinate differs')
            normal_columns[key] = row[5]
    require(set(normal_columns) == {(k,m,v) for k in budgets for m in methods for v in views}, 'normal L1 coordinates incomplete')
    require(len(set(normal_columns.values())) == 44, 'normal L1 column reuse differs')
    checked_keys, checked_identities, referenced_identities, reports = set(), set(), {}, []
    for target in spec['targets']:
        block, directory = target['block'], Path(target['output'])
        complete = read_json(directory/'complete.json', 32768)
        require(all(complete.get(k) == v for k,v in target['expected'].items()), 'original block summary identity differs')
        manifest = read_json(directory/'block_manifest.json', 8388608)
        columns = read_json(directory/'columns.json', 4194304)
        records = read_json(directory/'owner_records.json', 8388608)
        part = plan['blocks'][block]
        owners = [plan['owners'][key] for key in part['owner_keys']]
        ledger = [row for row in plan['ledger'] if row['block'] == block]
        external = {row['owner_key']: plan['owners'][row['owner_key']] for row in ledger
            if plan['owners'][row['owner_key']]['owner_block'] != block}
        require(manifest['block'] == block and manifest['owner_plan_task'] == 't38233' and manifest['future_read'] is False
            and manifest['owners'] == owners and manifest['nominal_ledger'] == ledger
            and manifest['external_owner_references'] == external, 'stored owner/nominal/external manifest differs')
        require(len(ledger) == part['nominal_coordinates'] == complete['nominal_fault_coordinates']
            and len(owners) == part['new_owner_coordinates'] == complete['computed_owner_coordinates']
            and len(columns) == 2*len(owners) == complete['daily_columns']
            and [r['owner_key'] for r in records] == part['owner_keys'], 'stored coordinate coverage differs')
        own_keys = set(part['owner_keys'])
        require(len(own_keys) == len(owners) and not own_keys.intersection(checked_keys), 'duplicate direct owner across blocks')
        checked_keys.update(own_keys)
        for owner in owners:
            identity = (owner['case'], owner['original_budget'], owner['method'], tuple(sorted(owner['failed_physical_ids'])))
            require(identity not in checked_identities and owner['owner_block'] == block
                and owner['source_directory'] == str(directory), 'direct owner duplicated or misassigned')
            checked_identities.add(identity)
        for row in ledger:
            owner = plan['owners'][row['owner_key']]
            identity = (owner['case'], owner['original_budget'], owner['method'], tuple(sorted(owner['failed_physical_ids'])))
            require(identity not in referenced_identities or referenced_identities[identity] == row['owner_key'],
                'one exact failed set has multiple referenced direct owners')
            referenced_identities[identity] = row['owner_key']
            require((owner['case'],owner['original_budget'],owner['method']) == (row['case'],row['original_budget'],row['method'])
                and row['weight_numerator'] == 1 and row['weight_denominator'] == (99 if row['family']=='random' else 1),
                'nominal reuse or random weight differs')
        within = sum(r['owner_key'] != r['coordinate_key'] and r['owner_key'] in own_keys for r in ledger)
        external_count = sum(plan['owners'][r['owner_key']]['owner_block'] != block for r in ledger)
        require(complete['within_block_alias_coordinates'] == within and complete['external_alias_coordinates'] == external_count
            and len(ledger) == len(owners)+within+external_count
            and complete['referenced_owner_blocks'] == part['referenced_owner_blocks']
            and complete['original_random_weights_preserved'] is True, 'stored alias counts differ')
        arrays = {name:array(directory,name,complete['artifacts'][name+'.npy'],
            (365,) if name=='day_start_us' else (365,len(columns)),
            'int64' if name in ('day_start_us','valid_count') else 'float64') for name in
            ('model_sse','matched_reference_sse','valid_count','fault_minus_normal_sse','day_start_us')}
        require(np.array_equal(arrays['day_start_us'], calendar), 'block calendar differs')
        for name in ('model_sse','matched_reference_sse'):
            require(np.isfinite(arrays[name]).all() and (arrays[name]>=0).all(), 'nonfinite/negative stored SSE')
        require((arrays['valid_count']>=0).all() and np.isfinite(arrays['fault_minus_normal_sse']).all(), 'stored count or difference differs')
        for index,(owner,record) in enumerate(zip(owners,records)):
            require(record['original_budget']==owner['original_budget'] and record['method']==owner['method']
                and record['failed_count']==len(owner['failed_rows']) and record['daily_columns']==[2*index,2*index+1],
                'stored owner record mapping differs')
            for j,view in enumerate(views):
                column = 2*index+j
                normal_column = normal_columns[(owner['original_budget'],owner['method'],view)]
                require(columns[column] == dict(column=column, owner_key=owner['owner_key'], case='L1__full_training',
                    original_budget=owner['original_budget'], method=owner['method'],view=view,normal_daily_column=normal_column),
                    'stored daily column mapping differs')
                count = arrays['valid_count'][:,column]
                require(np.array_equal(count,normal_arrays['valid_count'][:,normal_column]), 'daily valid count differs from original normal')
                require(np.array_equal(arrays['fault_minus_normal_sse'][:,column],
                    arrays['model_sse'][:,column]-normal_arrays['model_sse'][:,normal_column]), 'stored fault-normal difference differs')
                total = record['totals'][view]
                n = int(count.sum())
                require(n==total['valid_count'] and n>0 and total['prediction_coverage']==1., 'stored total count/coverage differs')
                sums = {name:float(arrays[name][:,column].sum()) for name in ('model_sse','matched_reference_sse')}
                for name,value in sums.items():rounded(value,total[name],name)
                rounded(math.sqrt(sums['model_sse']/n),total['rmse_original'],'RMSE')
                rounded((sums['matched_reference_sse']-sums['model_sse'])/n,total['matched_gain_MSE'],'matched gain')
        compact = []
        for budget in budgets:
            for method in methods:
                rows=[r for r in records if (r['original_budget'],r['method'])==(budget,method)]
                if not rows:continue
                per_view={v:dict(valid_count_values=sorted({r['totals'][v]['valid_count'] for r in rows}),
                    minimum_model_rmse=min(r['totals'][v]['rmse_original'] for r in rows),
                    maximum_model_rmse=max(r['totals'][v]['rmse_original'] for r in rows)) for v in views}
                numeric={}
                for key in ('maximum_normalized_backward_error','maximum_conservative_forward_error_bound','maximum_solve_backward_error'):
                    values=[r['diagnostics'][key] for r in rows if key in r['diagnostics']]
                    if values:numeric[key]=max(values)
                compact.append(dict(original_budget=budget,method=method,computed_owners=len(rows),views=per_view,numerical_maxima=numeric))
        require(compact==complete['by_budget_method'], 'stored by-budget summary differs from owner records')
        reports.append(dict(block=block,task_id=target['task_id'],owners=len(owners),nominal=len(ledger),daily_columns=len(columns),
            within_aliases=within,external_aliases=external_count,by_budget_method_rows=len(compact),
            original_total_valid_counts={v:sorted({r['totals'][v]['valid_count'] for r in records}) for v in views}))
        require(time.monotonic()-started<30, 'short stored-artifact check exceeded30 seconds; do not extend or replay')
    return dict(state='PASS_THREE_ORIGINAL_L1_BLOCK_STORED_ARTIFACTS_ONLY',blocks=reports,
        checked_direct_owners=len(checked_keys),checked_nominal_coordinates=sum(r['nominal'] for r in reports),
        checked_daily_columns=sum(r['daily_columns'] for r in reports),json_bytes_read=json_bytes,npy_bytes_mapped=array_bytes,
        aggregation_roundoff=dict(relative_tolerance=1e-12,absolute_tolerance=1e-8,max_absolute_difference=max_sum_abs,
            max_relative_difference=max_sum_rel),elapsed_seconds=time.monotonic()-started,
        stored_daily_counts_exact=True,stored_fault_minus_normal_exact=True,original_random_weights_preserved=True,
        prediction_or_training_recomputed=False,old_pilot_arrays_read=False,L2_columns_scored=False,
        raw_truth_or_predictions_read=False,future_read=False,full_panel_assembled=False)


REMOTE = '''import json,os,signal,socket,sys,time
import numpy as np
node=sys.argv[1];spec=json.loads(sys.argv[2])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('original node/account differs')
if sys.version.split()[0]!='3.10.14' or np.__version__!='2.1.3':raise RuntimeError('original numerical runtime differs')
if any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')):raise RuntimeError('one-thread check required')
def expired(signum,frame):raise TimeoutError('short original-artifact check exceeded35 seconds; no replay')
signal.signal(signal.SIGALRM,expired);signal.alarm(35)
''' + inspect.getsource(verify_stored) + '''
result=verify_stored(spec);result.update(node=node,uid=1004,gid=1008)
signal.alarm(0)
body=json.dumps(result,sort_keys=True,allow_nan=False)
if len(body.encode())>32768:raise RuntimeError('small report bound exceeded')
print(body)
'''


def bindings():
    result=[]
    fields=('schema','state','scheduler_task_id','node','case','block','computed_owner_coordinates','daily_columns',
        'nominal_fault_coordinates','within_block_alias_coordinates','external_alias_coordinates','referenced_owner_blocks',
        'original_random_weights_preserved','artifacts','by_budget_method','future_read')
    for block,task,node in TARGETS:
        receipt=original.read('logs/stage2_epa_l1_fault_blocks_20261125_r1.dispatch.'+block+'.receipt.json')
        copied=original.read('logs/stage2_epa_l1_fault_blocks_20261125_r1.dispatch.'+block+'.first_copy.json')
        path='logs/stage2_epa_l1_fault_blocks_20261125_r1_originals/'+block+'/complete.json'
        complete=original.read(path)
        expected=original.worker.specification(block)
        if ((receipt['task_id'],receipt['node'],receipt['output'],copied['original'],copied['original_exit_code'],copied['original_exit_token_matches'])
                != (task,node,expected['output'],path,0,True)
                or complete['scheduler_task_id']!=task or complete['node']!=node
                or any(complete.get(k)!=v for k,v in expected['expected_complete'].items())):
            raise RuntimeError('fixed three original receipts/first summaries differ')
        result.append(dict(block=block,task_id=task,output=receipt['output'],expected={k:complete[k] for k in fields}))
    root=original.worker.ROOT
    return dict(plan=original.worker.PLAN.as_posix(),normal=(root/'data/stage2_epa_88101_validation_daily_statistics_20261110_r2/two_cases').as_posix(),targets=result)


def save(suffix,value):
    with Path(str(BASE)+'.'+suffix+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--node',choices=original.worker.NODES,required=True)
    parser.add_argument('--execute',action='store_true')
    args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        review=original.read(REVIEW)
        if (review.get('independent'),review.get('reviewed_consumer'))!=('PASS',SCRIPT):raise RuntimeError('new focused independent review required')
        spec=bindings()
        command=access.transport.python_command(REMOTE,args.node,json.dumps(spec,separators=(',',':')),environment=original.ENV)
        command='timeout 40s '+command
        if len(command.encode())>65536:raise RuntimeError('fixed one-request wire exceeds64KiB')
        if not args.execute:
            report=dict(state='PREPARED_READ_ONLY_NOT_EXECUTED',targets=[r['task_id'] for r in spec['targets']],command_bytes=len(command.encode()))
        else:
            save('intent',dict(state='CONSUMED_BEFORE_ONE_ORIGINAL_STORED_ARTIFACT_REQUEST',node=args.node,
                tasks=[r['task_id'] for r in spec['targets']],command_bytes=len(command.encode()),remote_writes=False))
            with access.KeyObservationSession(protocol.keys()) as session:
                reply=session.node(args.node,command,timeout=45)
                save('result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode())>32768:
                raise RuntimeError('selected stored-artifact request failed/uncertain; no later request, extension or replay')
            report=json.loads(reply.stdout)
            if (report.get('state'),report.get('node'),report.get('uid'),report.get('gid')) != (
                    'PASS_THREE_ORIGINAL_L1_BLOCK_STORED_ARTIFACTS_ONLY',args.node,1004,1008):
                raise RuntimeError('new stored-artifact verification identity differs')
            save('verified',report)
        code=0
    except Exception as exc:
        report=dict(state='HOLD_NO_FURTHER_REMOTE_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())

