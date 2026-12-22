"""First terminal original for the sole new PeMS L0 fixed-K33 held diagnostic."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_pems_l0_fixed_basis_held_once_20261018 as dispatch
import pull_hpc_files_nonoverwriting as pull

BASE = dispatch.LOCAL / 'logs/stage1b_pems_l0_fixed_basis_held_readback_20261018_r1'
DESTINATION = 'logs/stage1b_pems_l0_fixed_basis_held_originals_20261018_r1'
SOURCE = r'''
import base64,hashlib,json,os,pathlib,socket,sys
node,task,exit_name,token,log_name=sys.argv[1:6]
if node not in tuple('node%03d'%i for i in range(1,7)) or not(task.startswith('t') and task[1:].isdigit()):
    raise RuntimeError('new PeMS held original task/node differs')
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new PeMS held original account differs')
with pathlib.Path(exit_name).open('rb') as stream:exit_raw=stream.read(4097)
if not 0<len(exit_raw)<=4096:raise RuntimeError('new PeMS held original exit absent/oversized')
fields=exit_raw.decode('utf-8').strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('new PeMS held original launch token differs')
code=int(fields[0]);finished=float(fields[1])
root='/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2'
output=root+'/data/stage1b_pems_l0_fixed_basis_held_20261018_r1'
report=dict(task=task,node=node,uid=1004,gid=1008,original_exit_code=code,original_exit_identity_matches=True,
 original_finished_epoch=finished,output=output,arrays_or_future_payloads_read=False,scientific_acceptance=False)
if code:
    tail=dict(path=log_name,exists=False,bytes=None,tail='',stdout_stderr_combined=True)
    if log_name:
        try:
            with pathlib.Path(log_name).open('rb') as stream:
                stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));body=stream.read(4096)
            tail.update(exists=True,bytes=size,tail=body.decode('utf-8','replace'))
        except FileNotFoundError:pass
    report.update(state='FAILED_NEW_PEMS_HELD_ORIGINAL_EXIT_AND_LOG_ONLY',combined_log_tail=tail)
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:raw=stream.read(16385)
    if not 0<len(raw)<=16384:raise RuntimeError('new PeMS held complete exceeds16KiB')
    value=json.loads(raw)
    if (value.get('schema'),value.get('state'),value.get('view'),value.get('scheduler_task_id'),value.get('node'),value.get('uid'),value.get('gid'))!=(
      'stage1b_pems_l0_fixed_basis_held_20261018_r1','FIXED_BASIS_HELD_OPERATIONAL_INPUT_DIAGNOSTIC_PUBLISHED_ONLY','train1w_hold1w',task,node,1004,1008):
        raise RuntimeError('new PeMS held complete identity differs')
    graph=root+'/data/stage1b_pems_l0_training_graph_20261018_r1__train1w_hold1w'
    source=root+'/data/stage1b_pems_d4_us101_training_boundary_20261018_r1/train1w_hold1w'
    bindings=dict(scale_id='pems_d4_us101_L0',source_unit='vehicles_per_5_minute_reporting_interval',
      model_input_unit='log1p_of_vehicles_per_5_minute_reporting_interval',fixed_K=33,physical_nodes=320,
      supplied_basis_columns=320,held_rows=2016,sampling_minutes=5,original_fitting_graph_task='t8514',
      original_graph_complete=graph+'/complete.json',centering='subtract_existing_fitted_analysis_center_log1p_only',
      energy_signal='fitting_observed_median_filled_log1p_minus_fitting_analysis_mean_scale_ones',
      held_filling='existing_fitting_observed_log1p_median',normalization='none_scale_ones',
      shared_scoring_math_source=root+'/code_snapshots/stage1b_epa_fixed_basis_held_operational_20261017_r1/stage1b_epa_fixed_basis_held_operational_20261017.py')
    if any(value.get(key)!=wanted for key,wanted in bindings.items()):raise RuntimeError('new PeMS held rank/domain/source binding differs')
    expected_inputs=dict(held_target_flow=source+'/held_training_target_flow.npy',
      original_observation_mask=source+'/held_training_observed.npy',held_timestamps=source+'/held_training_timestamps_us.npy',
      source_detector_ids=source+'/detector_ids.npy',fitted_detector_ids=graph+'/detector_ids.npy',basis=graph+'/node_basis.npy',
      fitted_log1p_impute=graph+'/fitting_impute_log1p.npy',fitted_analysis_center_log1p=graph+'/analysis_center_log1p.npy')
    if value.get('input_paths')!=expected_inputs:raise RuntimeError('new PeMS held original input paths differ')
    if any(value.get(key) is not False for key in ('basis_refit','K_reselected','held_mean_reestimated',
      'raw_latent_signal_energy_claimed','confidence_interval_or_random_control','complete_stage1b_mechanism',
      'detector_quantity_or_service_performance','old_graph_scientific_acceptance_repeated','validation_or_future_read',
      'boundary_z_used','cohort_refiltered_on_held')):raise RuntimeError('new PeMS held diagnostic-only scope differs')
    report.update(state='NEW_PEMS_HELD_ORIGINAL_COMPLETE_CAPTURED_ONLY',remote_path=str(path),bytes=len(raw),
      sha256=hashlib.sha256(raw).hexdigest(),data_base64=base64.b64encode(raw).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode('utf-8'))>32768:raise RuntimeError('new PeMS held response exceeds32KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def candidate():
    receipt = json.loads(Path(str(dispatch.BASE) + '.receipt.json').read_text(encoding='utf-8'))
    if (receipt.get('state'), receipt.get('output'), receipt.get('signature'), receipt.get('fixed_K'), receipt.get('physical_nodes')) != (
            'PEMS_L0_FIXED_HELD_SUBMITTED_ONLY', dispatch.OUTPUT, dispatch.SIGNATURE, 33, 320):
        raise RuntimeError('sole new PeMS held receipt differs')
    task_id = receipt['task_id']
    prepared = json.loads(Path(str(dispatch.BASE) + '.prepared.json').read_text(encoding='utf-8'))
    queue = json.loads((dispatch.STATE / 'queue.json').read_text(encoding='utf-8'))
    matches = [task for task in queue['tasks'] if task.get('id') == task_id]
    if not matches:
        with (dispatch.STATE / 'queue_archive.jsonl').open(encoding='utf-8') as archive:
            for line in archive:
                if task_id not in line:
                    continue
                record = json.loads(line)
                if record.get('id') == task_id:
                    matches.append(record)
    if len(matches) != 1:
        raise RuntimeError('exact sole new PeMS held task unavailable')
    task = matches[0]
    if (task.get('signature'), task.get('cwd'), task.get('cmd')) != (
            dispatch.SIGNATURE, dispatch.ROOT, prepared['task']['command']):
        raise RuntimeError('original new PeMS held signature/root/command differs')
    if task.get('status') not in ('done', 'failed'):
        return None
    if task.get('node') not in prepared['task']['allowed_nodes'] or not task.get('exit_status_path') or not task.get('exit_status_token'):
        raise RuntimeError('original new PeMS held node/launch identity absent')
    return task


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    report, code = dict(state='NEW_PEMS_HELD_ORIGINAL_PENDING', scientific_acceptance=False), 2
    try:
        if not args.execute:
            print(json.dumps(dict(state='LOCAL_PEMS_L0_HELD_TERMINAL_SCOPE_ONLY', destination=DESTINATION,
                original_bytes_max=16384, response_bytes_max=32768, failed_combined_log_tail_bytes=4096, remote_requests=0)))
            return 0
        if Path.cwd().resolve() != dispatch.LOCAL.resolve() or (dispatch.LOCAL / DESTINATION).exists():
            raise RuntimeError('canonical cwd and new held original destination required')
        task = candidate()
        if task is None:
            print(json.dumps(dict(state='LOCAL_PEMS_HELD_NOT_TERMINAL_NO_INTENT_OR_SESSION')))
            return 2
        save('intent', dict(state='CONSUMED_BEFORE_SESSION', task=task['id'], node=task['node'],
            output=dispatch.OUTPUT, destination=DESTINATION, only_original='complete.json'))
        keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
        with dispatch.KeyObservationSession(keys) as session:
            command = dispatch.transport.python_command(SOURCE, task['node'], task['id'], task['exit_status_path'],
                task['exit_status_token'], task.get('log_path') or '', environment={'PYTHONDONTWRITEBYTECODE': '1'})
            reply = session.node(task['node'], command, timeout=45)
            save('result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode('utf-8')) > 32768:
                raise RuntimeError('new PeMS held terminal request incomplete; no further remote action/replay')
            observed = json.loads(reply.stdout)
            if (observed.get('task'), observed.get('node'), observed.get('uid'), observed.get('gid'), observed.get('output'),
                observed.get('original_exit_identity_matches'), observed.get('arrays_or_future_payloads_read')) != (
                    task['id'], task['node'], 1004, 1008, dispatch.OUTPUT, True, False):
                raise RuntimeError('new PeMS held retained original scope differs')
            if observed['original_exit_code']:
                if observed.get('state') != 'FAILED_NEW_PEMS_HELD_ORIGINAL_EXIT_AND_LOG_ONLY':
                    raise RuntimeError('new PeMS held failure capture scope differs')
                report.update(state='FAILED_NEW_PEMS_HELD_EXIT_AND_LOG_RETAINED_ONLY', observation=observed)
            else:
                if (observed.get('state'), observed.get('remote_path')) != ('NEW_PEMS_HELD_ORIGINAL_COMPLETE_CAPTURED_ONLY', dispatch.OUTPUT + '/complete.json'):
                    raise RuntimeError('new PeMS held original publication path differs')
                raw = base64.b64decode(observed['data_base64'], validate=True)
                if not 0 < len(raw) <= 16384 or len(raw) != observed['bytes']:
                    raise RuntimeError('new PeMS held original transfer byte count differs')
                spec = pull.make_spec(remote_path=observed['remote_path'], local_path=DESTINATION + '/complete.json',
                    expected_sha256=observed['sha256'], expected_bytes=len(raw), repo_root=dispatch.LOCAL,
                    origin='new PeMS L0 fixed-basis held original through sole exact-node SSH response')
                temporary = pull.create_owned_temp(spec.local_path, dispatch.LOCAL)
                try:
                    with temporary.open('wb') as stream:
                        stream.write(raw)
                    pull.verify_download(temporary, spec, len(raw))
                    pull.install_exclusively(temporary, spec, dispatch.LOCAL)
                finally:
                    temporary.unlink(missing_ok=True)
                report.update(state='ONE_NEW_PEMS_HELD_ORIGINAL_FIRST_COPY_BYTE_VERIFIED_ONLY', task=task['id'],
                    node=task['node'], destination=DESTINATION, original_exit_code=0, original_files=1, original_bytes=len(raw))
        code = 0
    except Exception as exc:
        report.update(state='HOLD_NO_FURTHER_REMOTE_OR_COPY_ACTION_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in dispatch.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save('disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    sys.exit(main())
