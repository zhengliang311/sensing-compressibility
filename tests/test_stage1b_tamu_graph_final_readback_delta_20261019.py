"""Only new finalizer-collector admission/composition; no TAMU numerical tests."""
import ast
from pathlib import Path
import sys
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import readback_stage1b_tamu_load_training_graph_final_once_20261019 as collector


def actual_shape_fixture(status='done'):
    dispatch = collector.dispatch
    tasks = [dispatch.task_description(view, ['node001']) for view in collector.VIEWS]
    receipts = [dict(task, state='NEW_TAMU_GRAPH_TASK_SUBMITTED_ONLY', task_id='t'+str(20001+i),
                     scientific_acceptance=False) for i, task in enumerate(tasks)]
    view = next(iter(collector.VIEWS))
    records = {'prepared_merges': dict(state='THREE_DEPENDENT_TAMU_GRAPH_MERGES_PREPARED_NOT_SUBMITTED',
        predecessors=270, capacity_reserved=False, tasks=tasks), 'merge_receipts': receipts,
        'merge_'+view+'_receipt': receipts[0]}
    queued = dict(id=receipts[0]['task_id'], signature=tasks[0]['signature'], cwd=dispatch.ROOT,
        cmd=tasks[0]['command'], node='node001', status=status, exit_code=0 if status=='done' else None,
        exit_status_path='/tmp/new_fixture_exit', exit_status_token='fixture-only-not-real')
    return view, records, queued


def test_missing_actual_receipt_and_nonterminal_leave_identity_and_session_unconsumed():
    view, records, queued = actual_shape_fixture('running')
    with patch.object(Path, 'is_file', return_value=False), patch.object(collector.dispatch, 'load') as load, \
            patch.object(collector, 'save') as save, patch.object(collector.dispatch.access, 'KeyObservationSession') as session:
        assert collector.main(['--view', view, '--execute']) == 2
        load.assert_not_called(); save.assert_not_called(); session.assert_not_called()
    with patch.object(Path, 'is_file', return_value=True), patch.object(collector.dispatch, 'load', side_effect=records.__getitem__), \
            patch.object(collector.dispatch, 'exact_queue_records', return_value={queued['id']:queued}), \
            patch.object(collector, 'save') as save, patch.object(collector.dispatch.access, 'KeyObservationSession') as session:
        assert collector.main(['--view', view, '--execute']) == 2
        save.assert_not_called(); session.assert_not_called()


def test_actual_sole_receipt_aggregate_and_prepared_command_bind_before_remote_use():
    view, records, queued = actual_shape_fixture()
    with patch.object(Path, 'is_file', return_value=True), patch.object(collector.dispatch, 'load', side_effect=records.__getitem__), \
            patch.object(collector.dispatch, 'exact_queue_records', return_value={queued['id']:queued}):
        assert collector.candidate(view) == (queued, 'EXACT_TERMINAL_CANDIDATE_ONLY')
        queued['cmd'] += ' --wrong-phase'
        with pytest.raises(RuntimeError, match='signature/root/command'):
            collector.candidate(view)
    ast.parse(Path(collector.__file__).read_text(encoding='utf-8'), feature_version=(3, 10))
    tree = ast.parse(collector.SOURCE, feature_version=(3, 10))
    imports = {item.name for node in ast.walk(tree) if isinstance(node, ast.Import) for item in node.names}
    assert imports == {'base64','hashlib','json','os','pathlib','socket','sys'}
    assert '32769' in collector.SOURCE and '65536' in collector.SOURCE and 'stream.read(4096)' in collector.SOURCE
    assert 'np.load' not in collector.SOURCE and 'numpy' not in collector.SOURCE
