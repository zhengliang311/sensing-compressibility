"""One read-only stored-daily check of the eleven new EEA budgets; excludes k3."""
import argparse
import inspect
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage2_eea_remaining_validation_once_20261127_r1 as original

LOCAL, access, protocol = original.LOCAL, original.access, original.protocol
NAME = 'stage2_eea_remaining_stored_verification_20261127_r1'
BASE = LOCAL / 'logs' / NAME
SCRIPT = 'scripts/revision/' + Path(__file__).name
REVIEW = 'logs/' + NAME + '_independent_review.json'
NODE = 'node002'


def verify_stored(spec):
    """Same saved-array arithmetic as accepted k3, now fixed to the eleven new budgets."""
    import json
    import math
    from pathlib import Path
    import time
    import numpy as np
    started = time.monotonic()
    maximum_absolute = maximum_relative = 0.
    views = ('all_network', 'fixed_sentinel')
    budgets = (7, 15, 22, 29, 44, 52, 73, 77, 102, 103, 129)

    def require(ok, message):
        if not ok:raise ValueError(message)

    def read_json(path, bound):
        path = Path(path)
        require(0 < path.stat().st_size <= bound, 'small metadata size differs: '+path.name)
        return json.loads(path.read_text(encoding='utf-8'))

    def array(directory, name, declaration, shape, dtype):
        path = Path(directory)/(name+'.npy')
        require(declaration == dict(shape=list(shape), dtype=dtype), 'array declaration differs: '+name)
        require(0 < path.stat().st_size <= math.prod(shape)*8+512, 'array file size differs: '+name)
        a = np.load(path, mmap_mode='r', allow_pickle=False)
        require(a.shape == shape and str(a.dtype) == dtype, 'array shape/dtype differs: '+name)
        return a

    def rounded(actual, expected, label):
        nonlocal maximum_absolute, maximum_relative
        a, e = np.asarray(actual), np.asarray(expected)
        require(np.isfinite(a).all() and np.isfinite(e).all(), 'nonfinite '+label)
        difference = np.abs(a-e)
        maximum_absolute = max(maximum_absolute, float(np.max(difference)))
        maximum_relative = max(maximum_relative, float(np.max(difference/np.maximum(1., np.abs(e)))))
        require(np.allclose(a, e, rtol=1e-12, atol=1e-8), 'stored values differ: '+label)

    require(tuple(t['budget'] for t in spec['targets']) == budgets, 'all eleven new budgets required; k3 excluded')
    sample = read_json(Path(spec['sample'])/'complete.json', 32768)
    require(all(sample.get(k) == v for k,v in spec['sample_expected'].items()), 'original sample publication differs')
    ledger = read_json(Path(spec['sample'])/'ledger.json', 524288)
    columns = read_json(Path(spec['sample'])/'columns.json', 65536)
    require(len(columns) == 96, 'original sample column count differs')
    calendar = np.arange(1640995200000000, 1672531200000000, 86400000000, dtype=np.int64)
    sample_arrays = {}
    for name in ('day_start_us', 'model_sse', 'matched_reference_sse', 'valid_count'):
        dtype = 'int64' if name in ('day_start_us', 'valid_count') else 'float64'
        sample_arrays[name] = array(spec['sample'], name, sample['artifacts'][name+'.npy'],
            (365,) if name == 'day_start_us' else (365,96), dtype)
    require(np.array_equal(sample_arrays['day_start_us'], calendar), 'sample 2022 calendar differs')
    checked_columns, tasks, results = set(), set(), []
    for target in spec['targets']:
        budget = target['budget']
        report = read_json(Path(target['output'])/'complete.json', 32768)
        require(report == target['expected'] and report['budget'] == budget, 'new budget summary differs from first copy')
        task = report['scheduler_task_id']
        require(task not in tasks, 'one original task assigned to two budgets');tasks.add(task)
        key = 'eea_l0/multilayer_informed_primary/k%d' % budget
        rows = [r for r in ledger if r.get('coordinate_key') == key]
        require(len(rows) == 1, 'sample budget owner missing or duplicated')
        owner = rows[0]
        require((owner.get('case'), owner.get('budget'), owner.get('order_name'), owner.get('owner_key'), owner.get('status')) ==
            ('eea_l0', budget, 'multilayer_informed_primary', key, 'primary_saved_prediction'), 'sample budget ownership differs')
        require(len(owner.get('selected_rows', [])) == budget and len(set(owner['selected_rows'])) == budget,
                'sample fixed placement size differs')
        indices = [report['sample_daily_columns'][v] for v in views]
        require(len(set(indices)) == 2 and all(type(i) is int and 2 <= i < 96 for i in indices)
            and not checked_columns.intersection(indices), 'new budget sample column reuse differs; k3 excluded')
        require(owner.get('daily_columns') == report['sample_daily_columns'], 'sample owner columns differ')
        for view, column in zip(views, indices):
            require(columns[column] == dict(coordinate_key=key, view=view), 'sample case-budget-view column differs')
        checked_columns.update(indices)
        saved, new = {}, {}
        for name in ('day_start_us', 'model_sse', 'matched_reference_sse', 'valid_count'):
            dtype = 'int64' if name in ('day_start_us', 'valid_count') else 'float64'
            new[name] = array(target['output'], name, report['artifacts'][name+'.npy'], (365,) if name == 'day_start_us' else (365,2), dtype)
            saved[name] = sample_arrays[name] if name == 'day_start_us' else sample_arrays[name][:,indices].copy()
        require(np.array_equal(new['day_start_us'], calendar), 'new stored 2022 calendar differs')
        for source in (new, saved):
            for name in ('model_sse', 'matched_reference_sse', 'valid_count'):
                require(np.isfinite(source[name]).all() and np.all(source[name] >= 0), 'negative/nonfinite saved '+name)
            for name in ('model_sse', 'matched_reference_sse'):
                require(np.all(source[name][source['valid_count'] == 0] == 0), 'loss at a zero-count day')
        require(np.array_equal(new['valid_count'], saved['valid_count']), 'paired daily valid counts differ')
        rounded(new['matched_reference_sse'], saved['matched_reference_sse'], 'daily matched-information reference')
        paired = {}
        for j, (view, total_count) in enumerate(zip(views, (1259446,129892))):
            value = report['views'][view]
            count = int(new['valid_count'][:,j].sum())
            require(count == int(saved['valid_count'][:,j].sum()) == value['valid_count'] == total_count, 'annual count differs')
            tik = float(new['model_sse'][:,j].sum());sample_sse = float(saved['model_sse'][:,j].sum())
            ref = float(new['matched_reference_sse'][:,j].sum())
            for field, actual in (('tikhonov_sse',tik), ('sample_lmmse_sse',sample_sse), ('matched_reference_sse',ref),
                    ('tikhonov_mse',tik/count), ('sample_lmmse_mse',sample_sse/count), ('mse_sample_minus_tikhonov',(sample_sse-tik)/count)):
                rounded(actual, value[field], 'k%d/%s/%s' % (budget,view,field))
            paired[view] = dict(valid_count=count, tikhonov_mse=tik/count, sample_lmmse_mse=sample_sse/count,
                mse_sample_minus_tikhonov=(sample_sse-tik)/count, tikhonov_rmse=math.sqrt(tik/count), sample_lmmse_rmse=math.sqrt(sample_sse/count))
        results.append(dict(budget=budget, task_id=task, original_sample_columns=indices, views=paired))
        require(time.monotonic()-started < 30, 'short stored check exceeded30 seconds; no extension or replay')
    return dict(state='PASS_ELEVEN_NEW_EEA_STORED_DAILY_PAIRS_ONLY', budgets=list(budgets), targets=results,
        calendar_days=365, checked_new_daily_columns=22, original_sample_task='t30981',
        daily_counts_exact=True, same_information_reference_equal=True, original_column_ownership_equal=True,
        aggregation_roundoff=dict(relative_tolerance=1e-12, absolute_tolerance=1e-8,
            maximum_absolute_difference=maximum_absolute, maximum_relative_difference=maximum_relative),
        elapsed_seconds=time.monotonic()-started, k3_arrays_or_exit_read=False, original_exits_reread=False,
        prediction_or_training_recomputed=False, raw_truth_or_predictions_read=False,
        future_read=False, paired_inference_performed=False)


REMOTE = '''import json,os,signal,socket,sys
import numpy as np
node=sys.argv[1];spec=json.loads(sys.argv[2])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('node/account differs')
if sys.version.split()[0]!='3.10.14' or np.__version__!='2.1.3':raise RuntimeError('original numerical runtime differs')
if any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')):raise RuntimeError('one-thread check required')
def expired(signum,frame):raise TimeoutError('short stored check exceeded35 seconds; no replay')
signal.signal(signal.SIGALRM,expired);signal.alarm(35)
''' + inspect.getsource(verify_stored) + '''
result=verify_stored(spec);result.update(node=node,uid=1004,gid=1008)
signal.alarm(0)
body=json.dumps(result,sort_keys=True,allow_nan=False)
if len(body.encode())>32768:raise RuntimeError('small report bound exceeded')
print(body)
'''


def bindings(read_record=None):
    read_record = original.read if read_record is None else read_record
    targets = []
    for budget in original.BUDGETS:
        receipt = read_record(original.record_path(budget, 'receipt').relative_to(LOCAL))
        copied = read_record(original.record_path(budget, 'first_copy').relative_to(LOCAL))
        path = (original.destination(budget)/'complete.json').relative_to(LOCAL).as_posix()
        complete = read_record(path)
        task, node = receipt['task_id'], receipt['node']
        if (receipt != dict(original.descriptor(budget,node), state=original.SUBMITTED, task_id=task,
                result_sync=False, scientific_acceptance=False)
                or (copied.get('task_id'),copied.get('node'),copied.get('budget'),copied.get('original'),
                    copied.get('original_exit_code'),copied.get('original_exit_token_matches')) != (task,node,budget,path,0,True)
                or any(complete.get(k) != v for k,v in original.expected_complete(budget,task,node).items())):
            raise RuntimeError('original remaining-budget receipt/first summary identity differs')
        targets.append(dict(budget=budget, output=receipt['output'], expected=complete))
    sample_expected = dict(schema=original.worker.DAILY_NAME,
        state='EEA_WEBTRIS_MATCHED_PLACEMENT_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE', case='eea_l0', shard='deterministic',
        scheduler_task_id='t30981', node='node003', uid=1004, gid=1008, output=original.worker.SAMPLE.as_posix(),
        budgets=list(original.worker.BUDGETS), views=list(original.worker.VIEWS), calendar_days=365, daily_columns=96,
        primary_task='t30944', fit_task='t30920', partition_task='t30932', primary_prediction_recomputed=False, future_read=False)
    return dict(targets=targets, sample=original.worker.SAMPLE.as_posix(), sample_expected=sample_expected)


def save(suffix,value):
    with Path(str(BASE)+'.'+suffix+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def command_for(spec):
    command = 'timeout 40s '+access.transport.python_command(REMOTE,NODE,json.dumps(spec,separators=(',',':')),environment=original.ENV)
    if len(command.encode()) > 65536:raise RuntimeError('fixed one-request wire exceeds64KiB')
    return command


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__);parser.add_argument('--execute',action='store_true')
    args = parser.parse_args(argv);code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        review = original.read(REVIEW)
        if (review.get('independent'),review.get('reviewed_consumer')) != ('PASS',SCRIPT):raise RuntimeError('new independent stored-scope review required')
        spec = bindings();command = command_for(spec)
        if not args.execute:report = dict(state='PREPARED_READ_ONLY_NOT_EXECUTED',budgets=list(original.BUDGETS),command_bytes=len(command.encode()))
        else:
            save('intent',dict(state='CONSUMED_BEFORE_ONE_ELEVEN_BUDGET_STORED_REQUEST',node=NODE,
                targets=[dict(budget=t['budget'],task_id=t['expected']['scheduler_task_id']) for t in spec['targets']],
                command_bytes=len(command.encode()),remote_writes=False))
            with access.KeyObservationSession(protocol.keys()) as session:
                reply = session.node(NODE,command,timeout=45)
                save('result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:raise RuntimeError('selected request failed/uncertain; no later request or replay')
            report = json.loads(reply.stdout)
            if (report.get('state'),report.get('node'),report.get('uid'),report.get('gid'),report.get('budgets')) != (
                    'PASS_ELEVEN_NEW_EEA_STORED_DAILY_PAIRS_ONLY',NODE,1004,1008,list(original.BUDGETS)):
                raise RuntimeError('stored scope identity differs')
            if [(r.get('budget'),r.get('task_id')) for r in report.get('targets',[])] != [(r['budget'],r['expected']['scheduler_task_id']) for r in spec['targets']]:
                raise RuntimeError('stored report task/budget binding differs')
            save('verified',report)
        code = 0
    except Exception as exc:report = dict(state='HOLD_NO_FURTHER_REMOTE_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)
    print(json.dumps(report,sort_keys=True));return code


if __name__ == '__main__':raise SystemExit(main())
