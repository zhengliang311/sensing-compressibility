"""Only the new fixed-five diagnostic composition, with no real requests."""
import ast
import contextlib
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import capture_stage1b_tamu_five_row_failures_once_20261019 as capture


def fixture_records():
    records, tasks, receipts, descriptions = {}, {}, [], []
    for task_id,node,view,layer,start in capture.TARGETS:
        description = capture.dispatch.task_description(view,list(capture.NODE_ORDER),layer=layer,start=start)
        receipt = dict(description,state='NEW_TAMU_GRAPH_TASK_SUBMITTED_ONLY',task_id=task_id,scientific_acceptance=False)
        receipts.append(receipt); descriptions.append(description)
        records['row_'+description['key']+'_receipt'] = receipt
        tasks[task_id] = dict(id=task_id,status='failed',exit_code=1,node=node,cwd=capture.dispatch.ROOT,
            signature=description['signature'],cmd=description['command'],exit_status_path='/fixture/'+task_id+'.status',
            exit_status_token='fixture-only-not-real',log_path='/fixture/'+task_id+'.log')
    records.update(row_receipts=receipts,prepared_rows=dict(tasks=descriptions))
    return records,tasks


def session_mock():
    session = Mock(selected_gateway='GPU2')
    session.__enter__ = Mock(return_value=session)
    session.__exit__ = Mock(return_value=False)
    return session


def test_exact_receipt_binding_and_first_incomplete_node_stops_later_groups():
    records,tasks = fixture_records()
    with patch.object(capture.dispatch,'load',side_effect=records.__getitem__), \
            patch.object(capture.dispatch,'exact_queue_records',return_value=tasks):
        selected = capture.exact_failed_candidates()
        tasks['t9941']['cmd'] += ' --incorrect-command'
        with pytest.raises(RuntimeError,match='original command'):
            capture.exact_failed_candidates()
    session = session_mock()
    session.node.return_value = SimpleNamespace(returncode=1,stdout='fixture-incomplete',stderr='fixture')
    with patch.object(capture,'exact_failed_candidates',return_value=selected), \
            patch.object(capture.dispatch.access,'KeyObservationSession',return_value=session), \
            patch.object(capture,'save') as save:
        assert capture.main(['--execute']) == 2
    assert session.node.call_count == 1 and session.node.call_args.args[0] == 'node001'
    assert [call.args[0] for call in save.call_args_list] == ['intent','node001_result','disposition']
    ast.parse(Path(capture.__file__).read_text(encoding='utf-8'),feature_version=(3,10))
    ast.parse(capture.SOURCE,feature_version=(3,10))


def test_expected_task_exit1_is_successful_diagnostic_not_transport_failure():
    records,tasks = fixture_records()
    with patch.object(capture.dispatch,'load',side_effect=records.__getitem__), \
            patch.object(capture.dispatch,'exact_queue_records',return_value=tasks):
        selected = capture.exact_failed_candidates()
    replies=[]
    for node in capture.NODE_ORDER:
        jobs=[]
        for item in selected:
            if item['node']!=node:continue
            jobs.append(dict(task_id=item['task_id'],view=item['view'],layer=item['layer'],start=item['start'],
                original_exit_code=1,cache_expected_exit_code=1,exit_matches_cache=True,
                original_exit_token_matches=True,original_finished_epoch=123.,
                combined_log=dict(path=item['log_path'],exists=True,total_bytes=15,captured_bytes=15,
                                  tail='fixture failure',stdout_stderr_combined=True)))
        report=dict(state='EXACT_FIVE_ROW_FAILURE_GROUP_ORIGINAL_EXIT_AND_LOGS_ONLY',node=node,uid=1004,gid=1008,
            jobs=jobs,capture_complete=True,arrays_or_row_payloads_read=False,original_complete_or_prior_exit_read=False,
            scientific_acceptance=False,recovery_or_submission=False)
        replies.append(SimpleNamespace(returncode=0,stdout=json.dumps(report),stderr=''))
    session=session_mock();session.node.side_effect=replies
    with patch.object(capture,'exact_failed_candidates',return_value=selected), \
            patch.object(capture.dispatch.access,'KeyObservationSession',return_value=session), \
            patch.object(capture,'save') as save:
        assert capture.main(['--execute'])==0
    assert [call.args[0] for call in session.node.call_args_list] == list(capture.NODE_ORDER)
    final=save.call_args.args[1]
    assert final['state']=='FIVE_NEW_CACHED_FAILED_ROWS_ORIGINAL_EXITS_AND_BOUNDED_LOGS_RETAINED_ONLY'
    assert len(final['jobs'])==5 and all(job['original_exit_code']==1 for job in final['jobs'])


def test_matching_token_original_exit0_is_retained_as_cache_mismatch_not_acceptance():
    records,tasks=fixture_records()
    with patch.object(capture.dispatch,'load',side_effect=records.__getitem__), \
            patch.object(capture.dispatch,'exact_queue_records',return_value=tasks):
        selected=capture.exact_failed_candidates()
    items=[item for item in selected if item['node']=='node006']
    bodies={}
    for item in items:
        code=0 if item['task_id']=='t9942' else 1
        bodies[item['exit_status_path']]=f'{code}\t123\tfixture-only-not-real\n'.encode()
        bodies[item['log_path']]=b'fixture original combined log\n'
    def opened(path,*args,**kwargs):
        return io.BytesIO(bodies[path.as_posix()])
    output=io.StringIO()
    with patch('sys.argv',['fixture','node006',json.dumps(items)]), \
            patch('socket.gethostname',return_value='node006'), \
            patch('os.getuid',return_value=1004,create=True),patch('os.getgid',return_value=1008,create=True), \
            patch('pathlib.Path.open',new=opened),contextlib.redirect_stdout(output):
        exec(compile(capture.SOURCE,'<new-five-failure-source>','exec'),{})
    original=json.loads(output.getvalue())
    mismatch=next(item for item in original['jobs'] if item['task_id']=='t9942')
    assert (mismatch['original_exit_code'],mismatch['cache_expected_exit_code'],mismatch['exit_matches_cache'])==(0,1,False)
    assert original['capture_complete'] is True and original['scientific_acceptance'] is False
    replies=[]
    for node in capture.NODE_ORDER:
        report=dict(original,node=node,jobs=[dict(original['jobs'][0],task_id=item['task_id'],view=item['view'],
            layer=item['layer'],start=item['start'],original_exit_code=1,exit_matches_cache=True,
            combined_log=dict(original['jobs'][0]['combined_log'],path=item['log_path']))
            for item in selected if item['node']==node]) if node!='node006' else original
        replies.append(SimpleNamespace(returncode=0,stdout=json.dumps(report),stderr=''))
    session=session_mock();session.node.side_effect=replies
    with patch.object(capture,'exact_failed_candidates',return_value=selected), \
            patch.object(capture.dispatch.access,'KeyObservationSession',return_value=session),patch.object(capture,'save') as save:
        assert capture.main(['--execute'])==0
    final=save.call_args.args[1]
    assert len(final['jobs'])==5 and next(item for item in final['jobs'] if item['task_id']=='t9942')['exit_matches_cache'] is False
    assert final['scientific_acceptance'] is False and final['recovery_or_submission'] is False
    ast.parse(Path(capture.__file__).read_text(encoding='utf-8'),feature_version=(3,10))
    ast.parse(capture.SOURCE,feature_version=(3,10))
