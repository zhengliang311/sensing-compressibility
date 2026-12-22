"""One bounded software/source observation only; never a numerical recovery."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as protocol
import prepare_submit_stage1_v10k_seq20_lower2_verifiedfirst_once_20261101_r1 as numerical_protocol
import stage1_v10k_seq8_solver_capability_query_20261106_r1 as query

BASE = protocol.LOCAL / ('logs/' + query.NAME)
CONTROLLER = 'scripts/revision/observe_stage1_v10k_seq8_solver_capability_once_20261106_r1.py'
NODE = 'node002'
PYTHON = '/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
ENV = dict(numerical_protocol.ENV, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')


def save(suffix, value):
    with Path(str(BASE) + suffix + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def main():
    code = 2
    try:
        if Path.cwd().resolve() != protocol.LOCAL.resolve(): raise RuntimeError('canonical cwd required')
        source_review = json.loads(Path(str(BASE) + '_source_independent_review.json').read_text(encoding='utf-8'))
        controller_review = json.loads(Path(str(BASE) + '_controller_independent_review_r2.json').read_text(encoding='utf-8'))
        if (source_review.get('independent') != 'PASS' or controller_review.get('independent') != 'PASS'
                or controller_review.get('reviewed_controller') != CONTROLLER):
            raise RuntimeError('source and one-request controller review required')
        save('.intent', dict(state='SOLE_READ_ONLY_SOFTWARE_QUERY_CONSUMED', node=NODE,
            paths=list(query.SOURCE_PATHS), numerical_recovery_or_scheduler_action=False))
        with protocol.access.KeyObservationSession(protocol.keys()) as session:
            if protocol.access.transport.REMOTE_PYTHON != PYTHON:
                raise RuntimeError('original numerical interpreter binding differs')
            command = protocol.access.transport.python_command(query.SOURCE, NODE, environment=ENV)
            reply = session.node(NODE, command, timeout=45)
            save('.result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
            raise RuntimeError('selected read-only request failed/incomplete; no later remote or replay')
        value = json.loads(reply.stdout)
        if ((value.get('schema'), value.get('node'), value.get('uid'), value.get('gid')) != (query.NAME, NODE, 1004, 1008)
                or value.get('runtime') != dict(python='3.10.14', numpy='2.1.3', petsc=[3,14,0], slepc=[3,14,2])
                or [row.get('path') for row in value.get('source', [])] != list(query.SOURCE_PATHS)
                or any(row.get('source_windows_complete') is not True for row in value['source'])
                or any(value.get(key) is not False for key in ('effective_factor_backend_observed',
                    'EPS_or_PC_or_matrix_constructed', 'setup_solve_or_factorization', 'scientific_arrays_read',
                    'prior_count_semantics_rechecked', 'solver_or_runtime_changed', 'scientific_acceptance'))):
            raise RuntimeError('new query identity/scope incomplete; no later remote or replay')
        save('.observation', value)
        report = dict(state='NEW_SOFTWARE_SOURCE_OBSERVATION_ONLY_NOT_RECOVERY', node=NODE,
            source_record='logs/' + query.NAME + '.observation.json', scientific_acceptance=False)
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in protocol.access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save('.disposition', report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
