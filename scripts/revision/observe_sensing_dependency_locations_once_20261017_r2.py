"""Observe new dependency locations only; prior successful requests stay retired."""
import datetime
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession,PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport
from sensing_parallel_dependency_locator_20261017_r2 import WEBTRIS_SOURCE,COUNT_ASSIGNMENT_SOURCE
from observe_stage2_simbench_l0_service_inputs_20261017 import REMOTE_SOURCE as SIMBENCH_SOURCE

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'logs/sensing_dependency_location_observation_20261017_r2'


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True);stream.write('\n')


def main():
    report=dict(state='DEPENDENCY_LOCATIONS_PENDING',captures={},scientific_execution=False,submission=False)
    code=2
    try:
        if Path.cwd().resolve()!=ROOT.resolve():raise RuntimeError('canonical cwd required')
        save('intent',dict(state='CONSUMED_BEFORE_SESSION',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
             request_order=['webtris_parent_names','simbench_new_service_metadata','count_assignments']))
        keys={label:Path(r'C:\Users\Liang\.ssh\id_ed25519') for label in ('GPU2','GPU1','311linux','HPC')}
        with KeyObservationSession(keys) as connection:
            report['selected_gateway']=connection.selected_gateway
            for label,source,node in (('webtris_parent_names',WEBTRIS_SOURCE,None),
                    ('simbench_new_service_metadata',SIMBENCH_SOURCE,None),
                    ('count_assignments',COUNT_ASSIGNMENT_SOURCE,'node004')):
                command=transport.python_command(source,environment={'PYTHONDONTWRITEBYTECODE':'1'})
                reply=connection.node(node,command,timeout=45) if node else connection.login(command,timeout=35)
                save(label+'_result',dict(selected_gateway=connection.selected_gateway,
                     returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
                if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
                    raise RuntimeError(label+' incomplete; stop all further remote requests')
                item=json.loads(reply.stdout);report['captures'][label]=item
                if label=='simbench_new_service_metadata' and item.get('capture_complete') is not True:
                    raise RuntimeError('SimBench metadata incomplete; stop before count source')
        report['state']='NEW_DEPENDENCY_LOCATIONS_OBSERVED_ONLY';code=0
    except Exception as exc:
        report.update(state='HOLD_NO_FURTHER_REMOTE_ACTION_OR_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    report['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
    save('disposition',report)
    print(json.dumps(dict(state=report['state'],capture_labels=list(report['captures']),error=report.get('error'),
          scientific_execution=False,submission=False),sort_keys=True))
    return code


if __name__=='__main__':sys.exit(main())
