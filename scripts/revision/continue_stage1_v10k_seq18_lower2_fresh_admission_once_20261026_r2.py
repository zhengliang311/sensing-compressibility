"""One linked fresh admission for the installed, unsubmitted lower2 identity."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_released_targets_verifiedfirst_once_20261026_r1 as original

BASE=original.LOCAL/"logs/stage1_v10k_seq18_lower2_linked_admission_20261026_r2"
ORIGINAL_RUN="seq18_lower2_verifiedfirst_09687500_09718750_r2_scheduleurm_20261026T032314Z"
MEMBERS=[dict(name=original.WORKER,bytes=26148),dict(name="configs/target.json",bytes=6559)]
RESOURCE_SOURCE=r'''
import importlib.util,json,os,pathlib,socket,sys
root=pathlib.Path(sys.argv[1]);node,snapshot,worker,run_id=sys.argv[2:6]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('linked lower2 resource host/account differs')
spec=importlib.util.spec_from_file_location('installed_lower2_linked_admission',root/snapshot/worker)
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
with (root/snapshot/'configs/target.json').open('rb') as stream:body=stream.read(65537)
if not 0<len(body)<=65536:raise RuntimeError('original installed lower2 manifest not small')
manifest=json.loads(body)
if manifest.get('target_key')!='seq18_lower2' or w.validate_work_order(manifest)!=run_id:raise RuntimeError('same installed lower2 work order/run differs')
report=dict(state='LINKED_LOWER2_MEASURED_ADMISSION_HELD',node=node,uid=1004,gid=1008,run_id=run_id,
 scientific_execution=False,installed_members_reinstalled_or_rehashed=False,numeric_idle_pair_count=None)
try:report.update(state='LINKED_LOWER2_MEASURED_ADMISSION_READY',facts=w.prepare_cpu_selection(root,node,manifest))
except w.v3.DirectRunError as exc:report['reason']=str(exc)
print(json.dumps(report,sort_keys=True))
'''


def save(label,value):
    with Path(str(BASE)+"."+label+".json").open("x",encoding="utf-8") as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write("\n")


def load(label):return json.loads(Path(str(BASE)+"."+label+".json").read_text(encoding="utf-8"))


def bound_original():
    c=original.context("seq18_lower2")
    manifest=original.load(c,"manifest");intent=original.load(c,"preparation_intent")
    installed=original.load(c,"installation");held=original.load(c,"prepare_disposition")
    current_config=json.loads(c["config"].read_text(encoding="utf-8"))
    if (manifest!=dict(current_config,run_id=ORIGINAL_RUN) or intent.get("run_id")!=ORIGINAL_RUN
            or intent.get("target_key")!="seq18_lower2" or intent.get("members")!=MEMBERS
            or installed.get("returncode")!=0 or installed.get("stderr")!=""
            or json.loads(installed["stdout"])!=dict(state="NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY",members=MEMBERS,first_copy_bytes_compared=True,scientific_execution=False)
            or held.get("state")!="HOLD_NEW_TARGET_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY" or held.get("target_key")!="seq18_lower2"):
        raise RuntimeError("same installed lower2 manifest/run/copy/resource-hold lineage differs")
    proof=json.loads((original.LOCAL/"logs/stage1_v10k_seq18_lower2_resource_hold_independent_qualification_20261026_r1.json").read_text(encoding="utf-8"))
    if proof.get("state")!="PASS_ACTUAL_NEW_PREPARATION_RESOURCE_HOLD_ONLY" or proof.get("independent")!="PASS":
        raise RuntimeError("original complete resource-hold disposition required")
    return c,manifest


def result_context(c):
    # Explicit request context only; original module globals and actual paths stay unchanged.
    return dict(c,base=BASE)


def held_report(reason):
    return dict(state="LINKED_LOWER2_EXPECTED_ADMISSION_HOLD_NO_ACTUAL_SUBMISSION",reason=reason,
        target_key="seq18_lower2",run_id=ORIGINAL_RUN,actual_opportunity="UNATTEMPTED",
        selected_requests_complete=True,transport_failure_or_uncertainty=False,
        entry_finished_without_following_remote_or_cli=True,scientific_execution=False)


def prepare():
    c,manifest=bound_original();original.require_unattempted(c);request_context=result_context(c)
    save("preparation_intent",dict(state="LINKED_FRESH_ADMISSION_CONSUMED_BEFORE_SESSION",run_id=ORIGINAL_RUN,
        original_manifest=str(c["base"].relative_to(original.LOCAL)).replace("\\","/")+".manifest.json",
        installed_members=MEMBERS,new_installation=False,new_run_or_coordinate=False))
    accounts,decisions,resources,ready={},{},{},[]
    keys={name:Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2","GPU1","311linux","HPC")}
    request=original.request
    with original.access.KeyObservationSession(keys) as session:
        pre=request(request_context,session,"target_before",original.TARGET_SOURCE,original.ROOT,c["target"]["prefix"],c["snapshot"],"1")
        if pre.get("existing") or pre.get("coordinate_family_complete") is not True:
            raise RuntimeError("same lower2 current-and-earlier coordinate family occupied/incomplete")
        for node in original.NODES:
            facts=request(request_context,session,"account_"+node,original.access.ACCOUNT_BOUND_SOURCE,node,"-1",node=node)
            original.access.passive_account_bound_summary(facts);accounts[node]=facts
        current=original.admission.current_records();save("scheduler_after_account",current)
        reservations=original.reservation_snapshot();save("long_spectrum_reservations_after_account",reservations)
        blocked=original.reserved_nodes(reservations)
        for node in original.NODES:
            decision=original.admission.classify_node(node,[row for row in current if row["node"]==node],accounts[node])
            if node in blocked or len(reservations)>=6:
                decision.update(eligible=False,reason="NODE_RESERVED_BY_QUEUED_OR_ACTIVE_V10K_OR_SIX_INTERVAL_LIMIT",exit_items=[])
            if decision["eligible"] and decision["exit_items"]:
                items=[{key:row[key] for key in ("id","exit_status_path","exit_status_token")} for row in decision["exit_items"]]
                exits=request(request_context,session,"original_exits_"+node,original.admission.EXIT_SOURCE,node,json.dumps(items),node=node)
                if not original.admission.exits_eligible(node,items,exits):
                    decision.update(eligible=False,reason="NODE_UNKNOWN_ORIGINAL_EXIT_EXCLUDED")
            decisions[node]=decision
        after=original.admission.current_records();save("scheduler_after_exits",after)
        for node in original.admission.changed_nodes(current,after):
            decisions[node].update(eligible=False,reason="NODE_ALLOCATION_IDENTITY_CHANGED_AFTER_ACCOUNT")
        save("node_account_decisions",dict(nodes=decisions,retained_unknown_nodes=list(original.RETAINED_UNKNOWN_NODES)))
        if not any(row["eligible"] for row in decisions.values()):
            return held_report("No fresh eligible account/queued-reservation candidate; installed identity retained")
        if any(not 0<=time.time()-row["captured_at_epoch"]<=120 for row in accounts.values()):
            return held_report("Complete account evidence expired before linked resource admission")
        for node in original.NODES:
            if not decisions[node]["eligible"]:continue
            facts=request(request_context,session,"fresh_resources_"+node,RESOURCE_SOURCE,original.ROOT,node,c["snapshot"],original.WORKER,ORIGINAL_RUN,node=node)
            if ((facts.get("node"),facts.get("uid"),facts.get("gid"),facts.get("run_id"))!=(node,1004,1008,ORIGINAL_RUN)
                    or facts.get("scientific_execution") is not False or facts.get("installed_members_reinstalled_or_rehashed") is not False):
                raise RuntimeError("linked lower2 measured admission identity/scope differs")
            if facts.get("state")=="LINKED_LOWER2_MEASURED_ADMISSION_READY":
                ready.append(node);resources[node]=facts["facts"]
            elif facts.get("state")!="LINKED_LOWER2_MEASURED_ADMISSION_HELD":
                raise RuntimeError("linked lower2 measured admission disposition differs")
        post=request(request_context,session,"target_after",original.TARGET_SOURCE,original.ROOT,c["target"]["prefix"],c["snapshot"],"1")
        if post.get("existing") or post.get("coordinate_family_complete") is not True:
            raise RuntimeError("same lower2 post-admission coordinate family occupied/incomplete")
        final=original.admission.current_records();save("scheduler_at_final",final)
        reservations=original.reservation_snapshot();save("long_spectrum_reservations_at_final",reservations)
        blocked=original.admission.changed_nodes(current,final)|original.reserved_nodes(reservations)
        legacy={"RUNNING","COMPLETING","CONFIGURING","RESIZING","SUSPENDED"}
        ready=[node for node in ready if node not in blocked and len(reservations)<6 and not any(
            row["user"] in original.OWN_LEGACY_USERS and row["state"] in legacy and original.access.legacy_contains_node(row["nodes"],node) for row in post["queue"])]
        save("final_node_decisions",dict(ready=ready,blocked_nodes=sorted(blocked),foreign_active_rows_not_whole_node_veto=[row for row in post["queue"] if row["user"] not in original.OWN_LEGACY_USERS]))
        if any(not 0<=time.time()-row["captured_at_epoch"]<=120 for row in accounts.values()):
            return held_report("Complete account evidence expired before linked singleton preparation")
    if not ready:return held_report("No original measured12physical/24logical/96GiB/13lock candidate")
    node=ready[0]
    prepared=dict(state="NEW_TARGET_PREPARED_NOT_SUBMITTED",target_key=c["key"],run_id=ORIGINAL_RUN,prefix=c["target"]["prefix"],interval=c["target"]["interval"],
        signature=c["signature"],command=original.phase_command(c,ORIGINAL_RUN),allowed_nodes=[node],source_members=MEMBERS,
        complete_account_nodes=list(original.NODES),candidate_node_accounts=decisions,resource_facts={node:resources[node]},
        account_reconciled_for_allowed_nodes=True,worker_reobserves_and_holds_resources=True,expected_count=None,
        startup_order=original.STARTUP_ORDER,prepared_at_epoch=time.time(),scientific_acceptance=False,
        linked_from_original_installed_manifest=True,original_prepare_replayed=False)
    save("prepared",prepared);return prepared


def submit():
    c,_manifest=bound_original();original.validate_local_target(c);original.require_unattempted(c)
    prepared=load("prepared");argv=original.submission_argv(c,prepared)
    original.save(c,"submission_intent",dict(state="SOLE_ORIGINAL_LOWER2_CONSUMED_FROM_LINKED_FRESH_ADMISSION",argv=argv,
        prepared=prepared,linked_prepared=str(BASE.relative_to(original.LOCAL)).replace("\\","/")+".prepared.json",result_sync=False))
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(original.records.STATE),SCHEDULEURM_NODES_FILE=str(original.records.STATE/"nodes.json"),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in original.access.PASSWORD_ENVIRONMENTS:environment.pop(name,None)
    paths=[Path(str(c["base"])+".submission_"+label+".txt") for label in ("stdout","stderr")]
    uncertain,code=False,None
    try:
        with paths[0].open("x",encoding="utf-8") as out,paths[1].open("x",encoding="utf-8") as err:
            process=subprocess.Popen(argv,cwd=original.LOCAL,env=environment,stdout=out,stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
            try:code=process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                uncertain=True;process.kill()
                try:code=process.wait(timeout=5)
                except subprocess.TimeoutExpired:pass
        bodies=[]
        for path in paths:
            with path.open("rb") as stream:bodies.append(stream.read(65537))
        result=dict(returncode=code,stdout=bodies[0].decode(),stderr=bodies[1].decode(),uncertain=uncertain)
    except Exception as exc:
        original.save(c,"submission_result",dict(uncertain=True,error_type=type(exc).__name__,error=str(exc)))
        raise RuntimeError("original lower2 CLI launch/capture uncertain; no replay") from exc
    original.save(c,"submission_result",result);ids=re.findall(r"submitted (t\d+)",result["stdout"],re.IGNORECASE)
    if uncertain or code or result["stderr"] or any(len(body)>65536 for body in bodies) or len(ids)!=1:
        raise RuntimeError("original lower2 sole queue outcome unconfirmed; preserve/no replay")
    actual=original.records.exact_queue_records(ids)[ids[0]]
    if (actual.get("signature"),actual.get("cmd"),actual.get("cwd"),actual.get("cpu_cores"),actual.get("ram_mb"),actual.get("allowed_nodes"),actual.get("max_auto_retry"))!=(
            c["signature"],prepared["command"],original.ROOT,12,65536,prepared["allowed_nodes"],0):
        raise RuntimeError("original lower2 scheduler identity/resources differ")
    receipt=dict(prepared,state="NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED",task_id=ids[0],cpu_cores=12,ram_mib=65536,
        max_auto_retry=0,result_sync=False,scientific_acceptance=False)
    original.save(c,"receipt",receipt);save("receipt",receipt);return receipt


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("phase",choices=("prepare","submit"));args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=original.LOCAL.resolve():raise RuntimeError("canonical cwd required")
        report=prepare() if args.phase=="prepare" else submit();code=0
    except Exception as exc:
        report=dict(state="HOLD_LINKED_LOWER2_FAILED_OR_UNCERTAIN_NO_LATER_REMOTE_OR_CLI",error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in original.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save(args.phase+"_disposition",report);print(json.dumps(report,sort_keys=True));return code


if __name__=="__main__":raise SystemExit(main())
