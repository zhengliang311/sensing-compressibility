"""New complete-account control integration for the same installed lower2 run."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import continue_stage1_v10k_seq18_lower2_fresh_admission_once_20261026_r2 as linked
import stage1_v10k_complete_account_source_20261026_r3 as complete_account

original=linked.original
BASE=original.LOCAL/"logs/stage1_v10k_seq18_lower2_complete_account_20261028_r3"
ORIGINAL_RUN,MEMBERS,RESOURCE_SOURCE=linked.ORIGINAL_RUN,linked.MEMBERS,linked.RESOURCE_SOURCE
ACCOUNT_SOURCE,ACCOUNT_STDOUT_LIMIT=complete_account.ACCOUNT_SOURCE,complete_account.ACCOUNT_STDOUT_LIMIT
ACCOUNT_SCOPE="stage1_v10k_complete_account_source_20261026_r3"
held_report=linked.held_report


def save(label,value):
    with Path(str(BASE)+"."+label+".json").open("x",encoding="utf-8") as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write("\n")


def load(label):return json.loads(Path(str(BASE)+"."+label+".json").read_text(encoding="utf-8"))



def bound_original():
    # Consume the retained small disposition, not the257-row incomplete account again.
    c,manifest=linked.bound_original()
    failed=linked.load("prepare_disposition")
    proof=json.loads((original.LOCAL/"logs/stage1_v10k_lower2_linked_account_cap_independent_qualification_20261026_r2.json").read_text(encoding="utf-8"))
    actual=proof.get("actual",{})
    if (failed.get("state")!="HOLD_LINKED_LOWER2_FAILED_OR_UNCERTAIN_NO_LATER_REMOTE_OR_CLI"
            or proof.get("state")!="PASS_INCOMPLETE_ACCOUNT_OBSERVATION_CAP_CLASSIFICATION_ONLY" or proof.get("independent")!="PASS"
            or (actual.get("node"),actual.get("uid"),actual.get("gid"),actual.get("remote_exit"),actual.get("observation_complete"),actual.get("captured_process_rows"))!=(
                "node001",1004,1008,2,False,257)
            or actual.get("errors")!=["own-user process metadata exceeds256 processes"] or ACCOUNT_STDOUT_LIMIT!=524288):
        raise RuntimeError("retained originalr2 incomplete-account-cap disposition differs")
    return c,manifest


def request(c,session,label,source,*args,node=None):
    # Explicit shared helper for this new account source; never alter old globals.
    limit=ACCOUNT_STDOUT_LIMIT if source==ACCOUNT_SOURCE else 262144
    command=original.access.transport.python_command(source,*args,environment=original.ENV)
    reply=session.node(node,command,timeout=60) if node else session.login(command,timeout=60)
    original.save(c,label,dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>limit:
        raise RuntimeError("new complete-account selected request incomplete; no later remote or CLI or replay")
    return json.loads(reply.stdout)


def result_context(c):
    # Explicit request context only; original module globals and actual paths stay unchanged.
    return dict(c,base=BASE)



def prepare():
    c,manifest=bound_original();original.require_unattempted(c);request_context=result_context(c)
    save("preparation_intent",dict(state="COMPLETE_ACCOUNT_LINKED_FRESH_ADMISSION_CONSUMED_BEFORE_SESSION",run_id=ORIGINAL_RUN,
        original_manifest=str(c["base"].relative_to(original.LOCAL)).replace("\\","/")+".manifest.json",
        installed_members=MEMBERS,new_installation=False,new_run_or_coordinate=False,account_source_scope=ACCOUNT_SCOPE))
    accounts,decisions,resources,ready={},{},{},[]
    keys={name:Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2","GPU1","311linux","HPC")}
    with original.access.KeyObservationSession(keys) as session:
        pre=request(request_context,session,"target_before",original.TARGET_SOURCE,original.ROOT,c["target"]["prefix"],c["snapshot"],"1")
        if pre.get("existing") or pre.get("coordinate_family_complete") is not True:
            raise RuntimeError("same lower2 current-and-earlier coordinate family occupied/incomplete")
        for node in original.NODES:
            facts=request(request_context,session,"account_"+node,ACCOUNT_SOURCE,node,"-1",node=node)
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
        linked_from_original_installed_manifest=True,original_prepare_replayed=False,complete_account_source_scope=ACCOUNT_SCOPE)
    save("prepared",prepared);return prepared



def submit_prepared(c,prepared,prepared_record):
    # Four real targets share only this original actual-namespace CLI operation.
    original.validate_local_target(c);original.require_release_order(c);original.require_unattempted(c)
    if prepared.get("complete_account_source_scope")!=ACCOUNT_SCOPE:raise RuntimeError("new complete-account preparation provenance required")
    argv=original.submission_argv(c,prepared)
    original.save(c,"submission_intent",dict(state="SOLE_ORIGINAL_TARGET_CONSUMED_FROM_COMPLETE_ACCOUNT_FRESH_ADMISSION",argv=argv,
        prepared=prepared,linked_prepared=prepared_record,result_sync=False))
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
        raise RuntimeError("original target CLI launch/capture uncertain; no replay") from exc
    original.save(c,"submission_result",result);ids=re.findall(r"submitted (t\d+)",result["stdout"],re.IGNORECASE)
    if uncertain or code or result["stderr"] or any(len(body)>65536 for body in bodies) or len(ids)!=1:
        raise RuntimeError("original target sole queue outcome unconfirmed; preserve/no replay")
    actual=original.records.exact_queue_records(ids)[ids[0]]
    if (actual.get("signature"),actual.get("cmd"),actual.get("cwd"),actual.get("cpu_cores"),actual.get("ram_mb"),actual.get("allowed_nodes"),actual.get("max_auto_retry"))!=(
            c["signature"],prepared["command"],original.ROOT,12,65536,prepared["allowed_nodes"],0):
        raise RuntimeError("original target scheduler identity/resources differ")
    receipt=dict(prepared,state="NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED",task_id=ids[0],cpu_cores=12,ram_mib=65536,
        max_auto_retry=0,result_sync=False,scientific_acceptance=False)
    original.save(c,"receipt",receipt);return receipt


def submit():
    c,_manifest=bound_original()
    receipt=submit_prepared(c,load("prepared"),str(BASE.relative_to(original.LOCAL)).replace("\\","/")+".prepared.json")
    save("receipt",receipt);return receipt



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
