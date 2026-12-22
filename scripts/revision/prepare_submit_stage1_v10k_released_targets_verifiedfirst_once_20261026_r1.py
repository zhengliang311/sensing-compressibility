"""Four independent new identities; fresh per-target account and singleton placement."""
import argparse
import ast
import base64
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq18_lower1_verifiedfirst_once_20261022_r1 as admission
access,records=admission.access,admission.records
LOCAL,ROOT,PYTHON,NODES=admission.LOCAL,admission.ROOT,admission.PYTHON,admission.NODES
RETAINED_UNKNOWN_NODES,OWN_LEGACY_USERS=admission.RETAINED_UNKNOWN_NODES,admission.OWN_LEGACY_USERS
ENV=dict(admission.ENV)
NAME="stage1_v10k_released_targets_verifiedfirst_20261026_r1"
WORKER=NAME+".py"
TARGETS=json.loads(r'''{"seq18_lower2":{"sequence":18,"prefix":"all4_w10_09687500_09718750_recert_r2","interval":[0.96875,0.971875],"parent_prefix":"all4_w10_09687500_09750000_recert_r2","child_index":1,"execution_role":"failed_child_bisection_lower","dependency_sequence":18,"dependency_prefix":"all4_w10_09625000_09687500_recert_r2","run_prefix":"seq18_lower2_verifiedfirst_09687500_09718750_r2_scheduleurm_","scientific_binding":{"accepted_lower":{"task_id":"t18549","node":"node002","run_id":"seq18_lower1_verifiedfirst_09625000_09687500_r2_scheduleurm_20261022T022519Z","prefix":"all4_w10_09625000_09687500_recert_r2","interval":[0.9625,0.96875],"count":119,"eigenvalue_min":0.9625058426192565,"eigenvalue_max":0.9686627669865958,"max_relative_residual":7.561279756505327e-8,"main_record":"logs/stage1_v10k_seq18_lower1_t18549_scientific_child_acceptance_20261023_r1.json","independent_record":"logs/stage1_v10k_seq18_lower1_t18549_independent_scientific_child_acceptance_20261023_r1.json","main_state":"SCIENTIFICALLY_ACCEPTED_CHILD_ONLY","independent_state":"SCIENTIFICALLY_ACCEPTED_SEQ18_LOWER1_CHILD_ONLY","main":"PASS","independent":"PASS"},"scalar":{"task_id":"t19682","node":"node003","main_record":"logs/stage1_v10k_seq18_midpoint_t19682_main_scalar_acceptance_20261025_r1.json","independent_record":"logs/stage1_v10k_seq18_midpoint_t19682_independent_scalar_acceptance_20261025_r1.json","main_state":"ACCEPTED_SCALAR_PREDECESSOR_ONLY","independent_state":"PASS_SCALAR_PREDECESSOR_ONLY","main":"PASS","spectral_difference":2.368242268957488e-10,"modal_difference":3.043289604764965e-7,"diagnostic_partition":[219,119,124],"upper_expected_count":null,"independent_completeness_witness":false},"real_cut":{"boundary":0.96875,"accepted_lower_max":0.9686627669865958,"historical_left_neighbor":0.9686627669615401,"historical_right_min":0.9687598662728427,"left_margin":0.00008723301340418654,"right_margin":0.000009866272842717905,"shared_gap":0.00009709928624690445,"observed_lower_count":119,"observed_right_count":124,"geometry_passed":true,"near_start_and_midpoint_counts":[0,0],"diagnostic_count_is_completeness_evidence":false},"failure_observation_record":"logs/stage1_v10k_seq18_upper1_t19717_terminal_failure_observation_20261026_r1.json","failed_parent":{"task_id":"t19717","node":"node003","run_id":"seq18_upper1_verifiedfirst_09687500_09750000_r2_scheduleurm_20261025T073814Z","prefix":"all4_w10_09687500_09750000_recert_r2","interval":[0.96875,0.975],"original_exit_code":1,"solver_returncode":1,"status":"quality_gate_failed","max_relative_residual":3.486538022683295e-7,"tol":1e-9,"residual_gate":1e-7,"diagnostic_n_eigenpairs":124,"scientific_acceptance":false},"bisection":{"split":0.971875,"lower_interval":[0.96875,0.971875],"upper_interval":[0.971875,0.975],"lower_first":true,"shared_midpoint_observed":false,"upper_state":"HOLD_UNTIL_NEW_LOWER_ACCEPTED_AND_REAL_MIDPOINT_REVIEWED","required_child_count":null,"parent_count_is_diagnostic_only":true}}},"seq14_right":{"sequence":14,"prefix":"all4_w10_09125000_09250000_recert_r2","interval":[0.9125,0.925],"parent_prefix":"all4_w10_0900_0925","child_index":2,"execution_role":"parallel_v3_sibling","dependency_sequence":13,"dependency_prefix":"all4_w10_09000000_09125000_recert_r2","run_prefix":"seq14_right_verifiedfirst_09125000_09250000_r2_scheduleurm_","scientific_binding":{"accepted_lower":{"sequence":13,"original_id":"19376","run_id":"seq13_09000000_09125000_r2_slurm_20261010T041036Z","prefix":"all4_w10_09000000_09125000_recert_r2","interval":[0.9,0.9125],"n_eigenpairs":157,"eigenvalue_min":0.90003527866327,"eigenvalue_max":0.9124877295563378,"state":"SCIENTIFICALLY_ACCEPTED_CHILD_ONLY","acceptance_record":"logs/stage1_v10k_seq13_19376_scientific_child_acceptance_20261011_0035_r1.json","acceptance_or_copy_repeated":false},"scalar":{"task_id":"t19722","node":"node003","original_exit_code":0,"original_exit_token_matches":true,"original_complete":"logs/stage1_v10k_five_parent_scalar_t19720_24_originals_20261025_r1/seq14.complete.json","remote_complete":"/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/logs/stage1_v10k_five_parent_scalar_comparisons_20261025_r1__seq14/complete.json","reported_comparison_passed":true,"spectral_match_max_abs":2.8325453094169006e-11,"modal_match_max_abs":1.9388405170239764e-7,"accepted_left_count":157,"focused_acceptance_pending":false,"main_and_independent_scalar_acceptance_available":true},"real_cut":{"boundary":0.9125,"accepted_left_max":0.9124877295563378,"historical_left_neighbor":0.9124877295846633,"historical_right_min":0.9125815357824978,"accepted_left_gap":0.000012270443662143471,"historical_right_gap":0.00008153578249781024,"actual_shared_gap":0.00009380622615995371,"near_start_count":0,"near_midpoint_count":0,"reported_geometry_passed":true,"diagnostic_upper_count":168,"expected_right_count":null,"diagnostic_count_is_completeness_evidence":false},"main_record":"logs/stage1_v10k_five_parent_scalar_main_disposition_20261025_r1.json","independent_record":"logs/stage1_v10k_five_parent_scalar_independent_disposition_20261025_r1.json"}},"seq16_right":{"sequence":16,"prefix":"all4_w10_08125000_08250000_recert_r2","interval":[0.8125,0.825],"parent_prefix":"all4_w10_080_0825","child_index":2,"execution_role":"parallel_v3_sibling","dependency_sequence":15,"dependency_prefix":"all4_w10_08000000_08125000_recert_r2","run_prefix":"seq16_right_verifiedfirst_08125000_08250000_r2_scheduleurm_","scientific_binding":{"accepted_lower":{"sequence":15,"original_id":"19391","run_id":"seq15_08000000_08125000_r2_slurm_20261010T170942Z","prefix":"all4_w10_08000000_08125000_recert_r2","interval":[0.8,0.8125],"n_eigenpairs":93,"eigenvalue_min":0.8001366405047114,"eigenvalue_max":0.8123392420851485,"state":"SCIENTIFICALLY_ACCEPTED_CHILD_ONLY","acceptance_record":"logs/stage1_v10k_seq15_19391_scientific_child_acceptance_20261015_r1.json","acceptance_or_copy_repeated":false},"scalar":{"task_id":"t19723","node":"node003","original_exit_code":0,"original_exit_token_matches":true,"original_complete":"logs/stage1_v10k_five_parent_scalar_t19720_24_originals_20261025_r1/seq16.complete.json","remote_complete":"/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/logs/stage1_v10k_five_parent_scalar_comparisons_20261025_r1__seq16/complete.json","reported_comparison_passed":true,"spectral_match_max_abs":7.031586424233183e-11,"modal_match_max_abs":4.0146920032846367e-7,"accepted_left_count":93,"focused_acceptance_pending":false,"main_and_independent_scalar_acceptance_available":true},"real_cut":{"boundary":0.8125,"accepted_left_max":0.8123392420851485,"historical_left_neighbor":0.8123392420877943,"historical_right_min":0.8125130367996358,"accepted_left_gap":0.00016075791485148372,"historical_right_gap":0.000013036799635823826,"actual_shared_gap":0.00017379471448730754,"near_start_count":0,"near_midpoint_count":0,"reported_geometry_passed":true,"diagnostic_upper_count":104,"expected_right_count":null,"diagnostic_count_is_completeness_evidence":false},"main_record":"logs/stage1_v10k_five_parent_scalar_main_disposition_20261025_r1.json","independent_record":"logs/stage1_v10k_five_parent_scalar_independent_disposition_20261025_r1.json"}},"seq20_right":{"sequence":20,"prefix":"all4_w10_10062500_10125000_recert_r2","interval":[1.00625,1.0125],"parent_prefix":"all4_w10_10000_10125","child_index":2,"execution_role":"parallel_v3_sibling","dependency_sequence":19,"dependency_prefix":"all4_w10_10000000_10062500_recert_r2","run_prefix":"seq20_right_verifiedfirst_10062500_10125000_r2_scheduleurm_","scientific_binding":{"accepted_lower":{"sequence":19,"original_id":"t18093","run_id":"seq19_10000000_10062500_r2_scheduleurm_20261020T032446Z","prefix":"all4_w10_10000000_10062500_recert_r2","interval":[1,1.00625],"n_eigenpairs":191,"eigenvalue_min":1.0000014067544718,"eigenvalue_max":1.0062419726425251,"state":"SCIENTIFICALLY_ACCEPTED_CHILD_ONLY","acceptance_record":"logs/stage1_v10k_seq19_scientific_child_acceptance_20261022_r1.json","acceptance_or_copy_repeated":false},"scalar":{"task_id":"t19724","node":"node003","original_exit_code":0,"original_exit_token_matches":true,"original_complete":"logs/stage1_v10k_five_parent_scalar_t19720_24_originals_20261025_r1/seq20.complete.json","remote_complete":"/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/logs/stage1_v10k_five_parent_scalar_comparisons_20261025_r1__seq20/complete.json","reported_comparison_passed":true,"spectral_match_max_abs":1.871969246280969e-11,"modal_match_max_abs":1.8853172467636625e-7,"accepted_left_count":191,"focused_acceptance_pending":false,"main_and_independent_scalar_acceptance_available":true},"real_cut":{"boundary":1.00625,"accepted_left_max":1.0062419726425251,"historical_left_neighbor":1.0062419726375884,"historical_right_min":1.006268523809792,"accepted_left_gap":0.000008027357474960084,"historical_right_gap":0.00001852380979183721,"actual_shared_gap":0.000026551167266797293,"near_start_count":0,"near_midpoint_count":0,"reported_geometry_passed":true,"diagnostic_upper_count":190,"expected_right_count":null,"diagnostic_count_is_completeness_evidence":false},"main_record":"logs/stage1_v10k_five_parent_scalar_main_disposition_20261025_r1.json","independent_record":"logs/stage1_v10k_five_parent_scalar_independent_disposition_20261025_r1.json"}}}''')
STARTUP_ORDER=["verify_dependency_hashes","observe_cpu_placement","acquire_locks","fresh_target_admission","setaffinity","run_science"]
TARGET_SOURCE=r'''
import json,os,pathlib,socket,subprocess,sys,time
root=pathlib.Path(sys.argv[1]);prefix,snapshot=sys.argv[2:4];installed=sys.argv[4]=='1'
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('new target host/account differs')
reply=subprocess.run(['squeue','-h','-o','%A|%u|%T|%N|%C'],capture_output=True,text=True,timeout=30)
if reply.returncode or reply.stderr or len(reply.stdout)>8192:raise RuntimeError('complete legacy allocation accounting unavailable')
rows=[]
for line in reply.stdout.splitlines():
    fields=line.strip().split('|')
    if len(fields)!=5 or not fields[4].isdigit():raise RuntimeError('legacy allocation row differs')
    rows.append(dict(job_id=fields[0],user=fields[1],state=fields[2],nodes=fields[3],logical_cpus=int(fields[4])))
coordinate=prefix.removeprefix('all4_w10_').removesuffix('_recert_r2')
families=('.slurm_runs/stage1_v10k','.direct_runs/stage1_v10k','.direct_dispatches/stage1_v10k',
 '.slurm_claims/stage1_v10k','.slurm_submit_intents/stage1_v10k','.slurm_submit_receipts/stage1_v10k',
 '.direct_claims/stage1_v10k','.direct_launch_intents/stage1_v10k','.direct_transition_claims/stage1_v10k_by_prefix',
 '.scheduleurm_runs/stage1_v10k','.scheduleurm_claims/stage1_v10k','.scheduleurm_launch_intents/stage1_v10k')
existing=[str(p.relative_to(root)) for family in families for p in (root/family).glob('*'+coordinate+'*')]
result=root/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'
existing.extend(str(p.relative_to(root)) for p in result.glob('*'+coordinate+'*'))
existing.extend(str(p.relative_to(root)) for p in (root/'logs').glob('*'+coordinate+'*'))
existing.extend(str(p.relative_to(root)) for p in (root/'code_snapshots').glob('*'+coordinate+'*'))
if (root/snapshot).exists() and not installed:existing.append(snapshot)
if (root/'.direct_locks/stage1_v10k_orphan_block.json').exists():existing.append('legacy_orphan_block')
existing.extend(str(p.relative_to(root)) for p in (root/'.direct_locks/stage1_v10k_orphans').glob('*.json'))
print(json.dumps(dict(hostname='zndx',uid=1004,gid=1008,captured_at_epoch=time.time(),queue=rows,
 existing=sorted(set(existing)),coordinate_family_complete=True,scientific_execution=False),sort_keys=True))
'''
INSTALL_SOURCE=r'''
import base64,json,os,pathlib,socket,sys
snapshot=pathlib.Path(sys.argv[1]);names=json.loads(sys.argv[2]);wire=sys.stdin.buffer.read(65537)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('released-target install host/account differs')
if len(wire)>65536 or snapshot.exists():raise RuntimeError('new released-target source wire oversized or snapshot occupied')
members=json.loads(wire)
if [row['name'] for row in members]!=names:raise RuntimeError('fixed released-target worker/manifest members differ')
snapshot.mkdir();(snapshot/'configs').mkdir();installed=[]
for row in members:
    body=base64.b64decode(row['body_base64'],validate=True)
    if len(body)!=row['bytes']:raise RuntimeError('released-target source length differs')
    path=snapshot/row['name']
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('released-target first source copy differs')
    installed.append(dict(name=row['name'],bytes=len(body)))
report=dict(state='NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY',members=installed,first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''
NODE_SOURCE=r'''
import importlib.util,json,os,pathlib,socket,sys
root=pathlib.Path(sys.argv[1]);node,snapshot,run_id,worker,key=sys.argv[2:7];members=json.loads(sys.argv[7]);eligible=sys.argv[8]=='1'
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new target node/account differs')
if not(root/snapshot/'SOURCE_READY.json').is_file():raise RuntimeError('new target source-ready metadata absent')
for row in members:
 path=root/snapshot/row['name']
 if not path.is_file() or not os.access(path,os.R_OK) or path.stat().st_size!=row['bytes']:raise RuntimeError('new target source visibility differs')
spec=importlib.util.spec_from_file_location('new_fixed_science',root/snapshot/worker);w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
manifest=json.loads((root/snapshot/'configs/target.json').read_text())
if manifest.get('target_key')!=key or w.validate_work_order(manifest)!=run_id:raise RuntimeError('new target manifest/run differs')
solver=w.imported_source_paths();files=[solver,root/w.RESOURCE_SNAPSHOT/'scripts/revision/stage1_v10k_seq17_half2_freshcore_worker_20261016.py',w.v3.PYTHON_BIN]
files += [root/path for path in w.v3.EXPECTED_HASHES]
if not all(path.is_file() and os.access(path,os.R_OK) for path in files):raise RuntimeError('original numerical/input files absent')
if (root/w.v3.CACHE_REL).stat().st_size!=2231800531:raise RuntimeError('original V10k cache size differs')
if pathlib.Path(sys.executable).resolve()!=w.v3.PYTHON_BIN.resolve() or sys.version.split()[0]!='3.10.14' or w.v3.np.__version__!='2.1.3':raise RuntimeError('original numerical runtime differs')
report=dict(state='NEW_TARGET_DEPENDENCIES_VISIBLE_NODE_EXCLUDED',node=node,scientific_execution=False,accepted_assets_rehashed=False,capacity_reserved=False,dependencies_visible=True)
if eligible:
 try:report.update(state='NEW_TARGET_READY_MEASURED_CORE_RESOURCES_ONLY',facts=w.prepare_cpu_selection(root,node,manifest))
 except w.v3.DirectRunError as exc:report.update(state='NEW_TARGET_HELD_MEASURED_CORE_RESOURCES_ONLY',reason=str(exc))
print(json.dumps(report,sort_keys=True))
'''


def context(key):
    if key not in TARGETS:raise RuntimeError("only four fixed new targets are supported")
    t=TARGETS[key];snapshot="code_snapshots/"+NAME+"__"+key
    return dict(key=key,target=t,base=LOCAL/("logs/stage1_v10k_"+key+"_verifiedfirst_20261026_r1.dispatch"),
        config=LOCAL/("configs/stage1_v10k_"+key+"_verifiedfirst_20261026_r1.json"),snapshot=snapshot,
        manifest=snapshot+"/configs/target.json",signature="sensing-compressibility/v10k-"+key+"-verifiedfirst-20261026-r1",
        coordinate=t["prefix"].removeprefix("all4_w10_").removesuffix("_recert_r2"))


def save(c,label,value):
    with Path(str(c["base"])+"."+label+".json").open("x",encoding="utf-8") as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write("\n")


def load(c,label):return json.loads(Path(str(c["base"])+"."+label+".json").read_text(encoding="utf-8"))


def require_fields(value,expected,label):
    if any(value.get(k)!=v for k,v in expected.items()):raise RuntimeError(label+" differs")


def validate_local_target(c):
    config=json.loads(c["config"].read_text(encoding="utf-8"));t=c["target"];key=c["key"]
    exact={k:v for k,v in t.items() if k!="run_prefix"}
    exact.update(schema=NAME,target_key=key,execution_protocol="scheduleurm_"+key+"_verifiedfirst_20261026_r1",
        requested_node=None,allowed_nodes=list(NODES),logical_cpu_list=None,code_snapshot=c["snapshot"],scheduler_task_id=None,
        expected_count=None,startup_order=STARTUP_ORDER)
    require_fields(config,exact,"fixed new target definition")
    if "run_id" in config:raise RuntimeError("run identity must be minted only in sole prepare")
    original=json.loads((LOCAL/"configs/stage1_v10k_seq18_upper1_verifiedfirst_20261025_r1.json").read_text(encoding="utf-8"))
    unchanged=("original_files","scientific_dependencies","admission","allocated_logical_cpus","scientific_physical_cores","memory_gib",
        "minimum_live_available_memory_gib","load_is_independent_veto","walltime_seconds","watchdog_seconds","heartbeat_seconds","tol","residual_gate","cpu_resource_policy","max_parallel_jobs","max_jobs_per_node")
    if any(config.get(k)!=original.get(k) for k in unchanged):raise RuntimeError("original numerical/resource definitions changed")
    binding=config["scientific_binding"]
    if key=="seq18_lower2":
        failure=json.loads((LOCAL/binding["failure_observation_record"]).read_text(encoding="utf-8"));failed=binding["failed_parent"]
        require_fields(failure,{k:failed[k] for k in ("task_id","node","run_id","prefix","interval")},"actual newly failed parent identity")
        require_fields(failure,dict(state="CONFIRMED_NEW_TERMINAL_NUMERICAL_FAILURE_NOT_ACCEPTED",scientific_child_parent_or_energy_accepted=False,
            expected_new_child_count=None,failed_candidate_count_is_completeness_witness=False),"actual failed-parent disposition")
        require_fields(failure["original_worker_exit"],dict(exit_code=1,solver_returncode=1,status="solver_failed"),"actual failed-parent exits")
        require_fields(failure["solver_stdout"],dict(complete=True,status="quality_gate_failed",relative_residual_max=3.486538022683295e-7,
            n_eigenpairs=124,tol=1e-9,max_relative_residual_allowed=1e-7),"actual failed-parent residual")
        if original["accepted_dependencies"]["lower"]!=binding["accepted_lower"] or original["accepted_dependencies"]["midpoint"]!=binding["scalar"] or original["real_boundary"]!=binding["real_cut"]:
            raise RuntimeError("retained accepted lower/left boundary binding changed")
        lower=json.loads((LOCAL/binding["accepted_lower"]["main_record"]).read_text(encoding="utf-8"))
        independent=json.loads((LOCAL/binding["accepted_lower"]["independent_record"]).read_text(encoding="utf-8"))
        require_fields(lower,dict(state="SCIENTIFICALLY_ACCEPTED_CHILD_ONLY",main="PASS",task_id="t18549",n_eigenpairs=119),"retained accepted lower main")
        require_fields(independent,dict(state="SCIENTIFICALLY_ACCEPTED_SEQ18_LOWER1_CHILD_ONLY",independent="PASS",task_id="t18549",n_eigenpairs=119),"retained accepted lower independent")
    else:
        seq=t["sequence"];left=binding["accepted_lower"];scalar=binding["scalar"]
        main=json.loads((LOCAL/binding["main_record"]).read_text(encoding="utf-8"))["pairs"][str(seq)]
        independent=next(row for row in json.loads((LOCAL/binding["independent_record"]).read_text(encoding="utf-8"))["pairs"] if row["sequence"]==seq)
        require_fields(main,dict(task=scalar["task_id"],disposition="ACCEPTED_SCALAR_PREDECESSOR_ONLY",count=left["n_eigenpairs"],
            spectral_max_abs=scalar["spectral_match_max_abs"],modal_max_abs=scalar["modal_match_max_abs"],geometry_passed=True,
            historical_right_min=binding["real_cut"]["historical_right_min"]),"actual scalar main")
        require_fields(independent,dict(task_id=scalar["task_id"],disposition="ACCEPTED_SCALAR_PREDECESSOR_ONLY",accepted_left_count=left["n_eigenpairs"],
            spectral_max_abs=scalar["spectral_match_max_abs"],modal_max_abs=scalar["modal_match_max_abs"],geometry_passed=True),"actual scalar independent")
        accepted=json.loads((LOCAL/left["acceptance_record"]).read_text(encoding="utf-8"))
        require_fields(accepted,dict(run_id=left["run_id"],interval=left["interval"],n_eigenpairs=left["n_eigenpairs"]),"retained accepted left identity")
        if seq==20:require_fields(accepted,dict(verdict="SCIENTIFICALLY_ACCEPTED_CHILD_ONLY",task="t18093"),"retained seq19 acceptance")
        else:require_fields(accepted,dict(state="SCIENTIFICALLY_ACCEPTED_CHILD_ONLY",job_id=left["original_id"],prefix=left["prefix"]),"retained odd acceptance")
        cut=binding["real_cut"]
        if not (cut["accepted_left_max"]<t["interval"][0]-1e-8 and cut["historical_right_min"]>t["interval"][0]+1e-8
                and scalar["spectral_match_max_abs"]<=1e-8 and scalar["modal_match_max_abs"]<=1e-6
                and cut["expected_right_count"] is None and cut["diagnostic_count_is_completeness_evidence"] is False):raise RuntimeError("accepted real-cut/nullcount requirements differ")
    return config


def require_release_order(c):
    order=("seq14_right","seq16_right","seq20_right")
    if c["key"] not in order:return
    for key in order[:order.index(c["key"])]:
        previous=load(context(key),"receipt")
        if previous.get("state")!="NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED" or not previous.get("task_id"):
            raise RuntimeError("release14 then16 then20 only after each earlier sole submission is confirmed")


def require_unattempted(c):
    if any(Path(str(c["base"])+"."+label+".json").exists() for label in ("submission_intent","receipt")):raise RuntimeError("sole new target actual identity consumed; no replay")
    def matches(row):return row.get("signature")==c["signature"] or c["coordinate"] in (row.get("cmd") or "")
    if any(matches(row) for row in records.queue_tasks()):raise RuntimeError("target current queue identity exists")
    archive=records.STATE/"queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            for line in stream:
                if (c["coordinate"] in line or c["signature"] in line) and matches(json.loads(line)):raise RuntimeError("target archived queue identity exists")


def reservation_snapshot():
    fields=("id","node","status","signature","cmd","cpu_cores","allowed_nodes")
    return [{k:row.get(k) for k in fields} for row in records.queue_tasks()
        if (row.get("signature") or "").startswith("sensing-compressibility/")
        and ("v10k" in (row.get("signature") or "").lower() or "stage1_v10k" in (row.get("cmd") or ""))
        and (row.get("cpu_cores") or 0)>=12 and row.get("status") not in ("done","failed","cancelled")]


def reserved_nodes(rows):
    result=set()
    for row in rows:
        if row.get("node") in NODES:result.add(row["node"])
        else:result.update(node for node in (row.get("allowed_nodes") or []) if node in NODES)
    return result


def phase_command(c,run_id):
    return shlex.join(["timeout","86400s","env",*[key+"="+value for key,value in ENV.items()],PYTHON,"-B",ROOT+"/"+c["snapshot"]+"/"+WORKER,
        "--target",c["key"],"--manifest",ROOT+"/"+c["manifest"],"--run-id",run_id])+' --scheduler-task-id "$SCHEDULEURM_TASK_ID"'


def request(c,session,label,source,*args,node=None):
    command=access.transport.python_command(source,*args,environment=ENV)
    reply=session.node(node,command,timeout=60) if node else session.login(command,timeout=60)
    save(c,label,dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>(524288 if source==access.ACCOUNT_BOUND_SOURCE else 262144):
        raise RuntimeError("new target selected request incomplete; no later remote or queue or replay")
    return json.loads(reply.stdout)


def prepare(c):
    config=validate_local_target(c);require_release_order(c);require_unattempted(c)
    if Path(str(c["base"])+".preparation_intent.json").exists():raise RuntimeError("new target preparation consumed; no replay")
    run_id=c["target"]["run_prefix"]+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime());manifest=dict(config,run_id=run_id)
    source=(LOCAL/"scripts/revision"/WORKER).read_bytes();ast.parse(source,feature_version=(3,10));body=(json.dumps(manifest,sort_keys=True,allow_nan=False)+"\n").encode()
    members=[dict(name=WORKER,bytes=len(source)),dict(name="configs/target.json",bytes=len(body))]
    wire=json.dumps([dict(row,body_base64=base64.b64encode(data).decode("ascii")) for row,data in zip(members,(source,body))]).encode("ascii")
    if len(wire)>65536:raise RuntimeError("new target worker/manifest wire exceeds64KiB")
    save(c,"preparation_intent",dict(state="CONSUMED_BEFORE_SESSION",target_key=c["key"],run_id=run_id,members=members,
        retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES),scientific_execution=False));save(c,"manifest",manifest)
    accounts,decisions,resources,ready={},{},{},[]
    keys={key:Path(r"C:\Users\Liang\.ssh\id_ed25519") for key in ("GPU2","GPU1","311linux","HPC")}
    with access.KeyObservationSession(keys) as session:
        pre=request(c,session,"preinstall_target",TARGET_SOURCE,ROOT,c["target"]["prefix"],c["snapshot"],"0")
        if pre.get("existing") or pre.get("coordinate_family_complete") is not True:raise RuntimeError("new target current-and-earlier coordinate family occupied/incomplete")
        for node in NODES:
            facts=request(c,session,"account_"+node,access.ACCOUNT_BOUND_SOURCE,node,"-1",node=node)
            access.passive_account_bound_summary(facts);accounts[node]=facts
        current=admission.current_records();save(c,"scheduler_after_account",current)
        reservations=reservation_snapshot();save(c,"long_spectrum_reservations_after_account",reservations)
        held=reserved_nodes(reservations)
        for node in NODES:
            decision=admission.classify_node(node,[row for row in current if row["node"]==node],accounts[node])
            if node in held or len(reservations)>=6:decision.update(eligible=False,reason="NODE_RESERVED_BY_QUEUED_OR_ACTIVE_V10K_OR_SIX_INTERVAL_LIMIT",exit_items=[])
            if decision["eligible"] and decision["exit_items"]:
                items=[{key:row[key] for key in ("id","exit_status_path","exit_status_token")} for row in decision["exit_items"]]
                facts=request(c,session,"original_exits_"+node,admission.EXIT_SOURCE,node,json.dumps(items),node=node)
                if not admission.exits_eligible(node,items,facts):decision.update(eligible=False,reason="NODE_UNKNOWN_ORIGINAL_EXIT_EXCLUDED")
            decisions[node]=decision
        after=admission.current_records();save(c,"scheduler_after_exits",after)
        for node in admission.changed_nodes(current,after):decisions[node].update(eligible=False,reason="NODE_ALLOCATION_IDENTITY_CHANGED_AFTER_ACCOUNT")
        save(c,"node_account_decisions",dict(nodes=decisions,retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES),other_projects_queue_modified=False))
        if not any(row["eligible"] for row in decisions.values()):raise RuntimeError("no current account candidate; no installation or actual submission")
        if any(not 0<=time.time()-row["captured_at_epoch"]<=120 for row in accounts.values()):raise RuntimeError("complete account evidence expired before new installation")
        command=access.transport.python_command(INSTALL_SOURCE,ROOT+"/"+c["snapshot"],json.dumps([WORKER,"configs/target.json"]),environment={"PYTHONDONTWRITEBYTECODE":"1"})
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=60);stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=access.transport.Result(access.transport.channel_text(stdout.read(65537),"new target install stdout"),access.transport.channel_text(stderr.read(65537),"new target install stderr"),stdout.channel.recv_exit_status())
        save(c,"installation",dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:raise RuntimeError("new target installation incomplete; no later request/replay")
        installed=json.loads(reply.stdout)
        if (installed.get("state"),installed.get("members"),installed.get("first_copy_bytes_compared"))!=("NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY",members,True):raise RuntimeError("new target first installation unconfirmed")
        for node in NODES:
            facts=request(c,session,"resources_"+node,NODE_SOURCE,ROOT,node,c["snapshot"],run_id,WORKER,c["key"],json.dumps(members),"1" if decisions[node]["eligible"] else "0",node=node)
            if facts.get("node")!=node or facts.get("dependencies_visible") is not True or facts.get("scientific_execution") is not False or facts.get("accepted_assets_rehashed") is not False:raise RuntimeError("new target node visibility/resource scope differs")
            if facts.get("state")=="NEW_TARGET_READY_MEASURED_CORE_RESOURCES_ONLY" and decisions[node]["eligible"]:ready.append(node);resources[node]=facts["facts"]
            elif facts.get("state") not in ("NEW_TARGET_DEPENDENCIES_VISIBLE_NODE_EXCLUDED","NEW_TARGET_HELD_MEASURED_CORE_RESOURCES_ONLY"):raise RuntimeError("new target node disposition differs")
        post=request(c,session,"postinstall_target",TARGET_SOURCE,ROOT,c["target"]["prefix"],c["snapshot"],"1")
        if post.get("existing") or post.get("coordinate_family_complete") is not True:raise RuntimeError("new target postinstall coordinate family occupied/incomplete")
        final=admission.current_records();save(c,"scheduler_at_final",final);reserved=reservation_snapshot();save(c,"long_spectrum_reservations_at_final",reserved)
        blocked=admission.changed_nodes(current,final)|reserved_nodes(reserved);legacy={"RUNNING","COMPLETING","CONFIGURING","RESIZING","SUSPENDED"}
        ready=[node for node in ready if node not in blocked and len(reserved)<6 and not any(row["user"] in OWN_LEGACY_USERS and row["state"] in legacy and access.legacy_contains_node(row["nodes"],node) for row in post["queue"])]
        save(c,"legacy_overlap_decisions",dict(allowed_nodes=ready,blocked_nodes=sorted(blocked),foreign_active_rows_not_whole_node_veto=[row for row in post["queue"] if row["user"] not in OWN_LEGACY_USERS]))
        if any(not 0<=time.time()-row["captured_at_epoch"]<=120 for row in accounts.values()):raise RuntimeError("complete account evidence expired before new preparation")
    if not ready:raise RuntimeError("no measured12physical/24logical/96GiB/13lock candidate; actual remains unattempted")
    selected=ready[0]
    report=dict(state="NEW_TARGET_PREPARED_NOT_SUBMITTED",target_key=c["key"],run_id=run_id,prefix=c["target"]["prefix"],interval=c["target"]["interval"],
        signature=c["signature"],command=phase_command(c,run_id),allowed_nodes=[selected],source_members=members,complete_account_nodes=list(NODES),
        candidate_node_accounts=decisions,resource_facts={selected:resources[selected]},account_reconciled_for_allowed_nodes=True,
        worker_reobserves_and_holds_resources=True,expected_count=None,startup_order=STARTUP_ORDER,prepared_at_epoch=time.time(),scientific_acceptance=False)
    save(c,"prepared",report);return report


def submission_argv(c,prepared):
    nodes=prepared.get("allowed_nodes",[])
    require_fields(prepared,dict(state="NEW_TARGET_PREPARED_NOT_SUBMITTED",target_key=c["key"],signature=c["signature"],prefix=c["target"]["prefix"],interval=c["target"]["interval"],
        complete_account_nodes=list(NODES),account_reconciled_for_allowed_nodes=True,worker_reobserves_and_holds_resources=True,expected_count=None,startup_order=STARTUP_ORDER),"fresh single-target preparation")
    if (re.fullmatch(c["target"]["run_prefix"]+r"\d{8}T\d{6}Z",prepared.get("run_id","")) is None or len(nodes)!=1 or nodes[0] not in NODES
            or nodes[0] in RETAINED_UNKNOWN_NODES or prepared.get("command")!=phase_command(c,prepared["run_id"])
            or not 0<=time.time()-prepared.get("prepared_at_epoch",0)<=120):raise RuntimeError("new submit must bind fresh singleton command/node preparation")
    reservations=reservation_snapshot()
    if nodes[0] in reserved_nodes(reservations) or len(reservations)>=6:raise RuntimeError("new long task queued/running reserved node or six-interval limit; actual not consumed")
    return [records.CLI,"submit","--description","V10k "+c["key"]+" frozen verified-first solve","--cmd",prepared["command"],"--cwd",ROOT,
        "--signature",c["signature"],"--project","sensing-compressibility","--cpu","12","--ram-mb","65536","--vram","0","--max-auto-retry","0",
        "--protect-from-auto-eviction","--allow-no-ckpt","--skip-launch-staging","--env-spec","none","--allowed-node",nodes[0]]


def submit(c):
    validate_local_target(c);require_release_order(c);require_unattempted(c);prepared=load(c,"prepared");argv=submission_argv(c,prepared)
    save(c,"submission_intent",dict(state="SOLE_NEW_TARGET_CONSUMED_BEFORE_CLI",argv=argv,prepared=prepared,result_sync=False))
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/"nodes.json"),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for key in access.PASSWORD_ENVIRONMENTS:environment.pop(key,None)
    paths=[Path(str(c["base"])+".submission_"+key+".txt") for key in ("stdout","stderr")];uncertain,code=False,None
    try:
        with paths[0].open("x",encoding="utf-8") as out,paths[1].open("x",encoding="utf-8") as err:
            process=subprocess.Popen(argv,cwd=LOCAL,env=environment,stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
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
        save(c,"submission_result",dict(uncertain=True,error_type=type(exc).__name__,error=str(exc)));raise RuntimeError("new target CLI launch/capture uncertain; no replay") from exc
    save(c,"submission_result",result);ids=re.findall(r"submitted (t\d+)",result["stdout"],re.IGNORECASE)
    if uncertain or code or result["stderr"] or any(len(body)>65536 for body in bodies) or len(ids)!=1:raise RuntimeError("sole new target queue outcome unconfirmed; preserve/no replay")
    actual=records.exact_queue_records(ids)[ids[0]]
    if (actual.get("signature"),actual.get("cmd"),actual.get("cwd"),actual.get("cpu_cores"),actual.get("ram_mb"),actual.get("allowed_nodes"),actual.get("max_auto_retry"))!=(c["signature"],prepared["command"],ROOT,12,65536,prepared["allowed_nodes"],0):raise RuntimeError("actual new queue identity/resources differ")
    receipt=dict(prepared,state="NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED",task_id=ids[0],cpu_cores=12,ram_mib=65536,max_auto_retry=0,result_sync=False)
    save(c,"receipt",receipt);return receipt


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("target",choices=tuple(TARGETS));parser.add_argument("phase",choices=("prepare","submit"));args=parser.parse_args(argv);c=context(args.target);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError("canonical cwd required")
        report=prepare(c) if args.phase=="prepare" else submit(c);code=0
    except Exception as exc:report=dict(state="HOLD_NEW_TARGET_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY",target_key=args.target,error_type=type(exc).__name__,error=str(exc))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)
    save(c,args.phase+"_disposition",report);print(json.dumps(report,sort_keys=True));return code

if __name__=="__main__":raise SystemExit(main())
