"""Capture original exits/logs for five exact new cached-failed rows."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as dispatch

BASE = dispatch.LOCAL / 'logs/stage1b_tamu_five_failed_rows_capture_20261019_r1'
TARGETS = (
    ('t10048', 'node001', 'train_janapr_hold_mayjun', 'mi', 450),
    ('t9989', 'node004', 'train_janfeb_hold_marapr', 'granger', 100),
    ('t9941', 'node006', 'train_janfeb_hold_marapr', 'mi', 50),
    ('t9942', 'node006', 'train_janfeb_hold_marapr', 'mi', 75),
    ('t10085', 'node006', 'train_janapr_hold_mayjun', 'granger', 0),
)
NODE_ORDER = ('node001', 'node004', 'node006')
SOURCE = r'''
import json,os,pathlib,socket,sys
node=sys.argv[1];items=json.loads(sys.argv[2])
allowed={'node001':[('t10048','train_janapr_hold_mayjun','mi',450)],
 'node004':[('t9989','train_janfeb_hold_marapr','granger',100)],
 'node006':[('t9941','train_janfeb_hold_marapr','mi',50),('t9942','train_janfeb_hold_marapr','mi',75),('t10085','train_janapr_hold_mayjun','granger',0)]}
if node not in allowed or [(i['task_id'],i['view'],i['layer'],i['start']) for i in items]!=allowed[node]:
    raise RuntimeError('exact five failed TAMU row scope differs')
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('failed row original node/account differs')
observed=[]
for item in items:
    with pathlib.Path(item['exit_status_path']).open('rb') as stream:raw=stream.read(4097)
    if not 0<len(raw)<=4096:raise RuntimeError('failed row original exit absent/oversized')
    fields=raw.decode('utf-8').strip().split('\t')
    if len(fields)!=3 or fields[2]!=item['exit_status_token']:
        raise RuntimeError('failed row original exit/launch identity differs')
    original_exit=int(fields[0])
    tail=dict(path=item['log_path'],exists=False,total_bytes=None,captured_bytes=0,tail='',stdout_stderr_combined=True)
    try:
        with pathlib.Path(item['log_path']).open('rb') as stream:
            stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));body=stream.read(4096)
        tail.update(exists=True,total_bytes=size,captured_bytes=len(body),tail=body.decode('utf-8','replace'))
    except FileNotFoundError:pass
    observed.append(dict(task_id=item['task_id'],view=item['view'],layer=item['layer'],start=item['start'],
        original_exit_code=original_exit,cache_expected_exit_code=1,exit_matches_cache=(original_exit==1),
        original_exit_token_matches=True,original_finished_epoch=float(fields[1]),combined_log=tail))
report=dict(state='EXACT_FIVE_ROW_FAILURE_GROUP_ORIGINAL_EXIT_AND_LOGS_ONLY',node=node,uid=1004,gid=1008,
    jobs=observed,capture_complete=all(item['combined_log']['exists'] for item in observed),
    arrays_or_row_payloads_read=False,original_complete_or_prior_exit_read=False,
    scientific_acceptance=False,recovery_or_submission=False)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode('utf-8'))>65536:raise RuntimeError('new failed-row group response exceeds64KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def exact_failed_candidates():
    receipts = dispatch.load('row_receipts')
    prepared = dispatch.load('prepared_rows')
    tasks = dispatch.exact_queue_records([row[0] for row in TARGETS])
    selected = []
    for task_id, node, view, layer, start in TARGETS:
        matches = [item for item in receipts if item.get('task_id') == task_id]
        if len(matches) != 1:
            raise RuntimeError('sole actual failed-row receipt unavailable or repeated')
        receipt = matches[0]
        key = dispatch.row_key(view, layer, start)
        descriptions = [item for item in prepared['tasks'] if item.get('key') == key]
        if len(descriptions) != 1:
            raise RuntimeError('exact original prepared failed-row coordinate unavailable')
        description = descriptions[0]
        sole = dispatch.load('row_' + key + '_receipt')
        if (receipt != sole or receipt.get('state') != 'NEW_TAMU_GRAPH_TASK_SUBMITTED_ONLY'
                or any(receipt.get(name) != value for name, value in description.items())
                or (description.get('view'),description.get('layer'),description.get('start'),description.get('phase')) !=
                   (view,layer,start,'rows')):
            raise RuntimeError('failed row sole receipt/prepared command/coordinate differs')
        task = tasks[task_id]
        if (task.get('status'),task.get('exit_code'),task.get('node'),task.get('signature'),task.get('cwd'),task.get('cmd')) != (
                'failed',1,node,description['signature'],dispatch.ROOT,description['command']):
            raise RuntimeError('exact five failed-row cache state/node/original command differs')
        if node not in description['allowed_nodes'] or any(not task.get(name) for name in ('exit_status_path','exit_status_token','log_path')):
            raise RuntimeError('failed row original launch/exit/log identity missing')
        selected.append(dict(task_id=task_id,node=node,view=view,layer=layer,start=start,
            exit_status_path=task['exit_status_path'],exit_status_token=task['exit_status_token'],log_path=task['log_path']))
    return selected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    report, code = dict(state='NEW_FIVE_ROW_FAILURE_CAPTURE_PENDING',jobs=[],remote_requests=0,scientific_acceptance=False),2
    try:
        if Path.cwd().resolve() != dispatch.LOCAL.resolve():
            raise RuntimeError('canonical project cwd required')
        if not args.execute:
            print(json.dumps(dict(state='LOCAL_EXACT_FIVE_ROW_FAILURE_SCOPE_ONLY',targets=TARGETS,
                node_order=NODE_ORDER,max_requests=3,exit_bytes_max_each=4096,log_tail_bytes_max_each=4096,
                response_bytes_max_per_node=65536,remote_requests=0)))
            return 0
        selected = exact_failed_candidates()
        save('intent',dict(state='CONSUMED_BEFORE_SESSION',targets=TARGETS,node_order=NODE_ORDER,
            cache_expected_exit_code=1,original_log_tail_bytes_max_each=4096,max_requests=3))
        keys = {name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
        with dispatch.access.KeyObservationSession(keys) as session:
            for node in NODE_ORDER:
                items = [item for item in selected if item['node'] == node]
                command = dispatch.access.transport.python_command(SOURCE,node,json.dumps(items),
                    environment={'PYTHONDONTWRITEBYTECODE':'1'})
                report['remote_requests'] += 1
                reply = session.node(node,command,timeout=45)
                save(node+'_result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,
                    stdout=reply.stdout,stderr=reply.stderr))
                if reply.returncode or reply.stderr or len(reply.stdout.encode('utf-8'))>65536:
                    raise RuntimeError('new failed-row selected capture incomplete; no later request or replay')
                observed = json.loads(reply.stdout)
                expected = [(item['task_id'],item['view'],item['layer'],item['start']) for item in items]
                if ((observed.get('state'),observed.get('node'),observed.get('uid'),observed.get('gid')) !=
                        ('EXACT_FIVE_ROW_FAILURE_GROUP_ORIGINAL_EXIT_AND_LOGS_ONLY',node,1004,1008)
                        or [(item['task_id'],item['view'],item['layer'],item['start']) for item in observed['jobs']] != expected
                        or any(type(item.get('original_exit_code')) is not int or item.get('cache_expected_exit_code')!=1
                            or item.get('exit_matches_cache') is not (item.get('original_exit_code')==1)
                            or item.get('original_exit_token_matches') is not True for item in observed['jobs'])
                        or any(observed.get(name) is not False for name in ('arrays_or_row_payloads_read','original_complete_or_prior_exit_read','scientific_acceptance','recovery_or_submission'))):
                    raise RuntimeError('new failed-row original result scope differs')
                report['jobs'].extend(dict(item,node=node) for item in observed['jobs'])
                if observed.get('capture_complete') is not True or any(not item['combined_log']['exists'] or
                        not 0<=item['combined_log']['captured_bytes']<=4096 or
                        item['combined_log']['path']!=source['log_path']
                        for item,source in zip(observed['jobs'],items)):
                    raise RuntimeError('new failed-row original log capture incomplete; no later request or replay')
        report.update(state='FIVE_NEW_CACHED_FAILED_ROWS_ORIGINAL_EXITS_AND_BOUNDED_LOGS_RETAINED_ONLY',
            scientific_numerical_failure_not_inferred_from_cache=True,recovery_or_submission=False)
        code = 0
    except Exception as exc:
        report.update(state='HOLD_FIVE_ROW_CAPTURE_NO_LATER_REMOTE_ACTION_OR_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name,None)
    save('disposition',report)
    print(json.dumps(report,sort_keys=True))
    return code


if __name__=='__main__':
    sys.exit(main())
