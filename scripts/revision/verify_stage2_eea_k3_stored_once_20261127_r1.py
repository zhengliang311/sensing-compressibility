"""One fixed read-only check of t39083 saved daily losses; no model evaluation."""
import argparse
import inspect
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage2_eea_tikhonov_validation_20261126_r1 as original

LOCAL, access, protocol = original.LOCAL, original.access, original.protocol
NAME = 'stage2_eea_k3_stored_verification_20261127_r1'
BASE = LOCAL / 'logs' / NAME
SCRIPT = 'scripts/revision/' + Path(__file__).name
REVIEW = 'logs/' + NAME + '_independent_review.json'
TASK, NODE = 't39083', 'node002'


def verify_stored(spec):
    """Read new four arrays and the original sample's two referenced columns."""
    import json
    import math
    from pathlib import Path
    import time
    import numpy as np
    started = time.monotonic()
    maximum_absolute = maximum_relative = 0.
    views = ('all_network', 'fixed_sentinel')

    def require(ok, message):
        if not ok:
            raise ValueError(message)

    def read_json(path, bound):
        path = Path(path)
        require(0 < path.stat().st_size <= bound, 'small metadata size differs: ' + path.name)
        return json.loads(path.read_text(encoding='utf-8'))

    def array(directory, name, declaration, shape, dtype):
        path = Path(directory) / (name + '.npy')
        require(declaration == dict(shape=list(shape), dtype=dtype), 'array declaration differs: ' + name)
        require(0 < path.stat().st_size <= math.prod(shape) * 8 + 512, 'array file size differs: ' + name)
        a = np.load(path, mmap_mode='r', allow_pickle=False)
        require(a.shape == shape and str(a.dtype) == dtype, 'array shape/dtype differs: ' + name)
        return a

    def rounded(actual, expected, label):
        nonlocal maximum_absolute, maximum_relative
        a, e = np.asarray(actual), np.asarray(expected)
        require(np.isfinite(a).all() and np.isfinite(e).all(), 'nonfinite ' + label)
        difference = np.abs(a-e)
        maximum_absolute = max(maximum_absolute, float(np.max(difference)))
        maximum_relative = max(maximum_relative, float(np.max(difference / np.maximum(1., np.abs(e)))))
        require(np.allclose(a, e, rtol=1e-12, atol=1e-8), 'stored values differ: ' + label)

    report = read_json(Path(spec['output']) / 'complete.json', 32768)
    require(report == spec['expected'], 'original t39083 summary differs from first copy')
    sample = read_json(Path(spec['sample']) / 'complete.json', 32768)
    require(all(sample.get(k) == v for k, v in spec['sample_expected'].items()), 'original sample publication differs')
    columns = read_json(Path(spec['sample']) / 'columns.json', 65536)
    require(len(columns) == 96, 'original sample column count differs')
    indices = [report['sample_daily_columns'][v] for v in views]
    require(indices == [0, 1], 'fixed k3 sample columns differ')
    for view, column in zip(views, indices):
        require(columns[column] == dict(coordinate_key='eea_l0/multilayer_informed_primary/k3', view=view),
                'original sample column ownership differs')
    calendar = np.arange(1640995200000000, 1672531200000000, 86400000000, dtype=np.int64)
    saved = {}
    new = {}
    for name in ('day_start_us', 'model_sse', 'matched_reference_sse', 'valid_count'):
        dtype = 'int64' if name in ('day_start_us', 'valid_count') else 'float64'
        new_shape = (365,) if name == 'day_start_us' else (365, 2)
        old_shape = (365,) if name == 'day_start_us' else (365, 96)
        new[name] = array(spec['output'], name, report['artifacts'][name+'.npy'], new_shape, dtype)
        old = array(spec['sample'], name, sample['artifacts'][name+'.npy'], old_shape, dtype)
        # Only the fixed two referenced sample columns are inspected; no other budget is rescored.
        saved[name] = old if name == 'day_start_us' else old[:, indices].copy()
    require(np.array_equal(new['day_start_us'], calendar) and np.array_equal(saved['day_start_us'], calendar),
            'stored 2022 daily calendar differs')
    for source in (new, saved):
        for name in ('model_sse', 'matched_reference_sse', 'valid_count'):
            require(np.isfinite(source[name]).all() and np.all(source[name] >= 0), 'stored negative/nonfinite ' + name)
        for name in ('model_sse', 'matched_reference_sse'):
            require(np.all(source[name][source['valid_count'] == 0] == 0), 'nonzero loss at a zero-count day')
    require(np.array_equal(new['valid_count'], saved['valid_count']), 'stored paired daily valid counts differ')
    rounded(new['matched_reference_sse'], saved['matched_reference_sse'], 'same-information daily reference')
    results = {}
    for j, (view, total_count) in enumerate(zip(views, (1259446, 129892))):
        value = report['views'][view]
        n = int(new['valid_count'][:, j].sum())
        require(n == int(saved['valid_count'][:, j].sum()) == value['valid_count'] == total_count,
                'stored annual valid count differs')
        tik = float(new['model_sse'][:, j].sum())
        sample_sse = float(saved['model_sse'][:, j].sum())
        ref = float(new['matched_reference_sse'][:, j].sum())
        for key, actual in (('tikhonov_sse', tik), ('sample_lmmse_sse', sample_sse), ('matched_reference_sse', ref),
                            ('tikhonov_mse', tik/n), ('sample_lmmse_mse', sample_sse/n),
                            ('mse_sample_minus_tikhonov', (sample_sse-tik)/n)):
            rounded(actual, value[key], view + '/' + key)
        results[view] = dict(valid_count=n, tikhonov_mse=tik/n, sample_lmmse_mse=sample_sse/n,
                            mse_sample_minus_tikhonov=(sample_sse-tik)/n,
                            tikhonov_rmse=math.sqrt(tik/n), sample_lmmse_rmse=math.sqrt(sample_sse/n))
    require(time.monotonic()-started < 30, 'short stored check exceeded30 seconds; no extension or replay')
    return dict(state='PASS_T39083_FIXED_K3_STORED_DAILY_ARTIFACTS_ONLY', task_id='t39083', budget=3,
                calendar_days=365, checked_new_daily_columns=2, original_sample_task='t30981',
                original_sample_columns=indices, daily_counts_exact=True, same_information_reference_equal=True,
                original_column_ownership_equal=True, views=results,
                aggregation_roundoff=dict(relative_tolerance=1e-12, absolute_tolerance=1e-8,
                    maximum_absolute_difference=maximum_absolute, maximum_relative_difference=maximum_relative),
                elapsed_seconds=time.monotonic()-started, original_exit_reread=False,
                prediction_or_training_recomputed=False, raw_truth_or_predictions_read=False,
                other_budget_columns_inspected=False, future_read=False, paired_inference_performed=False)


REMOTE = '''import json,os,signal,socket,sys
import numpy as np
node=sys.argv[1];spec=json.loads(sys.argv[2])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('original node/account differs')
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


def bindings():
    prefix = 'logs/' + original.NAME + '.pilot.'
    receipt = original.read(prefix+'receipt.json')
    copied = original.read(prefix+'first_copy.json')
    path = 'logs/' + original.NAME + '_originals/k0003/complete.json'
    complete = original.read(path)
    expected = original.expected_complete(TASK, NODE)
    if (receipt != dict(original.descriptor(NODE), state=original.SUBMITTED, task_id=TASK,
                        result_sync=False, scientific_acceptance=False)
            or (copied.get('task_id'), copied.get('node'), copied.get('original'), copied.get('original_exit_code'),
                copied.get('original_exit_token_matches')) != (TASK, NODE, path, 0, True)
            or any(complete.get(k) != v for k, v in expected.items())):
        raise RuntimeError('fixed original receipt/first summary identity differs')
    summary_review = original.read('logs/stage2_eea_t39083_result_independent_review_20261127_r1.json')
    if summary_review.get('independent') != 'PASS_ORIGINAL_COMPUTATION_AND_SMALL_SUMMARY_ONLY':
        raise RuntimeError('original calculation summary review required')
    sample_expected = dict(schema=original.worker.DAILY_NAME,
        state='EEA_WEBTRIS_MATCHED_PLACEMENT_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE', case='eea_l0', shard='deterministic',
        scheduler_task_id='t30981', node='node003', uid=1004, gid=1008, output=original.worker.SAMPLE.as_posix(),
        budgets=list(original.worker.BUDGETS), views=list(original.worker.VIEWS), calendar_days=365, daily_columns=96,
        primary_task='t30944', fit_task='t30920', partition_task='t30932', primary_prediction_recomputed=False, future_read=False)
    return dict(output=receipt['output'], sample=original.worker.SAMPLE.as_posix(), expected=complete,
                sample_expected=sample_expected)


def save(suffix, value):
    with Path(str(BASE)+'.'+suffix+'.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False);stream.write('\n')


def command_for(spec):
    command = 'timeout 40s '+access.transport.python_command(REMOTE, NODE, json.dumps(spec, separators=(',', ':')), environment=original.ENV)
    if len(command.encode()) > 65536:
        raise RuntimeError('fixed one-request wire exceeds64KiB')
    return command


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv);code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        review = original.read(REVIEW)
        if (review.get('independent'), review.get('reviewed_consumer')) != ('PASS', SCRIPT):
            raise RuntimeError('new focused independent review required')
        spec = bindings();command = command_for(spec)
        if not args.execute:
            report = dict(state='PREPARED_READ_ONLY_NOT_EXECUTED', task_id=TASK, node=NODE, command_bytes=len(command.encode()))
        else:
            save('intent', dict(state='CONSUMED_BEFORE_ONE_ORIGINAL_STORED_ARTIFACT_REQUEST', task_id=TASK, node=NODE,
                                command_bytes=len(command.encode()), remote_writes=False))
            with access.KeyObservationSession(protocol.keys()) as session:
                reply = session.node(NODE, command, timeout=45)
                save('result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                                   stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
                raise RuntimeError('selected request failed/uncertain; no later request or replay')
            report = json.loads(reply.stdout)
            if (report.get('state'), report.get('task_id'), report.get('node'), report.get('uid'), report.get('gid')) != (
                    'PASS_T39083_FIXED_K3_STORED_DAILY_ARTIFACTS_ONLY', TASK, NODE, 1004, 1008):
                raise RuntimeError('new stored-artifact check identity differs')
            save('verified', report)
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NO_FURTHER_REMOTE_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True));return code


if __name__ == '__main__':raise SystemExit(main())
