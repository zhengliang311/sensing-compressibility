"""First complete-account preparation for the original unattempted14/16/20 targets."""
import argparse
import ast
import base64
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import continue_stage1_v10k_seq18_lower2_complete_account_once_20261028_r3 as complete

original=complete.original
RIGHTS=("seq14_right","seq16_right","seq20_right")
ENTRY="prepare_submit_stage1_v10k_three_rights_complete_account_once_20261028_r3"


def context(key):
    if key not in RIGHTS:raise RuntimeError("only original unattempted right14/16/20 are supported")
    return original.context(key)


def held(c,run_id,reason,installed):
    return dict(state="NEW_RIGHT_EXPECTED_ADMISSION_HOLD_NO_ACTUAL_SUBMISSION",target_key=c["key"],run_id=run_id,
        reason=reason,actual_opportunity="UNATTEMPTED",selected_requests_complete=True,transport_failure_or_uncertainty=False,
        source_members_installed=installed,entry_finished_without_following_remote_or_cli=True,scientific_execution=False)


def prepare(c):
    config=original.validate_local_target(c);original.require_release_order(c);original.require_unattempted(c)
    if Path(str(c["base"])+".preparation_intent.json").exists():raise RuntimeError("original right preparation consumed; no replay or replacement snapshot")
    run_id=c["target"]["run_prefix"]+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime());manifest=dict(config,run_id=run_id)
    source=(original.LOCAL/"scripts/revision"/original.WORKER).read_bytes();ast.parse(source,feature_version=(3,10))
    body=(json.dumps(manifest,sort_keys=True,allow_nan=False)+"\n").encode()
    members=[dict(name=original.WORKER,bytes=len(source)),dict(name="configs/target.json",bytes=len(body))]
    wire=json.dumps([dict(row,body_base64=base64.b64encode(data).decode("ascii")) for row,data in zip(members,(source,body))]).encode("ascii")
    if len(wire)>65536:raise RuntimeError("original right worker/manifest wire exceeds64KiB")
    original.save(c,"preparation_intent",dict(state="CONSUMED_BEFORE_SESSION",target_key=c["key"],run_id=run_id,members=members,
        retained_unknown_nodes=list(original.RETAINED_UNKNOWN_NODES),scientific_execution=False,new_complete_account_entry=ENTRY,
        complete_account_source_scope=complete.ACCOUNT_SCOPE,original_prepare_called=False))
    original.save(c,"manifest",manifest)
    accounts,decisions,resources,ready={},{},{},[]
    keys={key:Path(r"C:\Users\Liang\.ssh\id_ed25519") for key in ("GPU2","GPU1","311linux","HPC")}
    with original.access.KeyObservationSession(keys) as session:
        pre=complete.request(c,session,"preinstall_target",original.TARGET_SOURCE,original.ROOT,c["target"]["prefix"],c["snapshot"],"0")
        if pre.get("existing") or pre.get("coordinate_family_complete") is not True:
            raise RuntimeError("original right current-and-earlier coordinate family occupied/incomplete")
        for node in original.NODES:
            facts=complete.request(c,session,"account_"+node,complete.ACCOUNT_SOURCE,node,"-1",node=node)
            original.access.passive_account_bound_summary(facts);accounts[node]=facts
        current=original.admission.current_records();original.save(c,"scheduler_after_account",current)
        reservations=original.reservation_snapshot();original.save(c,"long_spectrum_reservations_after_account",reservations)
        blocked=original.reserved_nodes(reservations)
        for node in original.NODES:
            decision=original.admission.classify_node(node,[row for row in current if row["node"]==node],accounts[node])
            if node in blocked or len(reservations)>=6:
                decision.update(eligible=False,reason="NODE_RESERVED_BY_QUEUED_OR_ACTIVE_V10K_OR_SIX_INTERVAL_LIMIT",exit_items=[])
            if decision["eligible"] and decision["exit_items"]:
                items=[{key:row[key] for key in ("id","exit_status_path","exit_status_token")} for row in decision["exit_items"]]
                exits=complete.request(c,session,"original_exits_"+node,original.admission.EXIT_SOURCE,node,json.dumps(items),node=node)
                if not original.admission.exits_eligible(node,items,exits):
                    decision.update(eligible=False,reason="NODE_UNKNOWN_ORIGINAL_EXIT_EXCLUDED")
            decisions[node]=decision
        after=original.admission.current_records();original.save(c,"scheduler_after_exits",after)
        for node in original.admission.changed_nodes(current,after):
            decisions[node].update(eligible=False,reason="NODE_ALLOCATION_IDENTITY_CHANGED_AFTER_ACCOUNT")
        original.save(c,"node_account_decisions",dict(nodes=decisions,retained_unknown_nodes=list(original.RETAINED_UNKNOWN_NODES),other_projects_queue_modified=False))
        if not any(row["eligible"] for row in decisions.values()):
            return held(c,run_id,"No fresh eligible account/queued-reservation candidate; no installation or actual submission",False)
        if any(not 0<=time.time()-row["captured_at_epoch"]<=120 for row in accounts.values()):
            return held(c,run_id,"Complete account evidence expired before first original-right installation",False)
        command=original.access.transport.python_command(original.INSTALL_SOURCE,original.ROOT+"/"+c["snapshot"],
            json.dumps([original.WORKER,"configs/target.json"]),environment={"PYTHONDONTWRITEBYTECODE":"1"})
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=60)
        stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=original.access.transport.Result(original.access.transport.channel_text(stdout.read(65537),"new right install stdout"),
            original.access.transport.channel_text(stderr.read(65537),"new right install stderr"),stdout.channel.recv_exit_status())
        original.save(c,"installation",dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
            raise RuntimeError("original right first installation incomplete; no later request/replay")
        installed=json.loads(reply.stdout)
        if (installed.get("state"),installed.get("members"),installed.get("first_copy_bytes_compared"))!=(
                "NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY",members,True):raise RuntimeError("original right first installation unconfirmed")
        for node in original.NODES:
            facts=complete.request(c,session,"resources_"+node,original.NODE_SOURCE,original.ROOT,node,c["snapshot"],run_id,original.WORKER,c["key"],
                json.dumps(members),"1" if decisions[node]["eligible"] else "0",node=node)
            if (facts.get("node")!=node or facts.get("dependencies_visible") is not True or facts.get("scientific_execution") is not False
                    or facts.get("accepted_assets_rehashed") is not False):raise RuntimeError("original right node visibility/resource scope differs")
            if facts.get("state")=="NEW_TARGET_READY_MEASURED_CORE_RESOURCES_ONLY" and decisions[node]["eligible"]:
                ready.append(node);resources[node]=facts["facts"]
            elif facts.get("state") not in ("NEW_TARGET_DEPENDENCIES_VISIBLE_NODE_EXCLUDED","NEW_TARGET_HELD_MEASURED_CORE_RESOURCES_ONLY"):
                raise RuntimeError("original right node disposition differs")
        post=complete.request(c,session,"postinstall_target",original.TARGET_SOURCE,original.ROOT,c["target"]["prefix"],c["snapshot"],"1")
        if post.get("existing") or post.get("coordinate_family_complete") is not True:
            raise RuntimeError("original right postinstall coordinate family occupied/incomplete")
        final=original.admission.current_records();original.save(c,"scheduler_at_final",final)
        reserved=original.reservation_snapshot();original.save(c,"long_spectrum_reservations_at_final",reserved)
        blocked=original.admission.changed_nodes(current,final)|original.reserved_nodes(reserved)
        legacy={"RUNNING","COMPLETING","CONFIGURING","RESIZING","SUSPENDED"}
        ready=[node for node in ready if node not in blocked and len(reserved)<6 and not any(
            row["user"] in original.OWN_LEGACY_USERS and row["state"] in legacy and original.access.legacy_contains_node(row["nodes"],node) for row in post["queue"])]
        original.save(c,"legacy_overlap_decisions",dict(allowed_nodes=ready,blocked_nodes=sorted(blocked),
            foreign_active_rows_not_whole_node_veto=[row for row in post["queue"] if row["user"] not in original.OWN_LEGACY_USERS]))
        if any(not 0<=time.time()-row["captured_at_epoch"]<=120 for row in accounts.values()):
            return held(c,run_id,"Complete account evidence expired before original-right singleton preparation",True)
    if not ready:return held(c,run_id,"No original measured12physical/24logical/96GiB/13lock candidate",True)
    selected=ready[0]
    prepared=dict(state="NEW_TARGET_PREPARED_NOT_SUBMITTED",target_key=c["key"],run_id=run_id,prefix=c["target"]["prefix"],interval=c["target"]["interval"],
        signature=c["signature"],command=original.phase_command(c,run_id),allowed_nodes=[selected],source_members=members,complete_account_nodes=list(original.NODES),
        candidate_node_accounts=decisions,resource_facts={selected:resources[selected]},account_reconciled_for_allowed_nodes=True,
        worker_reobserves_and_holds_resources=True,expected_count=None,startup_order=original.STARTUP_ORDER,prepared_at_epoch=time.time(),scientific_acceptance=False,
        complete_account_source_scope=complete.ACCOUNT_SCOPE,new_complete_account_entry=ENTRY,original_prepare_called=False)
    original.save(c,"prepared",prepared);return prepared


def submit(c):
    return complete.submit_prepared(c,original.load(c,"prepared"),str(c["base"].relative_to(original.LOCAL)).replace("\\","/")+".prepared.json")


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target",choices=RIGHTS);parser.add_argument("phase",choices=("prepare","submit"));args=parser.parse_args(argv);c=context(args.target);code=2
    try:
        if Path.cwd().resolve()!=original.LOCAL.resolve():raise RuntimeError("canonical cwd required")
        report=prepare(c) if args.phase=="prepare" else submit(c);code=0
    except Exception as exc:
        report=dict(state="HOLD_NEW_RIGHT_FAILED_OR_UNCERTAIN_NO_LATER_REMOTE_OR_CLI",target_key=args.target,error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in original.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    original.save(c,args.phase+"_disposition",report);print(json.dumps(report,sort_keys=True));return code


if __name__=="__main__":raise SystemExit(main())
