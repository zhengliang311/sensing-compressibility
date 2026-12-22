"""Correct the proven pre-queue CPU declaration refusal; never reinstall/replay r1."""
import datetime
import json
from pathlib import Path
import re
import subprocess
import sys

LOCAL=Path(__file__).resolve().parents[2]
OLD=LOCAL/'logs/stage1b_epa_boundary_dispatch_20261017_r1'
BASE=LOCAL/'logs/stage1b_epa_boundary_cpu_submit_20261017_r2'
CLI=r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd'
QUEUE=Path(r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json')
ROOT='/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2'
SIGNATURE='sensing-compressibility/epa-calendar-boundary-20261017-r1'


def read(label):
    return json.loads(Path(str(OLD)+'.'+label+'.json').read_text())


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True);stream.write('\n')


def main():
    report=dict(state='CPU_DECLARATION_CONTINUATION_PENDING',scientific_acceptance=False);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical cwd required')
        refused=read('submission_result');old=read('submission_intent')
        if (refused.get('returncode')!=2 or refused.get('stdout')!=''
                or not refused.get('stderr','').startswith('REFUSED: cmd looks like training')):
            raise RuntimeError('a proven pre-queue CPU classification refusal is required')
        queue=json.loads(QUEUE.read_text())
        matches=[{key:item.get(key) for key in ('id','status','node','signature')}
            for item in queue['tasks'] if item.get('signature')==SIGNATURE
            or 'run_stage1b_epa_calendar_boundary_20261017.py' in item.get('cmd','')]
        save('prequeue_reconciliation',dict(matching_tasks=matches,original_refusal=refused,
             scientific_execution_started=False,remote_request=False,
             observed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
        if matches:raise RuntimeError('EPA task already exists; do not submit')
        installed=read('installation_result')
        if installed['returncode'] or installed['stderr']:raise RuntimeError('original installation was not complete')
        nodes=old['allowed_nodes']
        for node in nodes:
            raw=read('prepared_'+node)
            if raw['returncode'] or raw['stderr'] or json.loads(raw['stdout'])['state']!='READY_NEW_EPA_PREPARATION_ONLY':
                raise RuntimeError('original new-source node preparation was incomplete')
        save('intent',dict(state='NEW_SOLE_CPU_DECLARATION_CONSUMED_BEFORE_CLI',command=old['command'],
             allowed_nodes=nodes,cpu_cores=1,ram_mb=4096,max_auto_retry=0,
             new_installation=False,original_r1_submission_caller_retired=True,
             resource_note='Old preparation is not future capacity; Scheduleurm places and worker checks actual resources before payload.'))
        args=[CLI,'submit','--description','EPA training-only calendar boundary and three training folds',
              '--cmd',old['command'],'--cwd',ROOT,'--signature',SIGNATURE,'--project','sensing-compressibility',
              '--cpu','1','--ram-mb','4096','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
              '--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allow-cpu-training',
              '--cpu-training-justification','EPA calendar boundary is CPU-only numerical preprocessing of sensor observations, not neural training; use one CPU and four GiB.']
        for node in nodes:args.extend(['--allowed-node',node])
        try:
            result=subprocess.run(args,cwd=LOCAL,capture_output=True,text=True,timeout=60)
        except subprocess.TimeoutExpired as exc:
            save('result',dict(uncertain=True,stdout=str(exc.stdout),stderr=str(exc.stderr)))
            raise RuntimeError('new CPU declaration outcome uncertain; never replay') from exc
        save('result',dict(returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
        ids=re.findall(r'submitted (t\d+)',result.stdout,re.IGNORECASE)
        if result.returncode or len(ids)!=1:raise RuntimeError('new sole CPU submission unconfirmed; no replay')
        report.update(state='EPA_BOUNDARY_SUBMITTED_ONLY',task_id=ids[0],signature=SIGNATURE,
                      allowed_nodes=nodes,result_directory_sync=False,scientific_execution_confirmed=False)
        save('receipt',report);code=0
    except Exception as exc:
        report.update(state='HOLD_NEW_CPU_DECLARATION_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    save('disposition',report)
    print(json.dumps(report,sort_keys=True))
    return code


if __name__=='__main__':sys.exit(main())
