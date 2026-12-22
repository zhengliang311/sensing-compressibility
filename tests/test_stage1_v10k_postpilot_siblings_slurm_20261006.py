"""New sibling route contracts only; no remote session or eigensolver execution."""

from copy import deepcopy
import base64
import json
from pathlib import Path
import shlex
import sys
from types import SimpleNamespace
from uuid import uuid4

import pytest

from scripts.revision import stage1_v10k_postpilot_siblings_slurm_runner_20261006 as worker
from scripts.revision import submit_stage1_v10k_postpilot_siblings_slurm_20261006_via_gpu2 as submitter

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def inputs():
    return (json.loads((ROOT/worker.CONFIG_REL).read_text(encoding="utf-8")),
            (ROOT/worker.release_builder.BATCH_REL).read_bytes(),
            json.loads((ROOT/worker.RELEASE_REL).read_text(encoding="utf-8")))


@pytest.fixture
def tmp_path():
    path=ROOT/".tmp"/("stage1_siblings_fixture_"+uuid4().hex)
    path.mkdir(parents=True)
    return path


@pytest.mark.parametrize("sequence",worker.SEQUENCES)
def test_only_exact_frozen_sibling_consumes_original_release(sequence,inputs):
    config,batch,release=inputs
    before=deepcopy(release)
    task=worker.task_binding(config,sequence,batch,release)
    assert task["sequence"]==sequence and task["dependency_sequence"]==sequence-1
    assert release==before and release["target"]["sequence"]==2
    assert release["pilot_release"]["max_parallel_jobs"]==6
    assert worker.MEMORY_LIMIT==68719476736
    if sequence==8:
        assert len(task["accepted_dependency_prefixes"])==3
        assert release["pilot_release"]["sequence7_replacement"]["eigenpair_count"]==267


@pytest.mark.parametrize("sequence",[2,9,10,20])
def test_accepted_current_or_remaining_twelve_rows_are_not_allowed(sequence,inputs):
    with pytest.raises(worker.engine.SlurmRunError): worker.task_binding(inputs[0],sequence,*inputs[1:])


@pytest.mark.parametrize("change",["interval","dependency","leaves","settings","release_target","boundary"])
def test_changed_target_or_settled_binding_is_held(change,inputs):
    config,batch,release=deepcopy(inputs)
    if change=="interval": config["tasks"][0]["interval"]=[1.05,1.05625]
    elif change=="dependency": config["tasks"][0]["dependency_sequence"]=1
    elif change=="leaves": config["tasks"][2]["accepted_dependency_prefixes"]=config["tasks"][2]["accepted_dependency_prefixes"][:1]
    elif change=="settings": config["max_parallel_jobs"]=7
    elif change=="release_target": release["target"]["sequence"]=4
    else: release["boundary_reviews"][1]["boundary_review_passed"]=False
    with pytest.raises((worker.engine.SlurmRunError,worker.release_builder.ReleaseError)):
        worker.task_binding(config,4,batch,release)


@pytest.mark.parametrize("sequence",worker.SEQUENCES)
def test_explicit_scientific_command_and_run_id_do_not_mutate_old_targets(sequence,inputs,tmp_path):
    old=(worker.approved.PREFIX,worker.approved.INTERVAL,worker.engine.PREFIX,worker.engine.LOWER,worker.engine.UPPER)
    task=worker.task_binding(inputs[0],sequence,*inputs[1:])
    command=worker.solver_command(tmp_path,Path("/new_snapshot/solver.py"),tmp_path/"staging"/task["prefix"],tuple(range(12)),task)
    assert command[command.index("--tol")+1]=="1e-9"
    assert command[command.index("--max-relative-residual")+1]=="1e-7"
    assert float(next(arg.split("=",1)[1] for arg in command if arg.startswith("--lower=")))==task["interval"][0]
    assert float(next(arg.split("=",1)[1] for arg in command if arg.startswith("--upper=")))==task["interval"][1]
    assert "--force" not in command
    run_id=worker.run_id_prefix(task)+"20261006T120000Z"
    assert worker.validate_run_id({"S1_V10K_RUN_ID":run_id},task)==run_id
    with pytest.raises(worker.engine.SlurmRunError):
        worker.validate_run_id({"S1_V10K_RUN_ID":worker.approved.RUN_ID_PREFIX+"20261006T120000Z"},task)
    assert old==(worker.approved.PREFIX,worker.approved.INTERVAL,worker.engine.PREFIX,worker.engine.LOWER,worker.engine.UPPER)


def test_compute_guard_precedes_input_reads(monkeypatch):
    def fail(): raise worker.hpc_compute_guard.SlurmComputeContextError("mock control host")
    monkeypatch.setattr(worker.hpc_compute_guard,"assert_slurm_compute_context",fail)
    monkeypatch.setattr(Path,"read_text",lambda *_a,**_k:pytest.fail("input read before Slurm guard"))
    with pytest.raises(worker.hpc_compute_guard.SlurmComputeContextError):
        worker.main(["--sequence","4","--expected-manifest-sha256","0"*64])


@pytest.mark.parametrize("sequence",worker.SEQUENCES)
def test_new_bundle_binds_imported_helpers_and_posix_snapshot(sequence):
    contract=submitter.local_contract(sequence,"node001")
    snapshot=worker.snapshot_relative(sequence).as_posix()
    assert contract["code_snapshot"]==snapshot and "\\" not in snapshot
    assert submitter.REMOTE_ROOT=="/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
    assert contract["release"]["target"]["sequence"]==2
    assert len(contract["files"])==len(submitter.EXECUTION_FILES)
    assert all(key.startswith(snapshot+"/") and "\\" not in key for key in contract["files"])
    for name in ("stage1_v10k_postpilot_slurm_runner_20261006.py","stage1_v10k_slurm_runner_v1.py",
                 "stage1_v10k_parallel_runner_v3.py","hpc_compute_guard.py"):
        assert snapshot+"/scripts/revision/"+name in contract["files"]
    assert contract["job_name"]==f"s1-v10k-postpilot-seq{sequence}"
    assert submitter.Session is submitter.transport.Session
    assert submitter.NODE_OBSERVATION is submitter.approved_control.NODE_OBSERVATION
    assert submitter.SAVE_RECEIPT is submitter.approved_control.SAVE_RECEIPT
    assert {key:contract[key] for key in worker.SETTINGS}==worker.SETTINGS


def mocked_submit(monkeypatch,mode,sequence=4):
    task=next(row for row in json.loads((ROOT/worker.CONFIG_REL).read_text())["tasks"] if row["sequence"]==sequence)
    calls=[]
    class Session:
        def __enter__(self): return self
        def __exit__(self,*_a): pass
        def login(self,command):
            calls.append(("login",command))
            if mode=="intent_loss" and sum(kind=="login" for kind,*_ in calls)==1: raise EOFError("mock intent reply lost")
            if mode=="sbatch_loss" and command.startswith("sbatch "): raise EOFError("mock submit reply lost")
            if mode=="receipt_loss" and sum(kind=="login" for kind,*_ in calls)==3: raise EOFError("mock receipt reply lost")
            return submitter.transport.Result("19299\n" if command.startswith("sbatch ") else "{}","",0)
    def preflight(_session,_contract,installed=False):
        calls.append(("preflight",installed))
        if installed and mode=="postinstall_failure": raise ValueError("mock changed admission")
        return {}
    def install(_session,_contract): calls.append(("install",)); return "f"*64
    monkeypatch.setattr(submitter,"Session",Session)
    monkeypatch.setattr(submitter,"local_contract",lambda seq,node:dict(sequence=seq,task=task,
        prefix=task["prefix"],job_name=f"s1-v10k-postpilot-seq{seq}",code_snapshot=worker.snapshot_relative(seq).as_posix()))
    monkeypatch.setattr(submitter,"preflight",preflight)
    monkeypatch.setattr(submitter,"install",install)
    return calls,task


def test_default_only_observes_without_install_or_intent(monkeypatch,capsys):
    calls,_task=mocked_submit(monkeypatch,"success")
    assert submitter.main(["--sequence","4","--node","node001"])==0
    assert calls==[("preflight",False)]
    assert json.loads(capsys.readouterr().out)["write_performed"] is False


def test_empty_eof_before_admission_keeps_all_attempt_flags_false(monkeypatch,capsys):
    calls=[]
    task=dict(sequence=8,prefix="all4_w10_09875000_10000000_recert_r2")
    class Session:
        def __enter__(self):
            calls.append("enter")
            raise EOFError()
        def __exit__(self,*_args): calls.append("exit")
        def login(self,*_args,**_kwargs): pytest.fail("unexpected remote call")
        def node(self,*_args,**_kwargs): pytest.fail("unexpected remote call")
    monkeypatch.setattr(submitter,"Session",Session)
    monkeypatch.setattr(submitter,"local_contract",lambda *_args:dict(task=task))
    monkeypatch.setattr(submitter,"preflight",lambda *_args,**_kwargs:pytest.fail("unexpected admission"))
    monkeypatch.setattr(submitter,"install",lambda *_args,**_kwargs:pytest.fail("unexpected installation"))
    assert submitter.main(["--sequence","8","--node","node004","--submit"])==2
    payload=json.loads(capsys.readouterr().out)
    assert payload["state"]=="BLOCKED" and payload["error"]=="" and payload["error_type"]=="EOFError"
    for field in ("submit_intent_attempted","sbatch_called","installation_attempted",
                  "automatic_retry_forbidden","scientific_computation_performed"):
        assert payload[field] is False
    assert calls==["enter"]


@pytest.mark.parametrize("mode,state,count",[("success","SUBMITTED",1),("intent_loss","UNKNOWN_ACTIVE",0),
    ("sbatch_loss","UNKNOWN_SUBMITTED",1),("receipt_loss","UNKNOWN_SUBMITTED",1),("postinstall_failure","BLOCKED",0)])
def test_single_attempt_unknown_is_not_replayed_and_posix_export_is_explicit(monkeypatch,capsys,mode,state,count):
    calls,task=mocked_submit(monkeypatch,mode,6)
    assert submitter.main(["--sequence","6","--node","node006","--submit"])==(0 if mode=="success" else 2)
    payload=json.loads(capsys.readouterr().out)
    assert payload["state"]==state and payload["automatic_retry_forbidden"] is True
    assert sum(kind=="install" for kind,*_ in calls)==1
    commands=[row[1] for row in calls if row[0]=="login"]
    submissions=[command for command in commands if command.startswith("sbatch ")]
    assert len(submissions)==count
    for command in submissions:
        args=shlex.split(command)
        assert args[-1].startswith(submitter.REMOTE_ROOT+"/"+worker.snapshot_relative(6).as_posix()+"/")
        assert "\\" not in args[-1]
        assert "--job-name=s1-v10k-postpilot-seq6" in args
        assert any("S1_V10K_SEQUENCE=6" in arg and "S1_MANIFEST_SHA256=" in arg for arg in args)
    if mode=="success": assert payload["prefix"]==task["prefix"]


@pytest.mark.parametrize("sequence",worker.SEQUENCES)
@pytest.mark.parametrize("failed",[False,True])
def test_new_result_uses_target_claim_and_validation_before_publication(sequence,failed,inputs,tmp_path,monkeypatch):
    task=worker.task_binding(inputs[0],sequence,*inputs[1:])
    events=[]
    class Locks:
        fds=tuple(range(100,114))
        def close(self): events.append("unlocked")
    class Process:
        pid=777
        returncode=0
        def __init__(self,command,**kwargs):
            assert kwargs["pass_fds"]==Locks.fds
            assert task["prefix"] in command[-1]
            events.append("spawn")
        def poll(self): return 0
        def wait(self,**_k): return 0
    def atomic(path,payload):
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("x") as stream: json.dump(payload,stream)
    def validate(_json,_npz,_time,lower,upper):
        assert [lower,upper]==task["interval"]
        events.append("validate")
        if failed: raise worker.v3.DirectRunError("mock new sibling quality failure")
        return {"relative_residual_max":1e-8}
    def publish(_staged,canonical):
        assert canonical.name==task["prefix"]
        events.append("publish")
        return {},{}
    monkeypatch.setenv("SLURM_JOB_ID","19299")
    monkeypatch.setattr(worker.subprocess,"Popen",Process)
    monkeypatch.setattr(worker.v3,"atomic_json_no_replace",atomic)
    monkeypatch.setattr(worker.v3,"process_start_ticks",lambda _pid:1)
    monkeypatch.setattr(worker.v3,"discover_python_solver",lambda *_a:(778,2))
    monkeypatch.setattr(worker.v3,"validate_staged_result",validate)
    monkeypatch.setattr(worker.v3,"publish_no_replace",publish)
    run_id=worker.run_id_prefix(task)+"mock"
    args=(tmp_path,Path("/new_snapshot/solver.py"),task,run_id,"node001",tuple(range(12)),tuple(range(24)),Locks())
    if failed:
        with pytest.raises(worker.v3.DirectRunError): worker.run_science(*args)
        assert "publish" not in events
    else:
        assert worker.run_science(*args)==0
        complete=json.loads((tmp_path/".slurm_claims/stage1_v10k"/task["prefix"]/"complete.json").read_text())
        assert complete["sequence"]==sequence and complete["json_published_last"] is True
    assert events[-1]=="unlocked"
    receipt=json.loads((tmp_path/".slurm_runs/stage1_v10k"/run_id/"receipt.json").read_text())
    assert receipt["prefix"]==task["prefix"] and receipt["interval"]==task["interval"]


@pytest.mark.parametrize("block",["none","six_peers","same_node","claimed","history"])
def test_remote_admission_allows_live_seq2_but_not_consumed_target_or_capacity(
        block,inputs,tmp_path,monkeypatch,capsys):
    config,batch,_release=inputs
    task=worker.task_binding(*[config,4,batch,_release])
    legacy=tmp_path/".direct_locks/stage1_v10k.lock"
    legacy.parent.mkdir(parents=True)
    legacy.write_bytes(b"")
    if block=="claimed": (tmp_path/".slurm_claims/stage1_v10k"/task["prefix"]).mkdir(parents=True)
    if block=="history":
        (tmp_path/".slurm_runs/stage1_v10k"/(worker.run_id_prefix(task)+"old")).mkdir(parents=True)
    # A different, already running sequence-2 identity must not block this row.
    (tmp_path/".slurm_runs/stage1_v10k"/(worker.approved.RUN_ID_PREFIX+"active")).mkdir(parents=True)
    peers="19254|zhengliang01|s1-v10k-postpilot-seq2|RUNNING|node005\n"
    if block=="six_peers": peers+="".join(f"{19300+i}|zhengliang01|s1-v10k-postpilot-peer|RUNNING|node{i+1:03d}\n" for i in range(5))
    if block=="same_node": peers+="19300|zhengliang01|s1-v10k-postpilot-peer|RUNNING|node001\n"
    def query(command,**_k):
        assert command[0] in ("squeue","sinfo")
        return SimpleNamespace(returncode=0,stderr="",stdout=peers if command[0]=="squeue" else "node001|idle|0|120000|200000|192")
    monkeypatch.setattr(worker.subprocess,"run",query)
    monkeypatch.setitem(sys.modules,"fcntl",SimpleNamespace(LOCK_SH=1,LOCK_EX=2,LOCK_NB=4,LOCK_UN=8,flock=lambda *_a:None))
    binding=dict(remote_relative_path=worker.release_builder.BATCH_REL,sha256=worker.release_builder.BATCH_SHA256,size=len(batch))
    path=tmp_path/binding["remote_relative_path"]
    path.parent.mkdir(parents=True)
    path.write_bytes(batch)
    contract=dict(sequence=4,task=task,configuration=config,prefix=task["prefix"],interval=task["interval"],
        job_name="s1-v10k-postpilot-seq4",requested_node="node001",code_snapshot=worker.snapshot_relative(4).as_posix(),files={},
        scientific_dependencies={},cache_relative_path="mock_cache",cache_bytes=0,release=dict(evidence_files=[binding]),
        prepared_control_file=dict(binding,body_b64=base64.b64encode(batch).decode()))
    source=f"BATCH_REL={worker.release_builder.BATCH_REL!r}\nBATCH_SHA256={worker.release_builder.BATCH_SHA256!r}\ndef verify_release_record(record): return record\n"
    monkeypatch.setattr(sys,"argv",["mock",str(tmp_path),json.dumps(contract),"0",source])
    if block!="none":
        with pytest.raises(SystemExit) as error: exec(compile(submitter.REMOTE_PREFLIGHT,"<new sibling admission>","exec"),{})
        assert error.value.code==20
    else: exec(compile(submitter.REMOTE_PREFLIGHT,"<new sibling admission>","exec"),{})
    observed=json.loads(capsys.readouterr().out)
    assert observed["node_lock_available"] is True
    assert observed["peers"][0][0]=="19254"


def test_install_exclusively_targets_new_coordinate_snapshot(monkeypatch):
    contract=submitter.local_contract(8,"node004")
    calls=[]
    class Session:
        def login(self,command):
            calls.append(command)
            return submitter.transport.Result("{}","",0)
    monkeypatch.setattr(submitter.transport,"python_command",lambda source,*args,**kwargs:(source,args,kwargs))
    digest=submitter.install(Session(),contract)
    assert len(digest)==64
    paths=[call[1][1] for call in calls]
    assert paths[0]==worker.release_builder.BATCH_REL
    assert all(path.startswith(worker.snapshot_relative(8).as_posix()+"/") and "\\" not in path for path in paths[1:])
    assert paths[-1]==worker.manifest_relative(8).as_posix()
    assert all(call[0] is submitter.base.INSTALL_FILE for call in calls)
    assert worker.approved.SNAPSHOT_REL.as_posix() not in "\n".join(paths)
