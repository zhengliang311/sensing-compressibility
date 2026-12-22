"""First four own-family small summaries; no accepted-source copy or arrays."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_four_followup_scalars_once_20261031_r1 as control
from readback_tamu_neutral_export_once_20261028_r1 import SOURCE as PURE_SMALL_SOURCE

BASE = control.LOCAL / 'logs/stage1_v10k_four_followup_scalars_readback_20261031_r1'
DESTINATION = control.LOCAL / 'logs/stage1_v10k_four_followup_scalars_originals_20261031_r1'
CASES = tuple(control.worker.CASES)
SOURCE = (PURE_SMALL_SOURCE.replace('NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY', 'FOLLOWUP_SCALAR_ORIGINAL_FAILURE_LOG_ONLY')
    .replace('NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY', 'FOLLOWUP_SCALAR_SMALL_COMPLETE_CAPTURED_ONLY')
    .replace('cache_or_neutral_array_bodies_read', 'array_bodies_read').replace('32769', '16385').replace('32768', '16384'))
WAIT = 'FOUR_FOLLOWUPS_NOT_ALL_CACHED_TERMINAL_NO_SESSION'


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def bind_tasks(prepared, receipts, rows, config):
    items = prepared.get('tasks', []); nodes = items[0].get('allowed_nodes', []) if len(items) == 4 else []
    if (prepared.get('state') != 'FOUR_NEW_FOLLOWUP_SCALARS_PREPARED_NOT_SUBMITTED' or not nodes
            or len(nodes) != len(set(nodes)) or any(node not in control.NODES for node in nodes)
            or prepared.get('source_binding') != config or len(receipts) != 4
            or items != [control.task(key, nodes) for key in CASES]):
        raise RuntimeError('fixed four followup scalar preparation/coordinates/resources required')
    tasks=[receipt.get('task_id') for receipt in receipts]
    if len(set(tasks))!=4 or any(not isinstance(task,str) or control.re.fullmatch(r't\d+',task) is None for task in tasks):
        raise RuntimeError('four unique sole original task receipts required')
    bound = []
    for case, task, item, receipt in zip(CASES, tasks, items, receipts):
        if receipt != dict(item, state='NEW_SCALAR_FOLLOWUP_SUBMITTED_NOT_ACCEPTED', task_id=task, scientific_acceptance=False):
            raise RuntimeError('fixed scalar sole original receipt differs')
        row = rows[task]
        expected = dict(id=task, signature=item['signature'], cmd=item['command'], cwd=control.ROOT,
            cpu_cores=1, ram_mb=1024, allowed_nodes=nodes, max_auto_retry=0)
        if any(row.get(key) != value for key, value in expected.items()):
            raise RuntimeError('fixed scalar exact cached task identity differs')
        if row.get('status') not in ('done', 'failed'):
            return None
        if (row.get('node') not in nodes or type(row.get('exit_code')) is not int
                or (row['status'] == 'done') != (row['exit_code'] == 0)
                or any(not isinstance(row.get(key), str) or not row[key] for key in ('exit_status_path', 'exit_status_token', 'log_path'))):
            raise RuntimeError('fixed scalar original terminal node/exit/token/log required')
        bound.append((case, item, row))
    return bound


def expected_complete(config, case, row):
    return dict(schema=control.NAME,state='FOUR_FOLLOWUP_SCALAR_ACTION_FINISHED',case=case,
        scheduler_task_id=row['id'],node=row['node'],uid=1004,gid=1008,
        runtime=dict(python='3.10.14',numpy='2.1.3'),original_scalar_files=config['files'][case],
        original_sources=config['helpers'],scalar_fields_read=['eigenvalues','modal_energy'],
        arrays_returned_to_local=False,residual_validator_or_eigensolver_run=False,accepted_child_revalidation=False,
        settled_matches_recomputed=False,new_hashes=False,scientific_acceptance=False,full_stage1_or_energy_promoted=False,
        exit_zero_means_action_executed_not_scientific_acceptance=True)


def original_exit_identity(observed, row):
    fields = observed.get('original_exit', '').strip().split('\t')
    if (len(fields) != 3 or fields[2] != row['exit_status_token'] or int(fields[0]) != row['exit_code']
            or not math.isfinite(float(fields[1])) or float(fields[1]) <= 0
            or (observed.get('task_id'), observed.get('node'), observed.get('uid'), observed.get('gid'),
                observed.get('original_exit_code'), observed.get('original_exit_token_matches'), observed.get('array_bodies_read')) != (
                row['id'], row['node'], 1004, 1008, row['exit_code'], True, False)):
        raise RuntimeError('fixed scalar original exit/token/scope differs')


def decode_complete(observed, row, item, wanted):
    original_exit_identity(observed, row)
    if (observed.get('state') != 'FOLLOWUP_SCALAR_SMALL_COMPLETE_CAPTURED_ONLY' or row['exit_code'] != 0
            or observed.get('remote_path') != item['output'] + '/complete.json'):
        raise RuntimeError('fixed scalar original complete path/state differs')
    body = base64.b64decode(observed['data_base64'], validate=True)
    if len(body) != observed.get('bytes') or not 0 < len(body) <= 16384:
        raise RuntimeError('fixed scalar original complete byte bound differs')
    value = json.loads(body)
    if any(type(value.get(key)) is not type(expected) or value[key] != expected for key, expected in wanted.items()):
        raise RuntimeError('fixed scalar embedded identity/settings/scope differs')
    result=value.get('result');resources=value.get('start_resources',{})
    if not isinstance(result,dict) or (resources.get('cpu'),resources.get('virtual_limit_bytes'))!=(1,1073741824):
        raise RuntimeError('new followup scalar result/resources absent')
    if wanted['case']=='seq14_modal_diagnostic':
        if result.get('comparison_passed') is not None or result.get('diagnostic_only') is not True or result.get('original_modal_disagreement_hold_remains') is not True:
            raise RuntimeError('seq14 must remain diagnostic only with original hold')
    elif type(result.get('comparison_passed')) is not bool:
        raise RuntimeError('new scalar comparison outcome missing')
    return body, value


def execute():
    if Path.cwd().resolve() != control.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE) + '.intent.json').exists():
        raise RuntimeError('canonical cwd and unused first fixed-four followup scalar collector required')
    prepared = control.read_record(Path(str(control.BASE) + '.prepared.json').relative_to(control.LOCAL))
    receipts = control.read_record(Path(str(control.BASE) + '.receipts.json').relative_to(control.LOCAL))
    config = control.read_record(control.CONFIG.relative_to(control.LOCAL))
    control.worker.validate_binding(config, control.contract)
    tasks=[row.get('task_id') for row in receipts]
    bound = bind_tasks(prepared, receipts, control.records.exact_queue_records(tasks), config)
    if bound is None:
        return dict(state=WAIT, remote_requests=0, scientific_acceptance=False)
    save('intent', dict(state='CONSUMED_BEFORE_FIXED_FOUR_FOLLOWUP_TERMINAL_SESSION', tasks=tasks,
        maximum_original_exit_bytes=4096, maximum_complete_bytes=16384, maximum_failure_log_bytes=4096,
        arrays_read=False, scientific_execution=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    originals = []
    with control.access.KeyObservationSession(keys) as session:
        for case, item, row in bound:
            wanted = expected_complete(config, case, row)
            command = control.access.transport.python_command(SOURCE, row['node'], row['id'], row['exit_status_path'],
                row['exit_status_token'], row['log_path'], item['output'], str(row['exit_code']), json.dumps(wanted, sort_keys=True),
                environment={'PYTHONDONTWRITEBYTECODE': '1'})
            reply = session.node(row['node'], command, timeout=35)
            save(row['id'] + '_result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
                raise RuntimeError('selected scalar request incomplete; no later request/reconnect/replay')
            observed = json.loads(reply.stdout); original_exit_identity(observed, row)
            if observed.get('state') == 'FOLLOWUP_SCALAR_ORIGINAL_FAILURE_LOG_ONLY':
                if not row['exit_code']:
                    raise RuntimeError('fixed scalar failure contradicts original zero exit')
                save(row['id'] + '_original_failure', observed)
                return dict(state='HOLD_SCALAR_ORIGINAL_EXECUTION_FAILURE_NO_LATER_REQUEST', task_id=row['id'],
                    original_failure=observed, prior_originals=originals, scientific_acceptance=False)
            body, value = decode_complete(observed, row, item, wanted)
            if not DESTINATION.exists():
                DESTINATION.mkdir()
            destination = DESTINATION / (case + '.complete.json')
            with destination.open('xb') as stream:
                stream.write(body)
            if destination.read_bytes() != body:
                raise RuntimeError('fixed scalar first-copy byte comparison differs; no recovery replay')
            record = dict(case=case, task_id=row['id'], node=row['node'], original_exit=observed['original_exit'],
                original_exit_code=0, original_exit_token_matches=True, original=str(destination.relative_to(control.LOCAL)).replace('\\', '/'),
                remote_path=item['output'] + '/complete.json', bytes=len(body), first_copy_bytes_compared=True,
                comparison_reported_passed=value['result']['comparison_passed'],
                comparison_disposition=('DIAGNOSTIC_ONLY_HOLD_UNCHANGED' if case=='seq14_modal_diagnostic' else
                    'PENDING_FOCUSED_ACCEPTANCE' if value['result']['comparison_passed'] else 'REPORTED_DISAGREEMENT_HOLD'),
                scientific_acceptance=False)
            save(row['id'] + '_copy', record); originals.append(record)
    disagreement = any(row['comparison_reported_passed'] is False for row in originals)
    return dict(state='FOUR_FOLLOWUP_ORIGINALS_FIRST_COPIED_DISAGREEMENT_HOLD_PENDING_INTERPRETATION' if disagreement
            else 'FOUR_FOLLOWUP_ORIGINALS_FIRST_COPIED_PENDING_MAIN_AND_INDEPENDENT_INTERPRETATION', originals=originals,
        original_files=len(originals), original_bytes=sum(row['bytes'] for row in originals),
        any_comparison_disagreement=disagreement,
        arrays_read=False, scientific_acceptance=False, upper_ready_or_submitted=False, parent_full_stage1_or_energy_promoted=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--execute', action='store_true'); args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state='FIXED_FOUR_FOLLOWUP_COLLECTOR_PREPARED_ONLY', remote_requests=0))); return 0
    code = 2
    try:
        report = execute()
        if report.get('state') != 'HOLD_SCALAR_ORIGINAL_EXECUTION_FAILURE_NO_LATER_REQUEST':
            code = 0
    except Exception as exc:
        report = dict(state='HOLD_FOUR_FOLLOWUP_TERMINAL_NO_LATER_REMOTE_OR_REPLAY', error_type=type(exc).__name__,
            error=str(exc), scientific_acceptance=False)
    finally:
        for name in control.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report.get('state') != WAIT:
        save('disposition', report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__':
    raise SystemExit(main())
