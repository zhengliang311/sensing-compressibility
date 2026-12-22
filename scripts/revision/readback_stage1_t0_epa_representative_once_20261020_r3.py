"""Capture only four original EPA T0 complete summaries after cached termination."""
import base64
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_t0_epa_representative_once_20261020_r3 as dispatch

BASE = dispatch.LOCAL / ('logs/' + dispatch.NAME + '.readback')
DESTINATION = dispatch.LOCAL / ('logs/' + dispatch.NAME + '.originals')
MAX_FILE_BYTES = 65536
MAX_RESPONSE_BYTES = 131072
SOURCE = r'''
import base64,json,os,pathlib,socket,sys
node,task,exit_path,token,log_path,output,index=sys.argv[1:8];index=int(index);expected=json.loads(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('T0 EPA original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('T0 EPA original exit missing/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('T0 EPA original launch token differs')
code=int(fields[0]);report=dict(task_id=task,node=node,omega_index=index,uid=1004,gid=1008,exit_status_path=exit_path,log_path=log_path,original_exit_code=code,original_exit=raw.decode(),original_exit_identity_matches=True,arrays_read=False,details_read=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='FAILED_T0_EPA_ORIGINAL_EXIT_ONLY',log_bytes=size,log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(65537)
    if not 0<len(body)<=65536:raise RuntimeError('T0 EPA complete missing/oversized')
    value=json.loads(body)
    def bound(observed,wanted,label):
        if type(observed) is not type(wanted):raise RuntimeError('T0 EPA original type differs: '+label)
        if type(wanted) is dict:
            for key,item in wanted.items():bound(observed.get(key),item,label+'.'+key)
        elif observed!=wanted:raise RuntimeError('T0 EPA original task/source/scope differs: '+label)
    bound(value,expected['top'],'top')
    for key in ('reference','path_order_sensitivity','original_layer_order','whole_replication','algebraic_checks'):
        bound(value.get(key),expected[key],key)
    coverage=value['path_order_sensitivity']
    counts=[coverage.get(key) for key in ('numerically_qualified_spectra','numerical_failures','exact_K_identified','exact_K_not_identified')]
    if any(type(item) is not int or not 0<=item<=60 for item in counts) or counts[0]+counts[1]!=60 or counts[2]+counts[3]!=counts[0]:raise RuntimeError('T0 EPA reported coverage counts differ')
    for key in ('original_layer_order','whole_replication'):
        row=value[key]
        if type(row.get('spectrum')) is not dict or row['spectrum'].get('status') not in ('numerically_qualified_new_spectrum','new_spectrum_quality_failed'):raise RuntimeError('T0 EPA spectrum status type differs')
        if type(row.get('primary')) is not dict or row['primary'].get('status') not in ('identified','not_identified','not_identified_numerical_failure'):raise RuntimeError('T0 EPA primary status type differs')
        if row.get('secondary') is not None and type(row['secondary']) is not dict:raise RuntimeError('T0 EPA secondary type differs')
    report.update(state='T0_EPA_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>131072:raise RuntimeError('T0 EPA original response exceeds128KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def candidates():
    config = dispatch.definition()
    prepared = json.loads(Path(str(dispatch.BASE) + '.prepared.json').read_text(encoding='utf-8'))
    receipts = json.loads(Path(str(dispatch.BASE) + '.receipts.json').read_text(encoding='utf-8'))
    tasks = dispatch.prepared_tasks(prepared, config)
    if (type(receipts) is not list or len(receipts) != 4
            or [row.get('omega_index') for row in receipts] != list(dispatch.INDICES)
            or any(type(row.get('omega_index')) is not int or re.fullmatch(r't\d+', row.get('task_id', '')) is None for row in receipts)
            or len({row['task_id'] for row in receipts}) != 4):
        raise RuntimeError('four actual unique ordered T0 EPA sole receipts required; no invented IDs')
    records = dispatch.shared.records.exact_queue_records([row['task_id'] for row in receipts])
    selected, all_terminal = [], True
    for receipt, original in zip(receipts, tasks):
        if ({key: receipt.get(key) for key in original} != original
                or receipt.get('state') != 'T0_EPA_SHARD_SUBMITTED_NOT_ACCEPTED'
                or receipt.get('scientific_acceptance') is not False):
            raise RuntimeError('T0 EPA sole receipt differs from its exact prepared task')
        task = records[receipt['task_id']]
        if (task.get('id'), task.get('signature'), task.get('cwd'), task.get('cmd')) != (
                receipt['task_id'], original['signature'], dispatch.ROOT, original['command']):
            raise RuntimeError('T0 EPA original queue task/signature/cwd/command differs')
        if task.get('status') not in ('done', 'failed'):
            all_terminal = False
        elif (task.get('node') not in original['allowed_nodes'] or any(
                not isinstance(task.get(key), str) or not task[key]
                for key in ('exit_status_path', 'exit_status_token', 'log_path'))):
            raise RuntimeError('T0 EPA terminal original node/exit/token/log binding missing')
        selected.append((receipt, task))
    return (selected, config) if all_terminal else None


def expected_complete(index, task, config):
    refs, item = config['source_refs'], config['representative']
    output = dispatch.outputs()[str(index)]
    top = dict(schema=dispatch.SCHEMA, state='FROZEN_EPA_T0_OMEGA_SCALARS_PUBLISHED_ONLY',
        omega_index=index, omega=dispatch.OMEGAS[index], scheduler_task_id=task['id'], node=task['node'], uid=1004, gid=1008,
        runtime=config['runtime'], actual_new_sup_spectra=61, full_details_server_only=output + '/details.json',
        all_four_shards_required_for_panel=True, new_node_basis_eigensolves=0)
    for key in ('omega_or_order_selected_using_result', 'supra_normalized_again', 'held_validation_future_read',
                'main_K_or_weights_changed', 'new_hashes_computed', 'arrays_returned_to_local',
                'scientific_acceptance', 'global_stage_counts_changed', 'sensor_count_or_service_performance_claim'):
        top[key] = False
    reference = dict(graph_task=item['graph_task'], N=81, K=69, fitting_rows=35064, physical_axis_dtype='<U11',
        old_node_basis_recomputed=False, graph_refit=False, covariance_computations_this_shard=1,
        source_boundary_manifest=refs['boundary_directory'] + '/manifest.json',
        original_graph_complete=refs['graph_directory'] + '/complete.json')
    coverage = dict(actual_path_spectra=60, represented_layer_orders=120, best_order_selected=False, independent_trial_count=None)
    original = dict(representative_order=list(range(5)), reverse_order_derived=list(range(4, -1, -1)),
        reverse_conjugacy='path_reflection_preserves_uniform_J_and_projectors_not_an_independent_trial')
    replica = dict(order=list(range(5)) * 2, primary_rank=69, same_coupling_topology=False,
        added_middle_edge='stable_W_layer5_to_W_dist', mechanical_sensor_count=False)
    algebraic = dict(algebraic_identities_are_independent_trials=False, additional_eigensolves=0)
    if index != 3:
        algebraic['simultaneous_cyclic_relabel_observation_shard'] = 3
    if index != 0:
        algebraic['individual_weight_split_observation_shard'] = 0
    return dict(top=top, reference=reference, path_order_sensitivity=coverage, original_layer_order=original,
        whole_replication=replica, algebraic_checks=algebraic)


def run():
    if Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists():
        raise RuntimeError('canonical cwd and exclusive unused T0 EPA original destination required')
    result = candidates()
    if result is None:
        return dict(state='FOUR_T0_EPA_SHARDS_NOT_ALL_TERMINAL_NO_SESSION', scientific_acceptance=False)
    selected, config = result
    save('intent', dict(state='CONSUMED_BEFORE_SESSION', targets=[dict(task_id=task['id'], node=task['node'],
        omega_index=receipt['omega_index'], exit_status_path=task['exit_status_path'], exit_status_token=task['exit_status_token'],
        log_path=task['log_path']) for receipt, task in selected], files_per_task=1,
        bytes_per_file_max=MAX_FILE_BYTES, arrays_read=False, details_read=False, scientific_acceptance=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    originals = []
    with dispatch.shared.KeyObservationSession(keys) as session:
        for receipt, task in selected:
            index = receipt['omega_index']
            label = 'omega' + str(index)
            expected = expected_complete(index, task, config)
            save(label + '_intent', dict(state='CONSUMED_BEFORE_ORIGINAL_CAPTURE', task_id=task['id'], node=task['node'],
                exit_status_path=task['exit_status_path'], exit_status_token=task['exit_status_token'],
                log_path=task['log_path'], output=receipt['output']))
            command = dispatch.shared.transport.python_command(SOURCE, task['node'], task['id'], task['exit_status_path'],
                task['exit_status_token'], task['log_path'], receipt['output'], str(index), json.dumps(expected),
                environment={'PYTHONDONTWRITEBYTECODE': '1'})
            reply = session.node(task['node'], command, timeout=35)
            save(label + '_result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > MAX_RESPONSE_BYTES:
                raise RuntimeError('T0 EPA selected request incomplete; no later request or replay')
            observed = json.loads(reply.stdout)
            if (observed.get('task_id'), observed.get('node'), observed.get('omega_index'), observed.get('uid'), observed.get('gid'),
                    observed.get('exit_status_path'), observed.get('log_path'), observed.get('arrays_read'), observed.get('details_read'),
                    observed.get('original_exit_identity_matches')) != (
                    task['id'], task['node'], index, 1004, 1008, task['exit_status_path'], task['log_path'], False, False, True):
                raise RuntimeError('T0 EPA retained original task/exit/log/scope differs')
            fields = observed.get('original_exit', '').strip().split('\t')
            if (len(fields) != 3 or fields[2] != task['exit_status_token']
                    or int(fields[0]) != observed.get('original_exit_code')):
                raise RuntimeError('T0 EPA retained original exit/token differs')
            if observed['original_exit_code'] != 0:
                save(label + '_failure', observed)
                raise RuntimeError('T0 EPA original exit nonzero; preserve and stop later requests')
            if observed.get('state') != 'T0_EPA_SMALL_ORIGINAL_CAPTURED_ONLY':
                raise RuntimeError('T0 EPA original small-file state differs')
            body = base64.b64decode(observed['data_base64'], validate=True)
            if (not 0 < len(body) <= MAX_FILE_BYTES or len(body) != observed['bytes']
                    or observed['remote_path'] != receipt['output'] + '/complete.json'):
                raise RuntimeError('T0 EPA original bounded bytes/path differs')
            directory = DESTINATION / label
            directory.mkdir(parents=True)
            path = directory / 'complete.json'
            with path.open('xb') as stream:
                stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError('T0 EPA first original byte comparison differs')
            originals.append(dict(omega_index=index, omega=receipt['omega'], task_id=task['id'], node=task['node'], bytes=len(body),
                local_path=str(path.relative_to(dispatch.LOCAL)).replace('\\', '/'), first_copy_bytes_compared=True))
    report = dict(state='FOUR_T0_EPA_FIRST_SMALL_ORIGINALS_COPIED_PENDING_ACCEPTANCE', originals=originals,
        bytes=sum(row['bytes'] for row in originals), arrays_read=False, details_read=False, scientific_acceptance=False)
    save('disposition', report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ['--execute']:
            raise RuntimeError('explicit new four-shard T0 EPA original scope execute required')
        report = run()
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_T0_EPA_READBACK_NO_LATER_REQUEST_OR_REPLAY', error_type=type(exc).__name__, error=str(exc))
        save('failure_disposition', report)
    finally:
        for name in dispatch.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
