"""First small finalizer original for one of the three new TAMU fitting views."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as dispatch
import pull_hpc_files_nonoverwriting as pull

BASE = dispatch.LOCAL / 'logs/stage1b_tamu_load_graph_final_readback_20261019_r1'
DESTINATION = 'logs/stage1b_tamu_load_graph_final_originals_20261019_r1'
VIEWS = {'train_janfeb_hold_marapr': (1440, 2), 'train_janapr_hold_mayjun': (2904, 4), 'full_training': (4368, 6)}
SOURCE = r'''
import base64,hashlib,json,os,pathlib,socket,sys
node,task,view,exit_name,token,log_name=sys.argv[1:7]
views={'train_janfeb_hold_marapr':(1440,2),'train_janapr_hold_mayjun':(2904,4),'full_training':(4368,6)}
if view not in views or node not in tuple('node%03d'%i for i in range(1,7)) or not(task.startswith('t') and task[1:].isdigit()):
    raise RuntimeError('new TAMU finalizer task/view/node differs')
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new TAMU finalizer original host/account differs')
with pathlib.Path(exit_name).open('rb') as stream:exit_raw=stream.read(4097)
if not 0<len(exit_raw)<=4096:raise RuntimeError('new TAMU finalizer original exit absent/oversized')
fields=exit_raw.decode('utf-8').strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('new TAMU finalizer original launch token differs')
code=int(fields[0]);finished=float(fields[1])
root='/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2'
output=root+'/data/stage1b_tamu_load_training_graph_20261018_r1__'+view
report=dict(task=task,view=view,node=node,uid=1004,gid=1008,original_exit_code=code,
 original_exit_identity_matches=True,original_finished_epoch=finished,output=output,
 arrays_or_observation_payloads_read=False,scientific_acceptance=False)
if code:
    tail=dict(path=log_name,exists=False,bytes=None,tail='',stdout_stderr_combined=True)
    if log_name:
        try:
            with pathlib.Path(log_name).open('rb') as stream:
                stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));body=stream.read(4096)
            tail.update(exists=True,bytes=size,tail=body.decode('utf-8','replace'))
        except FileNotFoundError:pass
    report.update(state='FAILED_NEW_TAMU_FINALIZER_ORIGINAL_EXIT_AND_LOG_ONLY',combined_log_tail=tail)
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:raw=stream.read(32769)
    if not 0<len(raw)<=32768:raise RuntimeError('new TAMU graph complete exceeds32KiB')
    value=json.loads(raw)
    if (value.get('schema'),value.get('state'),value.get('view'),value.get('scheduler_task_id'),
        value.get('node'),value.get('uid'),value.get('gid'),value.get('scale_id'),value.get('source_unit'))!=(
        'stage1b_tamu_load_training_graph_20261018_r1','TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY',
        view,task,node,1004,1008,'tamu_load_N1125','MW'):
        raise RuntimeError('new TAMU finalizer original publication identity differs')
    source=root+'/data/stage1b_tamu_load_calendar_boundary_20261018_r1/'+view
    if (value.get('source_view')!=source or value.get('source_model')!=source+'/train_model_input_centered_mw.npy'
        or value.get('raw_observation_mask')!=source+'/train_observed.npy'
        or value.get('complete_row_predecessors')!=root+'/code_snapshots/stage1b_tamu_load_training_graph_20261018_r1/row_predecessors__'+view+'.json'
        or value.get('final_row_shards_consumed')!=90):
        raise RuntimeError('new TAMU finalizer source or complete90-row predecessor binding differs')
    summary=value.get('summary',{});rows,months=views[view]
    if (summary.get('physical_node_count'),summary.get('fitting_rows'),summary.get('complete_topology_nodes'),
        summary.get('directed_target_rows_per_layer'),summary.get('directed_target_coordinates_complete'))!=(1125,rows,2000,1125,True):
        raise RuntimeError('new TAMU finalizer complete physical/row-coordinate axes differ')
    if (summary.get('monthly_slice_labels')!=['2016-%02d'%month for month in range(1,months+1)]
        or summary.get('monthly_slice_hours')!=[744,696,744,720,744,720][:months]):
        raise RuntimeError('new TAMU finalizer fitting-month calendar differs')
    if any(value.get(key) is not False for key in ('held_block_read','validation_or_future_read',
        'source_boundary_reaccepted_or_modified','complete_stage1b_mechanism','stage2_prediction_or_budget_selection')):
        raise RuntimeError('new TAMU finalizer fitting-only publication scope differs')
    report.update(state='NEW_TAMU_FINALIZER_ORIGINAL_COMPLETE_CAPTURED_ONLY',remote_path=str(path),bytes=len(raw),
        sha256=hashlib.sha256(raw).hexdigest(),data_base64=base64.b64encode(raw).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode('utf-8'))>65536:raise RuntimeError('new TAMU finalizer response exceeds64KiB')
print(encoded)
'''


def save(view, label, value):
    with Path(str(BASE) + '.' + view + '_' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def candidate(view):
    required = ('prepared_merges', 'merge_receipts', 'merge_' + view + '_receipt')
    if not all(Path(str(dispatch.BASE) + '.' + label + '.json').is_file() for label in required):
        return None, 'NO_ACTUAL_FINALIZER_RECEIPT_OR_PREPARATION'
    prepared, aggregate, receipt = [dispatch.load(label) for label in required]
    if (prepared.get('state') != 'THREE_DEPENDENT_TAMU_GRAPH_MERGES_PREPARED_NOT_SUBMITTED'
            or prepared.get('predecessors') != 270 or prepared.get('capacity_reserved') is not False):
        raise RuntimeError('actual three-finalizer preparation binding differs')
    descriptions = [item for item in prepared['tasks'] if item.get('view') == view]
    if len(descriptions) != 1:
        raise RuntimeError('exact prepared finalizer view is missing or repeated')
    description = descriptions[0]
    pool = description.get('allowed_nodes', [])
    if not pool or any(node not in dispatch.NODES for node in pool) or description != dispatch.task_description(view, pool):
        raise RuntimeError('actual prepared finalizer command/resource/node pool differs')
    if (receipt.get('state') != 'NEW_TAMU_GRAPH_TASK_SUBMITTED_ONLY'
            or any(receipt.get(key) != value for key, value in description.items())
            or not isinstance(receipt.get('task_id'), str) or not receipt['task_id'].startswith('t')
            or not receipt['task_id'][1:].isdigit()):
        raise RuntimeError('sole actual finalizer receipt differs')
    entries = [item for item in aggregate if item.get('view') == view]
    if (len(aggregate) != 3 or {item.get('view') for item in aggregate} != set(VIEWS)
            or len({item.get('task_id') for item in aggregate}) != 3 or entries != [receipt]):
        raise RuntimeError('actual three-finalizer aggregate and sole view receipt differ')
    task = dispatch.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if (task.get('signature'), task.get('cwd'), task.get('cmd')) != (
            description['signature'], dispatch.ROOT, description['command']):
        raise RuntimeError('original finalizer queue/archive signature/root/command differs')
    if task.get('status') not in ('done', 'failed'):
        return None, 'FINALIZER_NOT_TERMINAL'
    if task.get('node') not in pool or not task.get('exit_status_path') or not task.get('exit_status_token'):
        raise RuntimeError('original finalizer node/exit identity missing')
    return task, 'EXACT_TERMINAL_CANDIDATE_ONLY'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--view', choices=tuple(VIEWS), required=True)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    view = args.view
    output = dispatch.ROOT + '/data/stage1b_tamu_load_training_graph_20261018_r1__' + view
    destination = DESTINATION + '/' + view + '/complete.json'
    report, code = dict(state='NEW_TAMU_FINALIZER_ORIGINAL_PENDING', view=view, scientific_acceptance=False), 2
    try:
        if Path.cwd().resolve() != dispatch.LOCAL.resolve():
            raise RuntimeError('canonical project cwd required')
        if not args.execute:
            print(json.dumps(dict(state='LOCAL_NEW_TAMU_FINALIZER_SCOPE_ONLY', view=view, destination=destination,
                original_bytes_max=32768, response_bytes_max=65536, failed_combined_log_tail_bytes=4096,
                task_id_source='sole actual finalizer receipt only', remote_requests=0)))
            return 0
        task, reason = candidate(view)
        if task is None:
            print(json.dumps(dict(state='LOCAL_TAMU_FINALIZER_HOLD_NO_INTENT_OR_SESSION', view=view, reason=reason)))
            return 2
        if (dispatch.LOCAL / destination).exists():
            raise RuntimeError('new finalizer original destination already occupied')
        save(view, 'intent', dict(state='CONSUMED_BEFORE_SESSION', task=task['id'], view=view, node=task['node'],
            output=output, destination=destination, only_original='complete.json'))
        keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
        with dispatch.access.KeyObservationSession(keys) as session:
            command = dispatch.access.transport.python_command(SOURCE, task['node'], task['id'], view,
                task['exit_status_path'], task['exit_status_token'], task.get('log_path') or '',
                environment={'PYTHONDONTWRITEBYTECODE': '1'})
            reply = session.node(task['node'], command, timeout=45)
            save(view, 'result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode('utf-8')) > 65536:
                raise RuntimeError('new finalizer selected request incomplete; no further remote action/replay')
            observed = json.loads(reply.stdout)
            if (observed.get('task'), observed.get('view'), observed.get('node'), observed.get('uid'), observed.get('gid'),
                observed.get('original_exit_identity_matches'), observed.get('output'), observed.get('arrays_or_observation_payloads_read')) != (
                    task['id'], view, task['node'], 1004, 1008, True, output, False):
                raise RuntimeError('new finalizer retained original scope differs')
            if observed['original_exit_code']:
                if observed.get('state') != 'FAILED_NEW_TAMU_FINALIZER_ORIGINAL_EXIT_AND_LOG_ONLY':
                    raise RuntimeError('new finalizer failure capture scope differs')
                report.update(state='FAILED_NEW_TAMU_FINALIZER_ORIGINAL_EXIT_AND_LOG_RETAINED_ONLY', observation=observed)
            else:
                if (observed.get('state'), observed.get('remote_path')) != (
                        'NEW_TAMU_FINALIZER_ORIGINAL_COMPLETE_CAPTURED_ONLY', output + '/complete.json'):
                    raise RuntimeError('new finalizer complete original path differs')
                raw = base64.b64decode(observed['data_base64'], validate=True)
                if not 0 < len(raw) <= 32768 or len(raw) != observed['bytes']:
                    raise RuntimeError('new finalizer original transfer byte count differs')
                spec = pull.make_spec(remote_path=observed['remote_path'], local_path=destination,
                    expected_sha256=observed['sha256'], expected_bytes=len(raw), repo_root=dispatch.LOCAL,
                    origin='new TAMU fitting-view finalizer original via sole exact-node SSH response')
                temporary = pull.create_owned_temp(spec.local_path, dispatch.LOCAL)
                try:
                    with temporary.open('wb') as stream:
                        stream.write(raw)
                    pull.verify_download(temporary, spec, len(raw))
                    pull.install_exclusively(temporary, spec, dispatch.LOCAL)
                finally:
                    temporary.unlink(missing_ok=True)
                report.update(state='ONE_NEW_TAMU_GRAPH_COMPLETE_FIRST_COPY_BYTE_VERIFIED_ONLY', task=task['id'], node=task['node'],
                    destination=destination, original_exit_code=0, original_files=1, original_bytes=len(raw))
        code = 0
    except Exception as exc:
        report.update(state='HOLD_NEW_TAMU_FINALIZER_NO_FURTHER_REMOTE_OR_COPY_ACTION_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(view, 'disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    sys.exit(main())
