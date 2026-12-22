"""First bounded original from the actual sole seq17 scalar comparison task."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq17_replacement_tree_once_20261020_r4 as dispatch

BASE = dispatch.LOCAL / ('logs/' + dispatch.NAME + '.readback')
DESTINATION = dispatch.LOCAL / ('logs/' + dispatch.NAME + '.originals')
MAX_FILE_BYTES = 65536
MAX_RESPONSE_BYTES = 131072
SOURCE = r'''
import base64,json,os,pathlib,socket,sys
node,task,exit_path,token,log_path,output=sys.argv[1:7];expected=json.loads(sys.argv[7])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('seq17 original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('seq17 original exit missing/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('seq17 original launch token differs')
code=int(fields[0]);report=dict(task_id=task,node=node,sequence=17,uid=1004,gid=1008,exit_status_path=exit_path,log_path=log_path,original_exit_code=code,original_exit=raw.decode(),original_exit_identity_matches=True,arrays_read=False,scientific_execution=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='FAILED_SEQ17_ORIGINAL_EXIT_ONLY',log_bytes=size,log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(65537)
    if not 0<len(body)<=65536:raise RuntimeError('seq17 complete missing/oversized')
    value=json.loads(body)
    if type(value) is not dict:raise RuntimeError('seq17 complete type differs')
    for key,wanted in expected.items():
        if type(value.get(key)) is not type(wanted) or value[key]!=wanted:raise RuntimeError('seq17 original role/runtime/scalar metadata differs: '+key)
    if type(value.get('comparison_passed')) is not bool:raise RuntimeError('seq17 comparison outcome type differs')
    report.update(state='SEQ17_SMALL_ORIGINAL_CAPTURED_ONLY',comparison_passed=value['comparison_passed'],remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>131072:raise RuntimeError('seq17 original response exceeds128KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def candidates():
    config = dispatch.definition()
    original = dispatch.prepared_task(dispatch.load('prepared'), config)
    receipts = dispatch.load('receipts')
    if (type(receipts) is not list or len(receipts) != 1 or type(receipts[0]) is not dict
            or not isinstance(receipts[0].get('task_id'), str) or not receipts[0]['task_id']):
        raise RuntimeError('actual sole seq17 submission receipt required; no invented task ID')
    receipt = receipts[0]
    if ({key: receipt.get(key) for key in original} != original
            or receipt.get('state') != 'SEQ17_COMPARISON_SUBMITTED_NOT_ACCEPTED'
            or receipt.get('scientific_acceptance') is not False):
        raise RuntimeError('actual seq17 receipt differs from its prepared command')
    task = dispatch.records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if (task.get('id'), task.get('signature'), task.get('cwd'), task.get('cmd')) != (
            receipt['task_id'], original['signature'], dispatch.ROOT, original['command']):
        raise RuntimeError('seq17 original queue task/signature/cwd/command differs')
    if task.get('status') not in ('done', 'failed'):
        return None
    if (task.get('node') not in original['allowed_nodes'] or any(
            not isinstance(task.get(key), str) or not task[key]
            for key in ('exit_status_token', 'exit_status_path', 'log_path'))):
        raise RuntimeError('terminal seq17 original node/exit/token/log identity missing')
    return receipt, task, config


def expected_complete(task, config):
    expected = dict(schema=dispatch.SCHEMA, state='SEQ17_REPLACEMENT_TREE_SCALAR_COMPARISON_FINISHED',
        sequence=17, scheduler_task_id=task['id'], node=task['node'], uid=1004, gid=1008,
        accepted_leaf_task_ids=[item['task_id'] for item in config['leaves'].values()],
        reused_comparison_task_ids=[config['settled_comparisons'][role]['task_id'] for role in ('inner', 'outer_lower')],
        failed_reference_task_id=config['diagnostic_reference']['task_id'], original_pure_comparator=dispatch.OLD_COMPARISON,
        runtime=dict(python=config['runtime']['python_version'], numpy=config['runtime']['numpy_version']),
        original_tree_math=config['original_tree_math']['path'],
        diagnostic_reference_binding=dict(method='ORIGINAL_SOURCE_AXES_AND_SETTINGS',
            matrix_digest_from_reference_summary_claimed=False, matrix_digest_present_in_summary=False,
            source_solver=config['diagnostic_reference']['summary_identity']['source_solver'],
            cache_path=config['diagnostic_reference']['summary_identity']['cache_path'],
            matrix_shape=[40000,40000], matrix_nnz=67942238, failed_reference_diagnostic_only=True,
            independent_completeness_witness=False),
        original_scalar_files={role: item['path'] for role, item in config['files'].items()},
        scalar_fields_read=['eigenvalues', 'modal_energy', 'raw_eigenvalues', 'raw_modal_energy'],
        exit_zero_means_comparison_executed_not_scientific_agreement=True)
    for key in ('old_comparator_targets_modified', 'new_hashes_computed', 'eigenvectors_or_matrix_read',
                'residual_validator_or_eigensolver_run', 'failed_reference_or_historical_parent_accepted',
                'accepted_leaves_revalidated', 'scientific_acceptance', 'full_stage1_or_energy_promoted',
                'sequence18_submitted_or_authorized', 'arrays_returned_to_local'):
        expected[key] = False
    return expected


def run():
    if Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists():
        raise RuntimeError('canonical cwd and unused seq17 originals destination required')
    selected = candidates()
    if selected is None:
        return dict(state='SEQ17_TASK_NOT_TERMINAL_NO_SESSION', scientific_acceptance=False)
    receipt, task, config = selected
    save('intent', dict(state='CONSUMED_BEFORE_SESSION', task_id=task['id'], node=task['node'],
        exit_status_path=task['exit_status_path'], exit_status_token=task['exit_status_token'], log_path=task['log_path'],
        files_per_success=1, bytes_per_file_max=MAX_FILE_BYTES, arrays_read=False, new_hashes=False))
    expected = expected_complete(task, config)
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with dispatch.KeyObservationSession(keys) as session:
        command = dispatch.transport.python_command(SOURCE, task['node'], task['id'], task['exit_status_path'],
            task['exit_status_token'], task['log_path'], receipt['output'], json.dumps(expected),
            environment={'PYTHONDONTWRITEBYTECODE': '1'})
        reply = session.node(task['node'], command, timeout=35)
        save('result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
             stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > MAX_RESPONSE_BYTES:
            raise RuntimeError('seq17 selected request incomplete; no later request or replay')
        observed = json.loads(reply.stdout)
        if (observed.get('task_id'), observed.get('node'), observed.get('sequence'), observed.get('uid'), observed.get('gid'),
                observed.get('exit_status_path'), observed.get('log_path'), observed.get('arrays_read'),
                observed.get('scientific_execution'), observed.get('original_exit_identity_matches')) != (
                task['id'], task['node'], 17, 1004, 1008, task['exit_status_path'], task['log_path'], False, False, True):
            raise RuntimeError('seq17 original capture task/exit/log scope differs')
        if observed['original_exit_code'] != 0:
            save('original_failure', observed)
            raise RuntimeError('seq17 original exit nonzero; preserve and stop')
        if observed.get('state') != 'SEQ17_SMALL_ORIGINAL_CAPTURED_ONLY' or type(observed.get('comparison_passed')) is not bool:
            raise RuntimeError('seq17 original small-file outcome differs')
        body = base64.b64decode(observed['data_base64'], validate=True)
        if (not 0 < len(body) <= MAX_FILE_BYTES or len(body) != observed['bytes']
                or observed['remote_path'] != receipt['output'] + '/complete.json'):
            raise RuntimeError('seq17 original path or bounded bytes differ')
        DESTINATION.mkdir()
        path = DESTINATION / 'complete.json'
        with path.open('xb') as stream:
            stream.write(body)
        if path.read_bytes() != body:
            raise RuntimeError('seq17 first small original copy differs')
    report = dict(state='SEQ17_FIRST_SMALL_ORIGINAL_COPIED_PENDING_ACCEPTANCE', task_id=task['id'], node=task['node'],
        bytes=len(body), local_path=str(path.relative_to(dispatch.LOCAL)).replace('\\', '/'), first_copy_bytes_compared=True,
        comparison_passed=observed['comparison_passed'], arrays_read=False, new_hashes=False, scientific_acceptance=False)
    save('disposition', report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ['--execute']:
            raise RuntimeError('explicit execute required')
        report = run()
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_SEQ17_READBACK_NO_LATER_REQUEST_OR_REPLAY', error_type=type(exc).__name__, error=str(exc))
        save('failure_disposition', report)
    finally:
        for name in dispatch.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
