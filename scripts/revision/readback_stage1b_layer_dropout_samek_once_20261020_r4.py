"""First bounded originals for the eleven sole original-fold dropout tasks."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_layer_dropout_samek_once_20261020_r4 as dispatch

BASE = dispatch.LOCAL / ('logs/' + dispatch.NAME + '.readback')
DESTINATION = dispatch.LOCAL / ('logs/' + dispatch.NAME + '.originals')
MAX_FILE_BYTES = 65536
MAX_RESPONSE_BYTES = 131072
SOURCE = r'''
import base64,json,os,pathlib,socket,sys
node,task,exit_path,token,log_path,output,case=sys.argv[1:8];expected=json.loads(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('dropout original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('dropout original exit missing/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('dropout original launch token differs')
code=int(fields[0]);report=dict(task_id=task,node=node,case=case,uid=1004,gid=1008,exit_status_path=exit_path,log_path=log_path,original_exit_code=code,original_exit=raw.decode(),original_exit_identity_matches=True,arrays_read=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='FAILED_LAYER_DROPOUT_ORIGINAL_EXIT_ONLY',log_bytes=size,log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(65537)
    if not 0<len(body)<=65536:raise RuntimeError('dropout complete missing/oversized')
    value=json.loads(body)
    if type(value) is not dict:raise RuntimeError('dropout original complete must be an object')
    for key,wanted in expected['top'].items():
        if type(value.get(key)) is not type(wanted) or value[key]!=wanted:raise RuntimeError('dropout original task/source/panel/N/K differs: '+key)
    records=value.get('dropouts')
    if type(records) is not dict or set(records)!=set(expected['layers']):raise RuntimeError('dropout original primary logical coordinate set differs')
    for layer,wanted in expected['layers'].items():
        observed=records[layer]
        if type(observed) is not dict:raise RuntimeError('dropout logical coordinate record type differs')
        for key,item in wanted.items():
            if type(observed.get(key)) is not type(item) or observed[key]!=item:raise RuntimeError('dropout saved weight/removal scope differs: '+layer)
        result=observed.get('result')
        if type(result) is not dict or type(result.get('fixed_K')) is not int or result['fixed_K']!=expected['top']['fixed_K']:raise RuntimeError('dropout result fixed K differs')
    report.update(state='LAYER_DROPOUT_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>131072:raise RuntimeError('dropout original response exceeds128KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def candidates():
    config, base = dispatch.definition()
    prepared = json.loads(Path(str(dispatch.BASE) + '.prepared.json').read_text(encoding='utf-8'))
    receipts = json.loads(Path(str(dispatch.BASE) + '.receipts.json').read_text(encoding='utf-8'))
    tasks = dispatch.prepared_tasks(prepared, config, base)
    if (type(receipts) is not list or len(receipts) != 11
            or [receipt.get('case') for receipt in receipts] != list(config['cases'])
            or any(not isinstance(receipt.get('task_id'), str) or not receipt['task_id'] for receipt in receipts)
            or len({receipt['task_id'] for receipt in receipts}) != 11):
        raise RuntimeError('eleven complete sole dropout receipts required; no invented task IDs')
    queued = dispatch.shared.records.exact_queue_records([receipt['task_id'] for receipt in receipts])
    selected, all_terminal = [], True
    for receipt, original in zip(receipts, tasks):
        if ({key: receipt.get(key) for key in original} != original
                or receipt.get('state') != 'LAYER_DROPOUT_TASK_SUBMITTED_NOT_ACCEPTED'
                or receipt.get('scientific_acceptance') is not False):
            raise RuntimeError('dropout sole receipt differs from its original prepared task')
        task = queued[receipt['task_id']]
        if (task.get('id'), task.get('signature'), task.get('cwd'), task.get('cmd')) != (
                receipt['task_id'], original['signature'], dispatch.ROOT, original['command']):
            raise RuntimeError('dropout queue task/signature/cwd/command differs')
        if task.get('status') not in ('done', 'failed'):
            all_terminal = False
        elif (task.get('node') not in original['allowed_nodes'] or any(
                not isinstance(task.get(key), str) or not task[key]
                for key in ('exit_status_path', 'exit_status_token', 'log_path'))):
            raise RuntimeError('dropout terminal original node/exit/token/log binding missing')
        selected.append((receipt, task))
    return (selected, config, base) if all_terminal else None


def expected_complete(case, task, config, base):
    item = dispatch.single.case_definition(base, case)
    source, graph, primary, _, _ = dispatch.single.paths_for(base, case)
    module = dispatch.worker()
    top = dict(schema=dispatch.SCHEMA, state='ALL_PRIMARY_LOGICAL_DROPOUTS_SAME_K_PUBLISHED_ONLY',
        case=case, family=item['family'], panel=item['panel'], view=item['view'], scale_id=item['scale_id'],
        physical_nodes=item['N'], fixed_K=item['K'], held_rows=item['rows'])
    # The accepted main fraction/denominator remain observed scientific scalars,
    # not a reader-invented acceptance condition or a new projection.
    top.update(original_graph_task=item['graph_task'], original_primary_task=item['primary_task'],
        original_graph_complete=str(graph / 'complete.json'), original_primary_complete=str(primary),
        original_boundary_manifest=str(source / 'manifest.json'), primary_layers=item['layers'],
        source_unit=item['source_unit'], model_domain=item['model_domain'],
        new_dropout_eigensolves=len(item['layers']), all_primary_logical_removals_reported=True,
        original_input_core=str(module.BASE_SOURCE), original_input_config=str(module.BASE_CONFIG),
        scheduler_task_id=task['id'], node=task['node'], uid=1004, gid=1008,
        runtime=dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1'))
    for key in ('main_basis_or_projection_recomputed', 'graph_refit', 'main_K_reselected',
                'held_mean_reestimated', 'remaining_weights_renormalized', 'removal_selected_using_held',
                'physical_random_or_single_layer_controls_recomputed', 'new_hashes_computed',
                'validation_or_future_read', 'arrays_returned_to_local', 'old_eight_and_new_three_fold_panels_pooled',
                'formal_p_value_or_confidence_interval', 'complete_stage1b_mechanism',
                'detector_quantity_or_service_performance', 'scientific_acceptance'):
        top[key] = False
    definition = config['original_construction_groups'][item['family']]
    alpha = float.fromhex(definition['weight_hex'])
    layers = {layer: dict(removed_logical_layer=layer,
        original_component=dict(weight=alpha, weight_hex=definition['weight_hex'], component_weight=alpha,
            component_names=[layer], remaining_component_weight=0.0),
        remaining_total_weight=1.0 - alpha, other_component_weights_changed=False,
        remaining_weights_renormalized=False) for layer in item['layers']}
    return dict(top=top, layers=layers)


def run():
    if Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists():
        raise RuntimeError('canonical cwd and exclusive unused dropout original destination required')
    result = candidates()
    if result is None:
        return dict(state='ELEVEN_LAYER_DROPOUT_TASKS_NOT_ALL_TERMINAL_NO_SESSION', scientific_acceptance=False)
    selected, config, base = result
    save('intent', dict(state='CONSUMED_BEFORE_SESSION', targets=[dict(task_id=task['id'], node=task['node'],
        case=receipt['case'], exit_status_path=task['exit_status_path'], exit_status_token=task['exit_status_token'],
        log_path=task['log_path']) for receipt, task in selected], files_per_task=1,
        bytes_per_file_max=MAX_FILE_BYTES, arrays_read=False, scientific_acceptance=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    originals = []
    with dispatch.shared.KeyObservationSession(keys) as session:
        for receipt, task in selected:
            case = receipt['case']
            expected = expected_complete(case, task, config, base)
            save(case + '_intent', dict(state='CONSUMED_BEFORE_ORIGINAL_CAPTURE', task_id=task['id'], node=task['node'],
                exit_status_path=task['exit_status_path'], exit_status_token=task['exit_status_token'],
                log_path=task['log_path'], output=receipt['output']))
            command = dispatch.shared.transport.python_command(SOURCE, task['node'], task['id'], task['exit_status_path'],
                task['exit_status_token'], task['log_path'], receipt['output'], case, json.dumps(expected),
                environment={'PYTHONDONTWRITEBYTECODE': '1'})
            reply = session.node(task['node'], command, timeout=35)
            save(case + '_result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > MAX_RESPONSE_BYTES:
                raise RuntimeError('dropout selected request incomplete; no later request or replay')
            observed = json.loads(reply.stdout)
            if (observed.get('task_id'), observed.get('node'), observed.get('case'), observed.get('uid'), observed.get('gid'),
                    observed.get('exit_status_path'), observed.get('log_path'), observed.get('arrays_read'),
                    observed.get('original_exit_identity_matches')) != (
                    task['id'], task['node'], case, 1004, 1008, task['exit_status_path'], task['log_path'], False, True):
                raise RuntimeError('dropout retained original task/exit/log scope differs')
            fields = observed.get('original_exit', '').strip().split('\t')
            if (len(fields) != 3 or fields[2] != task['exit_status_token']
                    or int(fields[0]) != observed.get('original_exit_code')):
                raise RuntimeError('dropout retained original exit/token differs')
            if observed['original_exit_code'] != 0:
                save(case + '_failure', observed)
                raise RuntimeError('dropout original exit nonzero; preserve and stop later requests')
            if observed.get('state') != 'LAYER_DROPOUT_SMALL_ORIGINAL_CAPTURED_ONLY':
                raise RuntimeError('dropout original small-file state differs')
            body = base64.b64decode(observed['data_base64'], validate=True)
            if (not 0 < len(body) <= MAX_FILE_BYTES or len(body) != observed['bytes']
                    or observed['remote_path'] != receipt['output'] + '/complete.json'):
                raise RuntimeError('dropout original bounded bytes/path differs')
            directory = DESTINATION / case
            directory.mkdir(parents=True)
            path = directory / 'complete.json'
            with path.open('xb') as stream:
                stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError('dropout first original byte comparison differs')
            originals.append(dict(case=case, task_id=task['id'], node=task['node'], bytes=len(body),
                local_path=str(path.relative_to(dispatch.LOCAL)).replace('\\', '/'), first_copy_bytes_compared=True))
    report = dict(state='ELEVEN_LAYER_DROPOUT_FIRST_SMALL_ORIGINALS_COPIED_PENDING_ACCEPTANCE', originals=originals,
        bytes=sum(row['bytes'] for row in originals), arrays_read=False, scientific_acceptance=False)
    save('disposition', report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ['--execute']:
            raise RuntimeError('explicit new dropout eleven-original scope execute required')
        report = run()
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_LAYER_DROPOUT_READBACK_NO_LATER_REQUEST_OR_REPLAY',
            error_type=type(exc).__name__, error=str(exc))
        save('failure_disposition', report)
    finally:
        for name in dispatch.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
