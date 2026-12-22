"""Fresh admission of the installed, never-submitted lower seq18 child."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq18_lower1_once_20261021_r1 as original

BASE=original.LOCAL/"logs/stage1_v10k_seq18_lower1_installed_measured_continuation_20261021_r2"
RETAINED_EXCLUSIONS={
    "node001":"RETAINED_UNKNOWN_NODE001_EXCLUDED_NOT_RESOLVED",
    "node004":"RETAINED_UNKNOWN_ORIGINAL_LAUNCH_EXIT_EXCLUDED_NOT_RESOLVED",
    "node005":"RETAINED_UNKNOWN_ORIGINAL_LAUNCH_EXIT_EXCLUDED_NOT_RESOLVED",
    "node006":"CONFIRMED_OWN_V10K_T18093_RUNNING_EXCLUDED_NOT_INTERFERED",
}
# The observed login identity is zndx/UID1004; the original project batch
# admission names zhengliang01. Neither is a foreign-user whole-node veto.
OWN_LEGACY_USERS=("zhengliang01","zndx")
ACTIVE={"RUNNING","COMPLETING","CONFIGURING","RESIZING","SUSPENDED"}


def save(label,value):
    with Path(str(BASE)+"."+label+".json").open("x",encoding="utf-8") as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write("\n")


def legacy_blocked_nodes(queue):
    return {node for node in original.NODES for row in queue
        if row["user"] in OWN_LEGACY_USERS and row["state"] in ACTIVE
        and original.access.legacy_contains_node(row["nodes"],node)}


def remaining_candidates(ready,queue,changed):
    blocked=legacy_blocked_nodes(queue)|set(changed)|set(RETAINED_EXCLUSIONS)
    return [node for node in ready if node not in blocked]


def installed_prerequisites():
    original.require_unattempted();config=original.validate_local_target()
    if Path(str(original.BASE)+".prepared.json").exists():
        raise RuntimeError("original sole lower-child preparation already published; no continuation replay")
    old=original.load("prepare_disposition")
    if (old.get("state"),old.get("error_type"),old.get("error"))!=(
            "HOLD_SEQ18_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY","RuntimeError",
            "no seq18 candidate meets current account/core/memory/locks/legacy admission"):
        raise RuntimeError("only the completed postinstall resource/legacy hold may continue")
    intent=original.load("preparation_intent");manifest=original.load("manifest")
    capture=original.load("installation")
    if capture.get("returncode") or capture.get("stderr") or len(capture.get("stdout","").encode())>65536:
        raise RuntimeError("old first source installation was not complete; no replay")
    installed=json.loads(capture["stdout"])
    members=intent.get("members")
    expected_names=[original.WORKER,"configs/seq18.json"]
    if (installed.get("state")!="SEQ18_TWO_NEW_MEMBERS_INSTALLED_ONLY"
            or installed.get("first_copy_bytes_compared") is not True
            or installed.get("members")!=members or not isinstance(members,list)
            or [row["name"] for row in members]!=expected_names
            or intent.get("state")!="CONSUMED_BEFORE_SESSION"
            or manifest.get("run_id")!=intent.get("run_id")
            or {key:value for key,value in manifest.items() if key!="run_id"}!=config):
        raise RuntimeError("actual installed two-member/run manifest lineage differs")
    return manifest,members


def request(session,label,source,*args,node=None):
    command=original.access.transport.python_command(source,*args,environment=original.ENV)
    reply=session.node(node,command,timeout=60) if node else session.login(command,timeout=60)
    save(label,dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,
        stdout=reply.stdout,stderr=reply.stderr))
    limit=524288 if source==original.access.ACCOUNT_BOUND_SOURCE else 262144
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>limit:
        raise RuntimeError("installed lower-child selected request incomplete; no later request/replay")
    return json.loads(reply.stdout)


def prepare():
    manifest,members=installed_prerequisites();run_id=manifest["run_id"]
    save("prepare_intent",dict(state="CONSUMED_BEFORE_FRESH_INSTALLED_SOURCE_ADMISSION",run_id=run_id,
        original_submit_unattempted=True,source_installation_replayed=False,
        retained_exclusions=RETAINED_EXCLUSIONS,foreign_user_slurm_is_whole_node_veto=False))
    keys={name:Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2","GPU1","311linux","HPC")}
    accounts,decisions,resource_facts,ready={},{},{},[]
    with original.access.KeyObservationSession(keys) as session:
        pre=request(session,"pre_target",original.TARGET_SOURCE,
            original.ROOT,original.PREFIX,original.SNAPSHOT,"1")
        if pre.get("existing") or pre.get("coordinate_family_complete") is not True:
            raise RuntimeError("installed lower-child target/failed-parent family incomplete or occupied")
        for node in original.NODES:
            facts=request(session,"account_"+node,original.access.ACCOUNT_BOUND_SOURCE,node,"-1",node=node)
            original.access.passive_account_bound_summary(facts);accounts[node]=facts
        current=original.current_records();save("scheduler_after_account",current)
        for node in original.NODES:
            if node in RETAINED_EXCLUSIONS:
                decisions[node]=dict(eligible=False,reason=RETAINED_EXCLUSIONS[node],exit_items=[],live=[])
                continue
            decision=original.classify_node(node,[row for row in current if row["node"]==node],accounts[node])
            if decision["eligible"] and decision["exit_items"]:
                items=[{key:row[key] for key in ("id","exit_status_path","exit_status_token")}
                    for row in decision["exit_items"]]
                facts=request(session,"original_exits_"+node,original.EXIT_SOURCE,node,json.dumps(items),node=node)
                if not original.exits_eligible(node,items,facts):
                    decision.update(eligible=False,reason="NODE_UNKNOWN_ORIGINAL_EXIT_EXCLUDED")
            decisions[node]=decision
        after=original.current_records();save("scheduler_after_exits",after)
        for node in original.changed_nodes(current,after):
            decisions[node].update(eligible=False,reason="NODE_ALLOCATION_IDENTITY_CHANGED_AFTER_ACCOUNT")
        save("node_decisions",dict(nodes=decisions,retained_unknown_nodes_not_resolved=True,
            t18093_not_restarted_revalidated_or_interfered=True,queue_modified=False))
        for node in original.NODES:
            if not decisions[node]["eligible"]:continue
            facts=request(session,"resources_"+node,original.NODE_SOURCE,original.ROOT,node,
                original.SNAPSHOT,run_id,json.dumps(members),"1",node=node)
            if (facts.get("node")!=node or facts.get("dependencies_visible") is not True
                    or facts.get("scientific_execution") is not False or facts.get("accepted_assets_rehashed") is not False):
                raise RuntimeError("installed lower-child dependency/resource scope differs")
            if facts.get("state")=="SEQ18_READY_MEASURED_CORE_RESOURCES_ONLY":
                ready.append(node);resource_facts[node]=facts["facts"]
            elif facts.get("state")!="SEQ18_HELD_MEASURED_CORE_RESOURCES_ONLY":
                raise RuntimeError("installed lower-child resource disposition differs")
        post=request(session,"post_target",original.TARGET_SOURCE,
            original.ROOT,original.PREFIX,original.SNAPSHOT,"1")
        if post.get("existing") or post.get("coordinate_family_complete") is not True:
            raise RuntimeError("installed lower-child post-admission target occupied/incomplete")
        final=original.current_records();save("scheduler_at_final",final)
        changed=original.changed_nodes(current,final)
        final_ready=remaining_candidates(ready,post["queue"],changed)
        save("final_candidate_decisions",dict(resource_ready_nodes=ready,allowed_nodes=final_ready,
            changed_nodes=sorted(changed),own_legacy_overlap_nodes=sorted(legacy_blocked_nodes(post["queue"])),
            retained_exclusions=RETAINED_EXCLUSIONS,
            foreign_legacy_rows_not_whole_node_veto=[row for row in post["queue"] if row["user"] not in OWN_LEGACY_USERS]))
        if any(not 0<=time.time()-facts["captured_at_epoch"]<=120 for facts in accounts.values()):
            raise RuntimeError("fresh six-node account evidence expired before installed-source preparation")
    if not final_ready:raise RuntimeError("no installed lower-child candidate passes fresh account/core/memory/locks/own-legacy admission")
    prepared=dict(state="SEQ18_PREPARED_NOT_SUBMITTED",run_id=run_id,prefix=original.PREFIX,
        interval=[.9625,.96875],signature=original.SIGNATURE,command=original.phase_command(run_id),
        allowed_nodes=final_ready,source_members=members,complete_account_nodes=list(original.NODES),
        candidate_node_accounts=decisions,resource_facts=resource_facts,
        account_reconciled_for_allowed_nodes=True,excluded_node001_not_resolved=True,
        worker_reobserves_and_holds_resources=True,failed_parent_task="t13492",upper_child_held=True,
        prepared_at_epoch=time.time(),scientific_acceptance=False,source_installation_replayed=False,
        installed_source_continuation=str(BASE.relative_to(original.LOCAL)),retained_exclusions=RETAINED_EXCLUSIONS)
    original.submission_argv(prepared)
    original.save("prepared",prepared)  # Its first publication; original actual submit remains the same sole opportunity.
    save("prepared",prepared)
    return prepared


def submit():
    original.require_unattempted()
    linked=json.loads(Path(str(BASE)+".prepared.json").read_text(encoding="utf-8"))
    if linked!=original.load("prepared") or linked.get("source_installation_replayed") is not False:
        raise RuntimeError("original sole submit must bind this exact fresh installed-source preparation")
    return original.submit()  # Unattempted original actual mode only; never its consumed prepare mode.


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("phase",choices=("prepare","submit"))
    args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=original.LOCAL.resolve():raise RuntimeError("canonical project cwd required")
        report=prepare() if args.phase=="prepare" else submit();code=0
    except Exception as exc:
        report=dict(state="HOLD_LOWER_CHILD_INSTALLED_CONTINUATION_NO_LATER_REQUEST_OR_REPLAY",error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in original.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save(args.phase+"_disposition",report);print(json.dumps(report,sort_keys=True));return code


if __name__=="__main__":raise SystemExit(main())
