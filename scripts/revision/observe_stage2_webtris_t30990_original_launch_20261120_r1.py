"""One read-only observation of the original t30990 launch on node006."""

import hashlib
import json
import os
from pathlib import Path
import re

import prepare_submit_stage2_eea_webtris_matched_placement_random_remaining_once_20261117_r1 as c


TASK, CASE, SHARD, NODE = 't30990', 'webtris_l0', 'random33_43', 'node006'
BASE = c.LOCAL / 'logs/stage2_webtris_t30990_original_launch_20261120_r1'
SOURCE = r'''
import json,os,socket,sys,time
from pathlib import Path

node,task,case,shard,token,exit_path,output,worker,stamp,schema,publication_state=sys.argv[1:]
uid,gid=os.getuid(),os.getgid()
if (socket.gethostname().split('.',1)[0],uid,gid)!=(node,1004,1008):
    raise RuntimeError('original node/account mismatch')

def small(path,bound):
    try:
        with path.open('rb') as stream:
            value=stream.read(bound+1)
    except FileNotFoundError:
        return None
    if not 0<len(value)<=bound:
        raise RuntimeError('unexpected original small record length')
    return value

raw=small(Path(exit_path),4096)
exit_status=None
if raw is not None:
    code,finished,actual_token=raw.decode().strip().split('\t')
    exit_status=dict(token_matches=actual_token==token,exit_code=int(code),finished_epoch=int(finished))

out=Path(output)
complete=small(out/'complete.json',32768)
publication=None
if complete is not None:
    value=json.loads(complete)
    expected=dict(schema=schema,state=publication_state,case=case,shard=shard,scheduler_task_id=task,
                  node=node,uid=uid,gid=gid,output=output,random_range=[33,44],future_read=False)
    publication=dict(bytes=len(complete),identity_matches=all(value.get(k)==v for k,v in expected.items()))

matches=[];unreadable=0;foreign_attempt_matches=0
identity={worker.encode(),case.encode(),shard.encode()}
for proc in Path('/proc').iterdir():
    if not proc.name.isdecimal():continue
    try:
        if proc.stat().st_uid!=uid:continue
        with (proc/'cmdline').open('rb') as stream:
            args=stream.read(16385).split(b'\0')
        if not identity.issubset(args):continue
        with (proc/'environ').open('rb') as stream:
            env=stream.read(65537)
        if len(env)>65536:
            unreadable+=1;continue
        fields=env.split(b'\0')
        if b'SCHEDULEURM_TASK_ID='+task.encode() not in fields:continue
        if b'SCHEDULEURM_LAUNCH_TOKEN='+token.encode() in fields:
            matches.append(int(proc.name))
        else:
            foreign_attempt_matches+=1
    except (FileNotFoundError, ProcessLookupError):
        continue
    except PermissionError:
        unreadable+=1

log=Path('/tmp/sched_'+task+'.log')
try:
    with log.open('rb') as stream:
        meta=os.fstat(stream.fileno());stream.seek(max(meta.st_size-8192,0));tail=stream.read(8192)
    progress=0
    for line in tail.decode('utf-8','replace').splitlines():
        try:value=json.loads(line)
        except ValueError:continue
        if (isinstance(value,dict) and value.get('state')=='RANDOM_REMAINING_COORDINATE_COMPLETE'
                and value.get('case')==case and value.get('order') in {'uniform_random_%02d'%i for i in range(33,44)}):
            progress+=1
    log_observed=dict(bytes=meta.st_size,mtime_epoch=meta.st_mtime,
                      mtime_not_before_launch=meta.st_mtime+1>=float(stamp),matched_coordinate_lines_in_tail=progress)
except FileNotFoundError:
    log_observed=None

print(json.dumps(dict(task_id=task,case=case,shard=shard,node=node,uid=uid,gid=gid,observed_epoch=time.time(),
    exit_status=exit_status,publication=publication,output_directory_exists=out.is_dir(),
    exact_task_token_matching_pids=sorted(matches),foreign_attempt_matches=foreign_attempt_matches,
    unreadable_owned_process_entries=unreadable,original_task_log=log_observed,
    future_read=False,scientific_arrays_read=False,remote_mutation=False),sort_keys=True))
'''


def save(label, value):
    with Path(f'{BASE}.{label}.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, sort_keys=True)
        stream.write('\n')


def main():
    try:
        if Path.cwd().resolve()!=c.LOCAL.resolve():
            raise RuntimeError('canonical project root required')
        receipt=c.read(str(c.BASE.relative_to(c.LOCAL))+'.'+c.label(CASE,SHARD)+'.receipt.json')
        item=c.descriptor(CASE,SHARD,NODE,[])
        if receipt!=dict(item,state=c.SUBMITTED,task_id=TASK,result_sync=False,scientific_acceptance=False):
            raise RuntimeError('original submission receipt differs')
        row=c.records.exact_queue_records([TASK])[TASK]
        c.first.check_row(row,item)
        token=row.get('launch_token');stamp=row.get('launching_started_at')
        if (row.get('node'),row.get('status'),row.get('launch_ack_uncertain'),row.get('dispatch_attempt_count'))!=(NODE,'launching',True,1):
            raise RuntimeError('original unresolved launch state changed; inspect local queue only')
        if not isinstance(token,str) or not re.fullmatch(r'[0-9]+:[0-9]+:[0-9]+',token) or not isinstance(stamp,(int,float)) or stamp<=0:
            raise RuntimeError('original launch identity incomplete')
        if row.get('exit_status_token') not in (None,'',token) or row.get('log_path') not in (None,'','/tmp/sched_t30990.log'):
            raise RuntimeError('original launch/exit or log identity differs')
        # Derive the existing Scheduleurm sentinel name using its installed naming rule.
        exit_path='/tmp/scheduleurm_exit_'+TASK+'_'+hashlib.sha256(token.encode()).hexdigest()[:24]+'.status'
        if row.get('exit_status_path') not in (None,'',exit_path):
            raise RuntimeError('original sentinel path differs')
        worker=(c.worker.SNAPSHOT/(c.NAME+'.py')).as_posix()
        save('intent',dict(task_id=TASK,node=NODE,shard=SHARD,scheduler_launch_epoch=stamp,read_only=True))
        cmd=c.access.transport.python_command(SOURCE,NODE,TASK,CASE,SHARD,token,exit_path,item['output'],worker,
                                               str(stamp),c.NAME,c.worker.STATE,environment=c.ENV)
        with c.access.KeyObservationSession(c.protocol.keys()) as session:
            response=session.node(NODE,cmd,timeout=40)
            save('result',dict(gateway=session.selected_gateway,returncode=response.returncode,
                               stdout=response.stdout,stderr=response.stderr))
        if response.returncode or response.stderr or len(response.stdout.encode())>8192:
            raise RuntimeError('selected request incomplete; no reconnect or replay')
        value=json.loads(response.stdout)
        if (value.get('task_id'),value.get('node'),value.get('case'),value.get('shard'),value.get('uid'),value.get('gid'))!=(TASK,NODE,CASE,SHARD,1004,1008):
            raise RuntimeError('observation identity differs')
        after=c.records.exact_queue_records([TASK])[TASK]
        value['queue_launch_identity_unchanged']=all(after.get(k)==row.get(k) for k in ('status','node','launch_token','launching_started_at'))
        save('observed',value)
        print(json.dumps(value,sort_keys=True))
    finally:
        for key in c.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)


if __name__=='__main__':
    main()
