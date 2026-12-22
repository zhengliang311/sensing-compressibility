"""One original-lane, data-free build/binding observation; no build or science."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as protocol
import prepare_submit_stage1_v10k_seq20_lower2_verifiedfirst_once_20261101_r1 as numerical_protocol
import stage1_v10k_seq8_inner_true_residual_build_facts_20261107_r1 as query

BASE = protocol.LOCAL / ('logs/' + query.NAME)
CONTROLLER = 'scripts/revision/observe_stage1_v10k_seq8_inner_true_residual_build_facts_once_20261107_r1.py'
QUERY = 'scripts/revision/' + query.NAME + '.py'
REVIEW = 'logs/' + query.NAME + '_source_bundle_independent_review.json'
WORKORDER = 'logs/stage1_v10k_seq8_inner_true_residual_build_workorder_20261107_r1.json'
NODE = 'node002'
ENV = dict(numerical_protocol.ENV, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
NO_ACTION_FIELDS = ('original_C_bodies_reread', 'precision_or_count_semantics_requeried',
    'EPS_PC_matrix_constructed', 'setup_solve_factorization', 'scientific_arrays_read',
    'compiler_or_configure_invoked', 'source_copied_or_modified', 'new_path_probed_or_created',
    'new_library_installed_or_bound', 'effective_factor_backend_observed')


def read(relative):
    return json.loads((protocol.LOCAL / relative).read_text(encoding='utf-8'))


def save(suffix, value):
    with Path(str(BASE) + suffix + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def require_scope():
    review, work = read(REVIEW), read(WORKORDER)
    if (review.get('independent') != 'PASS' or review.get('reviewed_query') != QUERY
            or review.get('reviewed_controller') != CONTROLLER):
        raise RuntimeError('actual independent query/caller review required before Session')
    if (work.get('state') != 'DIRECT_HUMAN_METHOD_ROUTE_AUTHORIZED_LOCAL_BUILD_PLAN_ONLY'
            or work.get('human_authority', {}).get('new_method_direction_authorized') is not True
            or work.get('human_authority', {}).get('actual_release_before_build_and_binding_acceptance') is not False
            or work.get('next_single_data_free_query', {}).get('source') != QUERY + '::SOURCE'):
        raise RuntimeError('direct human method route and this data-free prerequisite scope required')
    if protocol.access.transport.REMOTE_PYTHON != query.PYTHON:
        raise RuntimeError('original numerical interpreter command binding differs')


def main():
    code = 2
    try:
        if Path.cwd().resolve() != protocol.LOCAL.resolve(): raise RuntimeError('canonical cwd required')
        require_scope()
        save('.intent', dict(state='SOLE_DATA_FREE_BUILD_FACTS_QUERY_CONSUMED', node=NODE,
            public_header=query.ORIGINAL_SOURCE + '/include/slepceps.h',
            already_observed_C_precision_count_requery=False, numerical_recovery_or_scheduler_action=False))
        with protocol.access.KeyObservationSession(protocol.keys()) as session:
            command = protocol.access.transport.python_command(query.SOURCE, NODE, environment=ENV)
            reply = session.node(NODE, command, timeout=45)
            save('.result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode:
            code = reply.returncode
            raise RuntimeError('selected data-free request failed; no later remote or replay')
        if reply.stderr or len(reply.stdout.encode('utf-8')) > 32768:
            raise RuntimeError('selected data-free request incomplete; no later remote or replay')
        value = json.loads(reply.stdout)
        if ((value.get('schema'), value.get('node'), value.get('uid'), value.get('gid')) != (query.NAME, NODE, 1004, 1008)
                or value.get('original_python_binding_matches') is not True
                or value.get('public_header', {}).get('path') != query.ORIGINAL_SOURCE + '/include/slepceps.h'
                or set(value.get('public_header', {}).get('declarations', {})) != {'EPSGetTrueResidual', 'EPSSetTrueResidual'}
                or any(value.get(key) is not False for key in NO_ACTION_FIELDS)):
            raise RuntimeError('new build-facts identity/scope incomplete; no later remote or replay')
        save('.observation', value)
        report = dict(state='NEW_DATA_FREE_BUILD_BINDING_FACTS_ONLY_NOT_BUILD_OR_RECOVERY', node=NODE,
            source_record='logs/' + query.NAME + '.observation.json',
            missing_public_declarations=[name for name, rows in value['public_header']['declarations'].items() if not rows],
            new_environment_build_or_solver_release=False, scientific_acceptance=False)
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in protocol.access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save('.disposition', report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
