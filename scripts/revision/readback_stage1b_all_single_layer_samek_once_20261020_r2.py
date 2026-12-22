"""First small originals after all eleven actual same-K single-layer tasks terminate."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_all_single_layer_samek_once_20261020_r2 as dispatch

BASE = dispatch.LOCAL / ('logs/' + dispatch.NAME + '.readback')
DESTINATION = dispatch.LOCAL / ('logs/' + dispatch.NAME + '.originals')
MAX_FILE_BYTES = 65536
MAX_RESPONSE_BYTES = 131072
SOURCE = r'''
import base64,json,os,pathlib,socket,sys
node,task,exit_path,token,log_path,output,case=sys.argv[1:8];expected=json.loads(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('single-layer original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('single-layer original exit missing/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('single-layer original launch token differs')
code=int(fields[0]);report=dict(task_id=task,node=node,case=case,uid=1004,gid=1008,exit_status_path=exit_path,log_path=log_path,original_exit_code=code,original_exit=raw.decode(),original_exit_identity_matches=True,arrays_read=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='FAILED_SINGLE_LAYER_ORIGINAL_EXIT_ONLY',log_bytes=size,log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(65537)
    if not 0<len(body)<=65536:raise RuntimeError('single-layer complete missing/oversized')
    value=json.loads(body)
    if type(value) is not dict:raise RuntimeError('single-layer complete type differs')
    for key,wanted in expected['top'].items():
        if type(value.get(key)) is not type(wanted) or value[key]!=wanted:raise RuntimeError('single-layer original task/source/panel/N/K metadata differs: '+key)
    records=value.get('single_layers')
    if type(records) is not dict or set(records)!=set(expected['layers']):raise RuntimeError('single-layer complete primary layer set differs')
    for layer,wanted in expected['layers'].items():
        observed=records[layer]
        if type(observed) is not dict:raise RuntimeError('single-layer layer record type differs')
        for key,item in wanted.items():
            if type(observed.get(key)) is not type(item) or observed[key]!=item:raise RuntimeError('single-layer reuse/source metadata differs: '+layer)
        result=observed.get('result')
        if type(result) is not dict or type(result.get('fixed_K')) is not int or result['fixed_K']!=expected['top']['fixed_K']:raise RuntimeError('single-layer result fixed K differs')
    report.update(state='SINGLE_LAYER_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>131072:raise RuntimeError('single-layer original response exceeds128KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def candidates():
    config = dispatch.definition()
    receipts = json.loads(Path(str(dispatch.BASE) + '.receipts.json').read_text(encoding='utf-8'))
    prepared = json.loads(Path(str(dispatch.BASE) + '.prepared.json').read_text(encoding='utf-8'))
    tasks = dispatch.prepared_tasks(prepared, config)
    if (type(receipts) is not list or len(receipts) != len(tasks)
            or [r.get('case') for r in receipts] != list(config['cases'])
            or any(not isinstance(r.get('task_id'), str) or not r['task_id'] for r in receipts)
            or len({r['task_id'] for r in receipts}) != len(tasks)):
        raise RuntimeError('eleven actual sole-submission receipts required; task IDs are not invented')
    records = dispatch.shared.records.exact_queue_records([r['task_id'] for r in receipts])
    selected, all_terminal = [], True
    for receipt, original in zip(receipts, tasks):
        if ({key: receipt.get(key) for key in original} != original
                or receipt.get('state') != 'SINGLE_LAYER_TASK_SUBMITTED_NOT_ACCEPTED'
                or receipt.get('scientific_acceptance') is not False):
            raise RuntimeError('actual single-layer receipt differs from its prepared task')
        task = records[receipt['task_id']]
        if (task.get('id'), task.get('signature'), task.get('cwd'), task.get('cmd')) != (
                receipt['task_id'], original['signature'], dispatch.ROOT, original['command']):
            raise RuntimeError('single-layer original queue task/signature/cwd/command differs')
        if task.get('status') not in ('done', 'failed'):
            all_terminal = False
        elif (task.get('node') not in original['allowed_nodes'] or any(
                not isinstance(task.get(key), str) or not task[key]
                for key in ('exit_status_token', 'exit_status_path', 'log_path'))):
            raise RuntimeError('terminal single-layer original node/exit/token/log identity missing')
        selected.append((receipt, task))
    return (selected, config) if all_terminal else None


def expected_complete(case, task, config):
    module = dispatch.worker()
    item = module.case_definition(config, case)
    source, graph, primary, control, _ = module.paths_for(config, case)
    top = dict(schema=dispatch.SCHEMA, state='ALL_PRIMARY_SINGLE_LAYER_SAME_K_PUBLISHED_ONLY',
        case=case, family=item['family'], panel=item['panel'], view=item['view'], scale_id=item['scale_id'],
        source_unit=item['source_unit'], model_domain=item['model_domain'], physical_nodes=item['N'],
        fixed_K=item['K'], held_rows=item['rows'], original_graph_task=item['graph_task'],
        original_primary_task=item['primary_task'], original_control_task=item['control_task'],
        original_graph_complete=str(graph / 'complete.json'), original_primary_complete=str(primary),
        original_control_complete=str(control), original_boundary_manifest=str(source / 'manifest.json'),
        primary_layers=item['layers'], new_single_layer_eigensolves=len(item['layers']) - int(item['reused_layer'] is not None),
        reused_primary_physical_results=int(item['reused_layer'] is not None), all_primary_layers_reported=True,
        inputs=dict(held=str(source / item['held']), fitted_center=str(graph / item['center']),
            node_axis=str(graph / item['axis']), temporal_slices=[str(graph / name) for name in module.temporal_files(item)]),
        scheduler_task_id=task['id'], node=task['node'], uid=1004, gid=1008,
        runtime=dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1'),
        original_pure_control_source=dispatch.OLD_SOURCES[0], original_node_math_source=dispatch.OLD_SOURCES[1])
    for key in ('single_layer_selected_using_held', 'old_physical_and_random_recomputed', 'main_projection_recomputed',
                'main_basis_or_graph_refit', 'main_K_reselected', 'held_mean_reestimated', 'original_layer_weights_changed',
                'new_hashes_computed', 'validation_or_future_read', 'formal_p_value_or_confidence_interval',
                'complete_stage1b_mechanism', 'detector_quantity_or_service_performance', 'scientific_acceptance',
                'old_eight_and_new_three_fold_panels_pooled', 'arrays_returned_to_local'):
        top[key] = False
    layers = {}
    for layer in item['layers']:
        reused = layer == item['reused_layer']
        layers[layer] = dict(origin='retained_accepted_physical_summary_not_recomputed' if reused else 'new_same_K_single_layer',
            source_adjacency='stable_mean_times_persistence_of_original_saved_slices' if layer == 'W_layer5' else layer + '.npz',
            recomputed=not reused)
    return dict(top=top, layers=layers)


def run():
    if Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists():
        raise RuntimeError('canonical cwd and unused single-layer originals destination required')
    result = candidates()
    if result is None:
        return dict(state='ELEVEN_SINGLE_LAYER_TASKS_NOT_ALL_TERMINAL_NO_SESSION', scientific_acceptance=False)
    selected, config = result
    save('intent', dict(state='CONSUMED_BEFORE_SESSION', targets=[dict(task_id=t['id'], node=t['node'], case=r['case'],
        exit_status_path=t['exit_status_path'], exit_status_token=t['exit_status_token'], log_path=t['log_path'])
        for r, t in selected], files_per_task=1, bytes_per_file_max=MAX_FILE_BYTES, arrays_read=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    originals = []
    with dispatch.shared.KeyObservationSession(keys) as session:
        for receipt, task in selected:
            case = receipt['case']
            expected = expected_complete(case, task, config)
            save(case + '_intent', dict(state='CONSUMED_BEFORE_ORIGINAL_CAPTURE', task_id=task['id'], node=task['node'],
                exit_status_path=task['exit_status_path'], exit_status_token=task['exit_status_token'], log_path=task['log_path'],
                output=receipt['output']))
            command = dispatch.shared.transport.python_command(SOURCE, task['node'], task['id'], task['exit_status_path'],
                task['exit_status_token'], task['log_path'], receipt['output'], case, json.dumps(expected),
                environment={'PYTHONDONTWRITEBYTECODE': '1'})
            reply = session.node(task['node'], command, timeout=35)
            save(case + '_result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > MAX_RESPONSE_BYTES:
                raise RuntimeError('single-layer selected request incomplete; no later request or replay')
            observed = json.loads(reply.stdout)
            if (observed.get('task_id'), observed.get('node'), observed.get('case'), observed.get('uid'),
                    observed.get('gid'), observed.get('exit_status_path'), observed.get('log_path'),
                    observed.get('arrays_read'), observed.get('original_exit_identity_matches')) != (
                    task['id'], task['node'], case, 1004, 1008, task['exit_status_path'], task['log_path'], False, True):
                raise RuntimeError('single-layer original capture task/exit/log scope differs')
            if observed['original_exit_code'] != 0:
                save(case + '_failure', observed)
                raise RuntimeError('single-layer original exit nonzero; preserve and stop later requests')
            if observed.get('state') != 'SINGLE_LAYER_SMALL_ORIGINAL_CAPTURED_ONLY':
                raise RuntimeError('single-layer original small-file state differs')
            body = base64.b64decode(observed['data_base64'], validate=True)
            if (not 0 < len(body) <= MAX_FILE_BYTES or len(body) != observed['bytes']
                    or observed['remote_path'] != receipt['output'] + '/complete.json'):
                raise RuntimeError('single-layer original path or bounded bytes differ')
            directory = DESTINATION / case
            directory.mkdir(parents=True)
            path = directory / 'complete.json'
            with path.open('xb') as stream:
                stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError('single-layer first small original copy differs')
            originals.append(dict(case=case, task_id=task['id'], node=task['node'], bytes=len(body),
                local_path=str(path.relative_to(dispatch.LOCAL)).replace('\\', '/'), first_copy_bytes_compared=True))
    report = dict(state='ELEVEN_SINGLE_LAYER_FIRST_SMALL_ORIGINALS_COPIED_PENDING_ACCEPTANCE', originals=originals,
        bytes=sum(item['bytes'] for item in originals), arrays_read=False, scientific_acceptance=False)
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
        report = dict(state='HOLD_SINGLE_LAYER_READBACK_NO_LATER_REQUEST_OR_REPLAY', error_type=type(exc).__name__, error=str(exc))
        save('failure_disposition', report)
    finally:
        for name in dispatch.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
