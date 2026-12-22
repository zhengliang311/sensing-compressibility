"""First small terminal originals of the five confirmed descriptor tasks only."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_five_saved_training_descriptors_once_20261030_r1 as control
from readback_tamu_neutral_export_once_20261028_r1 import SOURCE as RETAINED_SMALL_SOURCE

BASE=control.LOCAL/'logs/stage1b_five_saved_training_descriptors_terminal_readback_20261030_r1'
DESTINATION=control.LOCAL/'logs/stage1b_five_saved_training_descriptors_originals_20261030_r1'
TASKS=(('pems_l0','t23095'),('epa_l0','t23096'),('eea_l0','t23097'),('webtris_l0','t23098'),('tamu_load','t23099'))
SOURCE=(RETAINED_SMALL_SOURCE.replace('NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY','DESCRIPTOR_ORIGINAL_FAILURE_LOG_ONLY')
    .replace('NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY','DESCRIPTOR_SMALL_COMPLETE_CAPTURED_ONLY')
    .replace('cache_or_neutral_array_bodies_read','array_bodies_read').replace('32769','16385').replace('32768','16384'))


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def bind_tasks(prepared,receipts,rows):
    items=prepared.get('tasks',[]);nodes=items[0].get('allowed_nodes',[]) if len(items)==5 else []
    if (prepared.get('state')!='FIVE_DESCRIPTOR_SHARDS_PREPARED_NOT_SUBMITTED' or not nodes
            or len(set(nodes))!=len(nodes) or any(node not in control.NODES for node in nodes)
            or prepared.get('source_bindings')!=control.definition()
            or items!=[control.task(case,nodes) for case,_task in TASKS] or len(receipts)!=5):
        raise RuntimeError('exact five new descriptor preparations required')
    bound=[]
    for (case,task_id),item,receipt in zip(TASKS,items,receipts):
        if receipt!=dict(item,state='DESCRIPTOR_SHARD_SUBMITTED_NOT_ACCEPTED',task_id=task_id,scientific_acceptance=False):
            raise RuntimeError('fixed new descriptor actual receipt differs')
        row=rows[task_id];expected=dict(id=task_id,signature=item['signature'],cmd=item['command'],cwd=control.ROOT,
            cpu_cores=1,ram_mb=4096,allowed_nodes=nodes,max_auto_retry=0)
        if any(row.get(k)!=v for k,v in expected.items()):raise RuntimeError('new descriptor exact cached identity/resources differ')
        if row.get('status') not in ('done','failed'):return None
        if (row.get('node') not in nodes or type(row.get('exit_code')) is not int
                or (row['status']=='done')!=(row['exit_code']==0)
                or any(not isinstance(row.get(k),str) or not row[k] for k in ('exit_status_path','exit_status_token','log_path'))):
            raise RuntimeError('new descriptor original terminal node/exit/token/log required')
        bound.append((case,item,row))
    return bound


def expected_complete(case,row):
    worker=control.worker;source=control.bindings.CASES[case];graph=control.bindings.locations(case)['graph']
    return dict(schema=control.NAME,state='ORIGINAL_K_TRAINING_DESCRIPTORS_PUBLISHED_ONLY',case=case,
        scale_id=source['scale_id'],view='full_training',original_graph_task=source['graph_task'],
        physical_axis=str(graph/source['axis']),physical_axis_dtype=source['dtype'],original_graph_complete=str(graph/'complete.json'),
        input_files=worker.input_paths(case,control.bindings),block_status_source='original accepted summary; not recertified',
        original_center_and_denominator_unchanged=True,scheduler_task_id=row['id'],node=row['node'],uid=1004,gid=1008,
        runtime=dict(python='3.10.14',numpy='2.1.3'),graph_refit=False,eigensolve_run=False,ranking_rebuilt=False,
        original_K_reselected=False,observation_held_future_arrays_read=False,original_residual_or_gram_validation_repeated=False,
        scientific_acceptance=False)


def original_exit_identity(value,row):
    fields=value.get('original_exit','').strip().split('\t')
    if (len(fields)!=3 or fields[2]!=row['exit_status_token'] or int(fields[0])!=row['exit_code']
            or not math.isfinite(float(fields[1])) or float(fields[1])<=0
            or (value.get('task_id'),value.get('node'),value.get('uid'),value.get('gid'),value.get('original_exit_code'),
                value.get('original_exit_token_matches'),value.get('array_bodies_read'))!=(row['id'],row['node'],1004,1008,row['exit_code'],True,False)):
        raise RuntimeError('new descriptor original exit/token/scope differs')


def decode_complete(value,row,item,wanted):
    original_exit_identity(value,row)
    if (value.get('state')!='DESCRIPTOR_SMALL_COMPLETE_CAPTURED_ONLY' or row['exit_code']!=0
            or value.get('remote_path')!=item['output']+'/complete.json'):raise RuntimeError('new descriptor original path/state differs')
    body=base64.b64decode(value['data_base64'],validate=True)
    if len(body)!=value.get('bytes') or not 0<len(body)<=16384:raise RuntimeError('new descriptor original byte bound differs')
    summary=json.loads(body)
    if any(type(summary.get(k)) is not type(v) or summary[k]!=v for k,v in wanted.items()):raise RuntimeError('new descriptor embedded identity/scope differs')
    source=control.bindings.CASES[item['case']];descriptors=summary.get('descriptors',{})
    if not isinstance(descriptors,dict) or (descriptors.get('N'),descriptors.get('K_op'))!=(source['N'],source['K']):
        raise RuntimeError('new descriptor original N/K binding differs')
    return body


def execute():
    if Path.cwd().resolve()!=control.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE)+'.intent.json').exists():
        raise RuntimeError('canonical cwd and unused first five-descriptor collector required')
    prepared=json.loads(Path(str(control.BASE)+'.prepared.json').read_text(encoding='utf-8'))
    receipts=json.loads(Path(str(control.BASE)+'.receipts.json').read_text(encoding='utf-8'))
    bound=bind_tasks(prepared,receipts,control.records.exact_queue_records([task for _case,task in TASKS]))
    if bound is None:return dict(state='DESCRIPTORS_NOT_ALL_CACHED_TERMINAL_NO_SESSION',remote_requests=0)
    save('intent',dict(state='CONSUMED_BEFORE_FIXED_FIVE_DESCRIPTOR_TERMINAL_REQUESTS',tasks=[row['id'] for _case,_item,row in bound],
        maximum_original_exit_bytes=4096,maximum_summary_bytes=16384,maximum_failure_log_bytes=4096,arrays_read=False))
    keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')};originals=[]
    with control.access.KeyObservationSession(keys) as session:
        for case,item,row in bound:
            wanted=expected_complete(case,row)
            command=control.access.transport.python_command(SOURCE,row['node'],row['id'],row['exit_status_path'],row['exit_status_token'],
                row['log_path'],item['output'],str(row['exit_code']),json.dumps(wanted,sort_keys=True),environment={'PYTHONDONTWRITEBYTECODE':'1'})
            reply=session.node(row['node'],command,timeout=35)
            save(row['id']+'_result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:raise RuntimeError('new descriptor selected request incomplete; no later request/reconnect/replay')
            value=json.loads(reply.stdout);original_exit_identity(value,row)
            if value.get('state')=='DESCRIPTOR_ORIGINAL_FAILURE_LOG_ONLY':
                if not row['exit_code']:raise RuntimeError('new descriptor failure contradicts zero exit')
                save(row['id']+'_original_failure',value)
                return dict(state='HOLD_DESCRIPTOR_ORIGINAL_FAILURE_NO_LATER_REQUEST_THIS_RUN',task_id=row['id'],
                    original_failure=value,prior_originals=originals,scientific_acceptance=False)
            body=decode_complete(value,row,item,wanted)
            if not DESTINATION.exists():DESTINATION.mkdir()
            path=DESTINATION/(case+'.complete.json')
            with path.open('xb') as stream:stream.write(body)
            if path.read_bytes()!=body:raise RuntimeError('new descriptor first original copy differs; no replay')
            originals.append(dict(case=case,task_id=row['id'],node=row['node'],original=str(path.relative_to(control.LOCAL)).replace('\\','/'),
                bytes=len(body),first_copy_bytes_compared=True,original_exit_code=0,original_exit_token_matches=True))
    return dict(state='FIVE_DESCRIPTOR_ORIGINALS_FIRST_COPIED_PENDING_SCIENTIFIC_INTERPRETATION',originals=originals,
        original_files=len(originals),original_bytes=sum(row['bytes'] for row in originals),arrays_read=False,scientific_acceptance=False)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--execute',action='store_true');args=parser.parse_args(argv)
    if not args.execute:print(json.dumps(dict(state='FIXED_FIVE_DESCRIPTOR_COLLECTOR_PREPARED_ONLY',remote_requests=0)));return 0
    code=2
    try:
        report=execute();code=0 if report.get('state')!='HOLD_DESCRIPTOR_ORIGINAL_FAILURE_NO_LATER_REQUEST_THIS_RUN' else 2
    except Exception as exc:report=dict(state='HOLD_DESCRIPTOR_TERMINAL_NO_LATER_REQUEST_OR_REPLAY',error_type=type(exc).__name__,error=str(exc),scientific_acceptance=False)
    finally:
        for name in control.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    if report.get('state')!='DESCRIPTORS_NOT_ALL_CACHED_TERMINAL_NO_SESSION':save('disposition',report)
    print(json.dumps(report,sort_keys=True));return code

if __name__=='__main__':raise SystemExit(main())
