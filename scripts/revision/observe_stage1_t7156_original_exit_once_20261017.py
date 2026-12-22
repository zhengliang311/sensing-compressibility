"""Qualify only t7156's tiny interface fixture with one original-exit read."""
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'logs/stage1_t7156_original_exit_20261017_r1'
RECEIPT = 'logs/stage1_supported_count_postsolve_fixture_dispatch_20261017_r3.receipt.json'
LOG = 'logs/stage1_t7156_postsolve_fixture_small_log_20261017_r1.json'
QUALIFICATION = 'logs/stage1_t7156_postsolve_fixture_qualified_20261017_r1.json'
SIGNATURE = 'sensing-compressibility/supported-count-postsolve-fixture-cpu-20261017-r3'
SOURCE = r'''
import json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node004',1004,1008):
    raise RuntimeError('postsolve fixture original-exit node/account differs')
path=pathlib.Path(sys.argv[1]);token=sys.argv[2]
if path.stat().st_size>4096:raise RuntimeError('original exit exceeds4096B bound')
fields=path.read_text().strip().split('\t')
if len(fields)!=3:raise RuntimeError('original exit format differs')
matched=fields[2]==token
if not matched or int(fields[0])!=0:raise RuntimeError('original exit identity or success differs')
print(json.dumps(dict(task_id='t7156',node='node004',uid=1004,gid=1008,
    original_exit_code=int(fields[0]),original_finished_epoch=float(fields[1]),
    original_exit_identity_matches=matched,scientific_data_read=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')


def retained_fixture_result():
    capture = json.loads((ROOT / LOG).read_text())
    texts = [block['text'] for block in capture['content'] if block['type'] == 'text']
    if capture.get('isError') is not False or len(texts) != 1:
        raise RuntimeError('sole retained t7156 log capture differs')
    log = json.loads(texts[0])
    if (log.get('ok'), log.get('id'), log.get('status'), log.get('node'), log.get('error')) != (
            True, 't7156', 'done', 'node004', ''):
        raise RuntimeError('retained t7156 log task/node/completion differs')
    # json.loads(text) already decoded the retained tail into its two JSON lines.
    # Split those lines directly; require precisely the two original events.
    lines = log['tail'].splitlines()
    if len(lines) != 2:
        raise RuntimeError('retained fixture log must contain its unique two JSON lines')
    event, result = (json.loads(line) for line in lines)
    if event != dict(event='new_count_fixture_postsolve_before_extraction', partition=0,
                     analytically_known_expected_count=12, conditional_inertia_derived_interval_count=12):
        raise RuntimeError('postsolve fixture count event differs')
    expected = dict(state='NEW_POSTSOLVE_COUNT_FIXTURE_PASS', task_id='t7156', node='node004',
        uid=1004, gid=1008, fixture_only=True, scientific_acceptance=False,
        project_scientific_data_read=False, interval=[.401, .449], expected_count=12,
        conditional_inertia_derived_interval_count=12, n_eigenpairs=12, converged_reason=1,
        count_captured_after_solve_before_extraction=True, count_captured_before_solve=False,
        absolute_endpoint_inertias_observed=False, returned_count_vector_destroyed=True,
        final_nconv_is_not_an_independent_count_witness=True, tol=1e-9, residual_limit=1e-7,
        runtime=dict(python='3.10.14', numpy='2.1.3', petsc=[3,14,0], slepc=[3,14,2]),
        count_source_provenance_record='logs/sensing_parallel_prerequisites_observation_20261017_r1.supported_count_semantics_result.json',
        count_semantics_review_record='logs/stage1_supported_count_postsolve_fixture_independent_review_20261017_r3.json')
    if any(result.get(key) != value for key, value in expected.items()):
        raise RuntimeError('retained successful tiny fixture fields differ')
    for key, limit in (('eigenvalue_max_abs_difference', 1e-9),
                       ('reported_relative_residual_max', 1e-7),
                       ('recomputed_relative_residual_max', 1e-7)):
        value = result.get(key)
        if not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= limit:
            raise RuntimeError('retained tiny fixture numerical comparison failed: ' + key)
    resources = result.get('resources', {})
    if (resources.get('address_space_limit_bytes') != 1073741824
            or resources.get('physical_cpu_request') != 1
            or len(resources.get('affinity', [])) != 1
            or resources.get('mem_available_kib', 0) < 1048576):
        raise RuntimeError('retained tiny fixture one-CPU/1GiB resource binding differs')
    return event, result


def main():
    report = dict(state='NEW_POSTSOLVE_FIXTURE_ORIGINAL_EXIT_PENDING', scientific_acceptance=False)
    code = 2
    try:
        if Path.cwd().resolve() != ROOT.resolve():
            raise RuntimeError('canonical cwd required')
        receipt = json.loads((ROOT / RECEIPT).read_text())
        if (receipt.get('state'), receipt.get('task_id'), receipt.get('signature'),
                receipt.get('fixture_only'), receipt.get('project_scientific_data_read')) != (
                'SUBMITTED_NEW_POSTSOLVE_FIXTURE_ONLY', 't7156', SIGNATURE, True, False):
            raise RuntimeError('sole new r3 fixture receipt differs')
        queue = json.loads(Path(r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json').read_text())
        matches = [item for item in queue['tasks'] if item.get('id') == receipt['task_id']]
        if len(matches) != 1:
            raise RuntimeError('sole new fixture queue task missing')
        task = matches[0]
        if (task.get('node'), task.get('signature'), task.get('status'), task.get('exit_code')) != (
                'node004', SIGNATURE, 'done', 0):
            raise RuntimeError('new fixture queue task/node/terminal state differs')
        event, fixture = retained_fixture_result()
        save('intent', dict(state='NEW_EXACT_EXIT_READ_CONSUMED_BEFORE_SESSION',
                            task_id='t7156', node='node004', source_receipt=RECEIPT, fixture_only=True))
        keys = {label: Path(r'C:\Users\Liang\.ssh\id_ed25519') for label in ('GPU2','GPU1','311linux','HPC')}
        with KeyObservationSession(keys) as connection:
            result = connection.node('node004', transport.python_command(SOURCE,
                task['exit_status_path'], task['exit_status_token'],
                environment={'PYTHONDONTWRITEBYTECODE':'1'}), timeout=45)
            save('result', dict(selected_gateway=connection.selected_gateway, stdout=result.stdout,
                               stderr=result.stderr, returncode=result.returncode))
            if result.returncode or result.stderr or len(result.stdout.encode()) > 4096:
                raise RuntimeError('original exit incomplete; stop all further remote action')
            observed = json.loads(result.stdout)
            if (observed.get('task_id'), observed.get('node'), observed.get('uid'), observed.get('gid'),
                    observed.get('original_exit_code'), observed.get('original_exit_identity_matches'),
                    observed.get('scientific_data_read')) != ('t7156', 'node004', 1004, 1008, 0, True, False):
                raise RuntimeError('original postsolve fixture exit differs')
        report.update(state='SOFTWARE_ONLY_ACCEPTED_POSTSOLVE_COUNT_FIXTURE', task_id='t7156',
            node='node004', fixture_only=True, original_exit_code=0, original_exit_identity_matches=True,
            project_scientific_data_read=False, original_log=LOG, source_receipt=RECEIPT,
            original_exit_capture=BASE.relative_to(ROOT).as_posix() + '.result.json',
            original_exit_evidence_kind='Small original exit-file content retained in Result, not a copied file',
            postsolve_count_event=event, fixture_result=fixture, original_task_and_observation_retired=True,
            count_interpretation='Postsolve sr.numEigs is conditionally inertia-derived under recorded source semantics; not independent of nconv',
            absolute_endpoint_inertias_observed=False, long_reference_execution_authorized=False,
            static_stage1='17/18', formal_stage2='0/18')
        with (ROOT / QUALIFICATION).open('x', encoding='utf-8') as stream:
            json.dump(report, stream, sort_keys=True)
            stream.write('\n')
        code = 0
    except Exception as exc:
        report.update(state='HOLD_POSTSOLVE_FIXTURE_EXIT_NO_FURTHER_REMOTE_ACTION_OR_REPLAY',
                      error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save('disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    sys.exit(main())
