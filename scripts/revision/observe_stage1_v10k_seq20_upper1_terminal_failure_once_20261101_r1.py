"""Only t24653 original terminal failure and small logs; no recovery/science."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import observe_stage1_v10k_seq20_upper1_first_runtime_once_20261031_r1 as pure

dispatch=pure.dispatch
BASE=dispatch.LOCAL/'logs/stage1_v10k_seq20_upper1_t24653_terminal_failure_20261101_r1'
EXIT='/tmp/scheduleurm_exit_t24653_0a08f6678a8d6be3bef15c66.status'
TOKEN='1793437700306187900:14252:14256';LOG='/tmp/sched_t24653.log'
SOURCE=pure.SOURCE.replace("phase='first_runtime'","phase='terminal_failure'").replace(
    'saved_worker_runtime_metadata_only=True','saved_worker_runtime_metadata_only=False,initial_runtime_chain_reread=False')
SOURCE=SOURCE.replace('NEW_TARGET_FIRST_RUNTIME_CAPTURE_INCOMPLETE','NEW_T24653_TERMINAL_FAILURE_CAPTURE_INCOMPLETE').replace(
    'NEW_TARGET_FIRST_RUNTIME_OUTPUT_OVERSIZED_HOLD','NEW_T24653_TERMINAL_FAILURE_OUTPUT_OVERSIZED_HOLD')
SOURCE=SOURCE.replace('stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-2048));body=stream.read(2048)',
    "stream.seek(0,2);size=stream.tell();full=path.name in ('solver.stdout.log','solver.stderr.log') and size<=8192;stream.seek(0 if full else max(0,size-2048));body=stream.read(8192 if full else 2048)")
SOURCE=SOURCE.replace("dict(present=True,bytes=size,tail=body.decode('utf-8','replace'))",
    "dict(present=True,bytes=size,bytes_read=len(body),complete_small_log=bool(full or size<=2048),tail=body.decode('utf-8','replace'))")
_start=SOURCE.index("    report['receipt']=");_end=SOURCE.index('    report.update(capture_complete=True',_start)
SOURCE=SOURCE[:_start]+"""    report['worker_exit']=metadata('exit.json');report['original_scheduler_exit']=original_exit()
    report['tails']={name:tail(path) for name,path in (
        ('solver.stdout.log',run/'solver.stdout.log'),('solver.stderr.log',run/'solver.stderr.log'),
        ('scheduler.log',pathlib.Path(log_path)),('solver.time.txt',run/'staging'/(prefix+'.time.txt')))}
    if report['worker_exit'] is None or report['original_scheduler_exit'] is None:raise RuntimeError('new terminal failure exit evidence missing')
    if report['worker_exit'].get('exit_code')!=1 or report['original_scheduler_exit']['exit_code']!=1:raise RuntimeError('new terminal failure original exits differ')
    report['state']='NEW_T24653_TERMINAL_FAILURE_OBSERVED_NOT_SCIENTIFIC_ACCEPTANCE'
"""+SOURCE[_end:]


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def expected(receipt,row,manifest):
    if pure.candidate(receipt,row)!='STARTED_CANDIDATE':raise RuntimeError('fixed failed t24653 is not started')
    if (row.get('status'),row.get('exit_code'),row.get('exit_status_path'),row.get('exit_status_token'),row.get('log_path'))!=('failed',1,EXIT,TOKEN,LOG):
        raise RuntimeError('fixed new terminal failure state/exit/token/log differs')
    return pure.expected_metadata(manifest)


def retain(reply,gateway,wanted):
    save('result',dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError('selected terminal request incomplete; no later request/reconnect/replay')
    value=json.loads(reply.stdout)
    identity=dict(state='NEW_T24653_TERMINAL_FAILURE_OBSERVED_NOT_SCIENTIFIC_ACCEPTANCE',capture_complete=True,
        phase='terminal_failure',task_id=pure.TASK,node=pure.NODE,run_id=pure.RUN,sequence=20,child_index=2,
        prefix=wanted['prefix'],interval=wanted['interval'],uid=1004,gid=1008,source_audit=False,arrays_read=False,
        new_hashes=False,saved_worker_runtime_metadata_only=False,initial_runtime_chain_reread=False,
        live_cpu_fd_chain_observed=False,scientific_execution=False,scientific_acceptance=False)
    if any(value.get(k)!=v for k,v in identity.items()):raise RuntimeError('new terminal failure capture identity/scope differs')
    if value.get('worker_exit',{}).get('exit_code')!=1 or value.get('original_scheduler_exit',{}).get('exit_code')!=1:
        raise RuntimeError('new terminal failure original exits incomplete')
    return value


def observe():
    c=dispatch.context();receipt=dispatch.load(c,'receipt');row=dispatch.records.exact_queue_records([pure.TASK])[pure.TASK]
    wanted=expected(receipt,row,dispatch.load(c,'manifest'))
    save('intent',dict(state='CONSUMED_BEFORE_SOLE_T24653_TERMINAL_FAILURE_REQUEST',task_id=pure.TASK,node=pure.NODE,
        run_id=pure.RUN,original_exit=EXIT,token=TOKEN,scope='ORIGINAL_WORKER_EXIT_AND_FOUR_SMALL_LOGS_ONLY',
        arrays_read=False,initial_runtime_chain_reread=False,scientific_execution=False))
    keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    with dispatch.access.KeyObservationSession(keys) as session:
        command=dispatch.access.transport.python_command(SOURCE,pure.NODE,EXIT,TOKEN,LOG,json.dumps(wanted),environment={'PYTHONDONTWRITEBYTECODE':'1'})
        value=retain(session.node(pure.NODE,command,timeout=45),session.selected_gateway,wanted)
    save('capture',value)
    return dict(state='T24653_NEW_TERMINAL_FAILURE_CAPTURED_PENDING_CAUSE_CLASSIFICATION',task_id=pure.TASK,
        capture=value,remote_requests=1,scientific_acceptance=False)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--observe',action='store_true');args=parser.parse_args(argv)
    if not args.observe:print(json.dumps(dict(state='T24653_TERMINAL_FAILURE_PREPARED_ONLY',remote_requests=0)));return 0
    code=2
    try:
        if Path.cwd().resolve()!=dispatch.LOCAL.resolve():raise RuntimeError('canonical cwd required')
        report=observe();code=0
    except Exception as exc:report=dict(state='HOLD_T24653_TERMINAL_FAILURE_NO_LATER_REQUEST_OR_REPLAY',error_type=type(exc).__name__,error=str(exc),scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save('disposition',report);print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
