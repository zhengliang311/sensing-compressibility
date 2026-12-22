"""Prepared source-only continuation at the original snapshot; no task dispatch."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage2_epa_l2_fault_remaining_once_20261127_r1 as original

NAME='stage2_epa_l2_remaining_source_continuation_20261127_r1'
SCRIPT='scripts/revision/'+Path(__file__).name
BASE=original.LOCAL/'logs'/NAME
REVIEW='logs/'+NAME+'_independent_review.json'
AUTHORITY='logs/stage2_epa_l2_remaining_source_continuation_authority_20261127_r1.json'
OLD_CHECK="if len(wire)>65536 or snapshot.exists() or output.exists():raise RuntimeError('new midpoint source/output occupied or oversized')"
NEW_CHECK="if len(wire)>65536 or snapshot.exists() or not output.is_dir():raise RuntimeError('remaining source occupied, parent not an existing directory or wire oversized')"
if original.protocol.INSTALL.count(OLD_CHECK)!=1 or original.protocol.INSTALL.index(OLD_CHECK)>original.protocol.INSTALL.index('snapshot.mkdir()'):
    raise RuntimeError('original before-write source predicate changed; review required')
SOURCE=original.protocol.INSTALL.replace(OLD_CHECK,NEW_CHECK)


def save(suffix,value):
    with Path(str(BASE)+'.'+suffix+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def requirements(read_record=original.read):
    original.require_reviews(read_record)
    authority,review=read_record(AUTHORITY),read_record(REVIEW)
    if ((authority.get('state'),authority.get('future_read'))!=
            ('HUMAN_AUTHORIZED_ONE_SOURCE_ONLY_CONTINUATION_SAME_DESTINATION',False)
            or (review.get('independent'),review.get('reviewed_consumer'))!=('PASS',SCRIPT)):
        raise RuntimeError('separate source-only continuation authority and independent review required')
    wire,inventory=original.members()
    prefix=original.BASE.relative_to(original.LOCAL).as_posix()
    intent=read_record(prefix+'.source.installation_intent.json')
    result=read_record(prefix+'.source.installation_result.json')
    disposition=read_record(prefix+'.source.prepare.disposition.json')
    if (intent!=dict(state='CONSUMED_BEFORE_NEW_L2_FAULT_BLOCK_SOURCE_INSTALL',members=inventory)
            or (result.get('returncode'),result.get('stdout'),result.get('selected_gateway'))!=(1,'','GPU2')
            or not result.get('stderr','').endswith('RuntimeError: new midpoint source/output occupied or oversized\n')
            or disposition.get('state')!='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY'):
        raise RuntimeError('retained original before-write failure differs; do not continue')
    if Path(str(original.BASE)+'.source.prepared.json').exists():
        raise RuntimeError('original source already prepared; no repeated installation')
    return wire,inventory


def execute():
    wire,inventory=requirements()
    save('intent',dict(state='CONSUMED_BEFORE_SOLE_SOURCE_ONLY_CONTINUATION',
        snapshot=original.worker.SNAPSHOT.as_posix(),existing_result_parent=original.worker.OUTPUT.as_posix(),
        members=inventory,original_failed_prepare_consumed=True,source_absence_before_request='UNKNOWN',
        output_parent_writes=False,task_dispatch=False))
    with original.access.KeyObservationSession(original.protocol.keys()) as session:
        command=original.access.transport.python_command(SOURCE,original.worker.SNAPSHOT.as_posix(),
            json.dumps([r['name'] for r in inventory]),original.worker.OUTPUT.as_posix(),environment=original.ENV)
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=45)
        stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=original.access.transport.Result(
            original.access.transport.channel_text(stdout.read(65537),'L2 source-only continuation stdout'),
            original.access.transport.channel_text(stderr.read(65537),'L2 source-only continuation stderr'),stdout.channel.recv_exit_status())
        save('result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError('selected source request failed or incomplete; no later remote/CLI/reconnect/replay')
    report=json.loads(reply.stdout)
    if report!=original.prepared(inventory):
        raise RuntimeError('same-destination source-only installation unconfirmed')
    # This original success record does not yet exist; write it once in its
    # existing format so the unconsumed batch submitter needs no alteration.
    original.save('source.prepared',report)
    save('accepted',dict(state='SOURCE_ONLY_CONTINUATION_INSTALLED_NOT_DISPATCHED',
        snapshot=original.worker.SNAPSHOT.as_posix(),report=report,output_parent_writes=False,
        task_submissions=0,scientific_execution=False))
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--execute',action='store_true');args=parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state='PREPARED_ONLY_REQUIRES_NEW_AUTHORIZED_EXECUTION_OPPORTUNITY',
            snapshot=original.worker.SNAPSHOT.as_posix(),existing_result_parent=original.worker.OUTPUT.as_posix())))
        return 0
    code=2
    try:
        if Path.cwd().resolve()!=original.LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        report=execute();code=0
    except Exception as exc:
        report=dict(state='HOLD_SOURCE_ONLY_NO_REPLAY_OR_LATER_ACTION',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in original.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save('disposition',report);print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
