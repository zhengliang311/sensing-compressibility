"""The accepted daily-array checks, scoped to one newly completed remaining block."""
import argparse
import base64
import json
import os
from pathlib import Path
import shlex

import prepare_submit_stage2_eea_webtris_matched_placement_random_remaining_once_20261117_r1 as c
from verify_stage2_eea_webtris_matched_placement_random_once_20261117_r1 import REMOTE as FIRST_DAILY_CHECKS

LOCAL,ENV,w=c.LOCAL,c.ENV,c.worker
NAME='stage2_eea_webtris_matched_placement_random_remaining_verification_20261117_r1'
REVIEW='logs/stage2_eea_webtris_matched_placement_random_remaining_verifier_20261117_r1_independent_review.json'

# Reuse the pure remote check body, not any consumed first-block action or record.
# Only new range arguments and the actual preceding direct-owner publications differ.
REMOTE=FIRST_DAILY_CHECKS.replace(
    'case,node,task,module_path,output=sys.argv[1:6]; expected_complete=json.loads(sys.argv[6])',
    'case,node,task,shard,module_path,output=sys.argv[1:7]; expected_complete=json.loads(sys.argv[7]); facts=json.loads(sys.argv[8])').replace(
    "s=w.CASES[case];shard='random00_10';complete=j(out/'complete.json',32768)",
    "s=w.CASES[case];start,stop=w.ALL_SHARDS[shard];complete=j(out/'complete.json',32768)").replace(
    'random_range=[0,11]', 'random_range=[start,stop]').replace(
    "order_names=['uniform_random_%02d'%i for i in range(11)]",
    "owner_publication_facts=facts,order_names=['uniform_random_%02d'%i for i in range(start,stop)]").replace(
    'inputs=w.source_inputs(case)', 'inputs=w.source_inputs(case,shard,facts)').replace(
    'counts=w.common_day_counts(', 'counts=w.first.common_day_counts(').replace(
    'want=w.group_ledger(global_ledger,shard)', 'want=w.first.group_ledger(global_ledger,shard)').replace(
    "owners=w.load_owner_metadata(case,'deterministic',global_ledger,reader=j)",
    'owners=w.load_owner_metadata(case,shard,global_ledger,facts,reader=j)').replace(
    "if a['owner_shard']=='deterministic':external.add(a['daily_source'])",
    "if a['owner_shard']!=shard:external.add(a['daily_source'])").replace(
    'RANDOM_FIRST_PERSISTED_DAILY_AND_DIRECT_OWNERS_VERIFIED',
    'RANDOM_REMAINING_PERSISTED_DAILY_AND_DIRECT_OWNERS_VERIFIED')


def write(case,shard,label,value):
    with (LOCAL/'logs'/(NAME+'.'+case+'.'+shard+'.'+label+'.json')).open('x',encoding='utf-8') as f:
        json.dump(value,f,sort_keys=True,allow_nan=False);f.write('\n')


def verify(case,shard):
    if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical cwd required')
    review=c.read(REVIEW)
    if (review.get('independent'),review.get('verifier'))!=('PASS_PERSISTED_REMAINING_VALIDATION_ONLY',
            'scripts/revision/'+Path(__file__).name):raise RuntimeError('remaining verifier independent review required')
    prefix=str(c.BASE.relative_to(LOCAL))+'.'+c.label(case,shard)
    receipt=c.read(prefix+'.receipt.json');copy=c.read(prefix+'.first_copy.json')
    summary=c.read(copy['original']);task,node=receipt['task_id'],receipt['node'];facts=receipt['owner_publication_facts']
    if (copy.get('case'),copy.get('shard'),copy.get('task_id'),copy.get('node'),copy.get('original_exit_code'),
            copy.get('original_exit_token_matches'),copy.get('first_copy_bytes_compared'))!=(case,shard,task,node,0,True,True):
        raise RuntimeError('new original first-copy identity not established')
    if receipt['output']!=w.specification(case,shard)['output'] or summary.get('owner_publication_facts')!=facts:
        raise RuntimeError('remaining block or original direct-owner facts differ')
    write(case,shard,'intent',dict(task_id=task,node=node,scope='new block losses and actual direct-owner metadata only'))
    payload=base64.b64encode(REMOTE.encode()).decode()
    cmd=shlex.join(['env',*[k+'='+v for k,v in ENV.items()],w.PYTHON.as_posix(),'-B','-c',
        'import base64;exec(compile(base64.b64decode('+repr(payload)+'),"<remaining-verifier>","exec"))',
        case,node,task,shard,(w.SNAPSHOT/(w.NAME+'.py')).as_posix(),receipt['output'],
        json.dumps(summary,separators=(',',':')),json.dumps(facts,separators=(',',':'))])
    with c.access.KeyObservationSession(c.protocol.keys()) as s:
        r=s.node(node,cmd,timeout=45)
        write(case,shard,'result',dict(gateway=s.selected_gateway,returncode=r.returncode,stdout=r.stdout,stderr=r.stderr))
    if r.returncode or r.stderr or len(r.stdout.encode())>8192:raise RuntimeError('selected verifier incomplete; no later request or replay')
    result=json.loads(r.stdout)
    if (result.get('state'),result.get('case'),result.get('shard'),result.get('task_id'),result.get('node'))!=(
            'RANDOM_REMAINING_PERSISTED_DAILY_AND_DIRECT_OWNERS_VERIFIED',case,shard,task,node):
        raise RuntimeError('remaining persisted verification identity differs')
    write(case,shard,'verified',result);return result


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--case',choices=w.CASES,required=True)
    p.add_argument('--shard',choices=w.SHARDS,required=True);args=p.parse_args(argv)
    try:out=verify(args.case,args.shard);code=0
    except Exception as ex:out=dict(state='HOLD_NO_EXTRA_REQUEST_OR_REPLAY',error=str(ex));code=2
    finally:
        for name in c.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    print(json.dumps(out,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
