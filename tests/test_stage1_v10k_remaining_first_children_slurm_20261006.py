"""New odd-child worker contracts, with no real compute context or solver."""

from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from uuid import uuid4

import pytest

from scripts.revision import stage1_v10k_remaining_first_children_slurm_runner_20261006 as worker

ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture
def inputs():
    return (json.loads((ROOT/worker.CONFIG_REL).read_text(encoding="utf-8")),
        (ROOT/worker.release_builder.BATCH_REL).read_bytes(),
        json.loads((ROOT/worker.RELEASE_REL).read_text(encoding="utf-8")))


@pytest.fixture
def tmp_path():
    path=ROOT/".tmp"/("first_children_worker_fixture_"+uuid4().hex)
    path.mkdir(parents=True)
    return path


def manifest_for(sequence,inputs,node="node001"):
    task=worker.task_binding(inputs[0],sequence,*inputs[1:])
    snapshot=worker.snapshot_relative(sequence)
    files={(snapshot/relative).as_posix():"0"*64 for relative in worker.BUNDLE_FILES}
    files[(snapshot/"scripts/revision"/worker.v3.SOLVER_BUNDLE_NAME).as_posix()]=worker.v3.EXPECTED_SOLVER_SHA256
    return dict(sequence=sequence,task=task,prefix=task["prefix"],interval=task["interval"],
        requested_node=node,job_name=f"s1-v10k-postpilot-seq{sequence}",code_snapshot=snapshot.as_posix(),
        files=files,scientific_dependencies={path.as_posix():digest for path,digest in worker.v3.EXPECTED_HASHES.items()},
        **worker.SETTINGS)


@pytest.mark.parametrize("sequence",worker.SEQUENCES)
def test_six_frozen_first_children_have_explicit_execution_targets_and_no_old_global_changes(sequence,inputs):
    before=(worker.explicit.SEQUENCES,worker.approved.PREFIX,worker.approved.INTERVAL,
        worker.engine.PREFIX,worker.engine.LOWER,worker.engine.UPPER)
    task=worker.task_binding(inputs[0],sequence,*inputs[1:])
    assert task["sequence"]==sequence and task["child_index"]==1
    assert task["execution_role"]=="parallel_v3_regular"
    assert task["dependency_sequence"] is task["dependency_prefix"] is None
    assert "scientific_execution_authorized" not in task and "state" not in task
    assert task["pilot_binding"]["original_release_target"]["sequence"]==2
    assert task["settings"]==worker.SETTINGS
    assert worker.MEMORY_LIMIT==68719476736
    snapshot=worker.snapshot_relative(sequence).as_posix()
    assert "\\" not in snapshot and f"seq{sequence}_" in snapshot
    assert worker.manifest_relative(sequence).as_posix()==snapshot+"/configs/first_child_execution.json"
    assert before==(worker.explicit.SEQUENCES,worker.approved.PREFIX,worker.approved.INTERVAL,
        worker.engine.PREFIX,worker.engine.LOWER,worker.engine.UPPER)


@pytest.mark.parametrize("sequence",[2,4,8,10,12,14,16,18,20])
def test_even_or_other_rows_are_rejected_before_guard_or_input_reads(sequence,monkeypatch):
    monkeypatch.setattr(worker.hpc_compute_guard,"assert_slurm_compute_context",lambda:pytest.fail("guard reached for held row"))
    monkeypatch.setattr(worker.preparation,"build_bindings",lambda *_a:pytest.fail("preparation reached for held row"))
    monkeypatch.setattr(Path,"read_text",lambda *_a,**_k:pytest.fail("held row read input"))
    with pytest.raises(SystemExit) as error: worker.main(["--sequence",str(sequence),"--expected-manifest-sha256","0"*64])
    assert error.value.code==2
    with pytest.raises(worker.engine.SlurmRunError): worker.task_binding({},sequence,b"",{})


def test_compute_guard_precedes_any_input_read(monkeypatch):
    def fail(): raise worker.hpc_compute_guard.SlurmComputeContextError("mock workstation")
    monkeypatch.setattr(worker.hpc_compute_guard,"assert_slurm_compute_context",fail)
    monkeypatch.setattr(Path,"read_text",lambda *_a,**_k:pytest.fail("read before compute guard"))
    monkeypatch.setattr(Path,"read_bytes",lambda *_a,**_k:pytest.fail("read before compute guard"))
    with pytest.raises(worker.hpc_compute_guard.SlurmComputeContextError):
        worker.main(["--sequence","9","--expected-manifest-sha256","0"*64])


@pytest.mark.parametrize("change",["node","prefix","helper_closure","memory","solver","task"])
def test_manifest_requires_complete_imported_closure_fixed_target_and_original_solver(change,inputs,tmp_path,monkeypatch):
    manifest=manifest_for(9,inputs)
    original=deepcopy(manifest)
    if change=="node": manifest["requested_node"]="node007"
    elif change=="prefix": manifest["prefix"]="all4_w10_wrong"
    elif change=="helper_closure":
        del manifest["files"][(worker.snapshot_relative(9)/"scripts/revision/stage1_v10k_postpilot_slurm_runner_20261006.py").as_posix()]
    elif change=="memory": manifest["memory_gib"]=128
    elif change=="solver":
        key=(worker.snapshot_relative(9)/"scripts/revision"/worker.v3.SOLVER_BUNDLE_NAME).as_posix()
        manifest["files"][key]="f"*64
        original["files"][key]="f"*64
    else: manifest["task"]["interval"]=[1.0,1.01875]
    monkeypatch.setattr(worker.v3,"sha256_file",lambda path:original["files"][path.relative_to(tmp_path).as_posix()])
    with pytest.raises(worker.engine.SlurmRunError):
        worker.check_manifest(tmp_path,manifest,worker.task_binding(inputs[0],9,*inputs[1:]),worker.snapshot_relative(9),"node001")


def fake_main(monkeypatch,tmp_path,inputs,sequence=9):
    events=[]
    manifest=manifest_for(sequence,inputs)
    task=manifest["task"]
    snapshot=worker.snapshot_relative(sequence)
    manifest_path=tmp_path/worker.manifest_relative(sequence)
    monkeypatch.setattr(worker,"ROOT",tmp_path)
    monkeypatch.setattr(worker,"__file__",str(tmp_path/snapshot/worker.WORKER_REL))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(worker.socket,"gethostname",lambda:"node001")
    monkeypatch.setattr(worker.os,"getuid",lambda:1004,raising=False)
    monkeypatch.setattr(worker.os,"getgid",lambda:1008,raising=False)
    monkeypatch.setattr(worker.os,"sched_getaffinity",lambda _pid:set(range(24)),raising=False)
    monkeypatch.setattr(worker.engine,"topology_for",lambda cpus:{cpu:(0,cpu%12) for cpu in cpus})
    def guard(): events.append("guard"); return "node001"
    monkeypatch.setattr(worker.hpc_compute_guard,"assert_slurm_compute_context",guard)
    for key,value in dict(SLURM_JOB_ID="19299",SLURM_JOB_PARTITION="cpu",SLURM_NNODES="1",SLURM_NTASKS="1",
            SLURM_CPUS_PER_TASK="24",SLURM_MEM_PER_NODE="65536",
            S1_V10K_RUN_ID=worker.explicit.run_id_prefix(task)+"mock").items(): monkeypatch.setenv(key,value)
    bodies={manifest_path:json.dumps(manifest),tmp_path/snapshot/worker.RELEASE_REL:json.dumps(inputs[2]),
            tmp_path/snapshot/worker.CONFIG_REL:json.dumps(inputs[0])}
    def read_text(path,*_a,**_k): events.append("read_metadata"); return bodies[path]
    def read_bytes(path,*_a,**_k):
        assert path==tmp_path/worker.release_builder.BATCH_REL
        events.append("read_control_batch")
        return inputs[1]
    monkeypatch.setattr(Path,"read_text",read_text)
    monkeypatch.setattr(Path,"read_bytes",read_bytes)
    def digest(path):
        if path==manifest_path: return "e"*64
        return manifest["files"][path.relative_to(tmp_path).as_posix()]
    monkeypatch.setattr(worker.v3,"sha256_file",digest)
    monkeypatch.setattr(worker.release_builder,"verify_evidence_files",lambda release,root:events.append("existing_small_bindings"))
    def set_limit(kind,limits):
        assert kind==1 and limits==(68719476736,68719476736)
        events.append("limit64GiB")
    monkeypatch.setitem(sys.modules,"resource",SimpleNamespace(RLIMIT_AS=1,setrlimit=set_limit))
    def dependencies(bound):
        assert bound["scientific_dependencies"]=={path.as_posix():value for path,value in worker.v3.EXPECTED_HASHES.items()}
        events.append("existing_scientific_input_guard")
    monkeypatch.setattr(worker.approved,"verify_scientific_dependencies",dependencies)
    monkeypatch.setattr(worker.v3,"resource_snapshot",lambda count,selected:events.append("live_resource_guard"))
    locks=SimpleNamespace(fds=tuple(range(100,114)))
    def acquire(root,node,selected):
        assert node=="node001" and tuple(selected)==tuple(range(12))
        events.append("existing_inherited_locks")
        return locks
    monkeypatch.setattr(worker.approved,"acquire_locks",acquire)
    def run(root,solver,bound,run_id,node,selected,allowed,inherited):
        assert root==tmp_path and bound==task and node=="node001"
        assert selected==tuple(range(12)) and allowed==tuple(range(24)) and inherited is locks
        assert solver==tmp_path/snapshot/"scripts/revision"/worker.v3.SOLVER_BUNDLE_NAME
        events.append("existing_explicit_run")
        return 0
    monkeypatch.setattr(worker.explicit,"run_science",run)
    return events


def test_main_reuses_24_to_12_allocation_bindings_64gib_guard_locks_and_explicit_science(inputs,tmp_path,monkeypatch):
    events=fake_main(monkeypatch,tmp_path,inputs,19)
    assert worker.main(["--sequence","19","--expected-manifest-sha256","e"*64])==0
    assert events[0]=="guard"
    assert events[-5:]==["limit64GiB","existing_scientific_input_guard","live_resource_guard",
                        "existing_inherited_locks","existing_explicit_run"]
    assert events.count("existing_small_bindings")==1
    assert events.count("existing_scientific_input_guard")==1


@pytest.mark.parametrize("wrong",["node","account","allocation","source"])
def test_wrong_compute_identity_or_allocation_stops_before_metadata(wrong,inputs,tmp_path,monkeypatch):
    events=fake_main(monkeypatch,tmp_path,inputs)
    if wrong=="node": monkeypatch.setattr(worker.hpc_compute_guard,"assert_slurm_compute_context",lambda:"node007")
    elif wrong=="account": monkeypatch.setattr(worker.os,"getuid",lambda:0)
    elif wrong=="allocation": monkeypatch.setenv("SLURM_CPUS_PER_TASK","12")
    else: monkeypatch.setattr(worker,"__file__",str(tmp_path/"ordinary_worker.py"))
    with pytest.raises(worker.engine.SlurmRunError):
        worker.main(["--sequence","9","--expected-manifest-sha256","e"*64])
    assert "read_metadata" not in events and "read_control_batch" not in events
    assert "existing_explicit_run" not in events


@pytest.mark.parametrize("quality_failure",[False,True])
def test_reused_explicit_run_publishes_only_new_odd_target_after_validation_and_cleans_up(
        quality_failure,inputs,tmp_path,monkeypatch):
    task=worker.task_binding(inputs[0],11,*inputs[1:])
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
            assert float(next(arg.split("=",1)[1] for arg in command if arg.startswith("--lower=")))==task["interval"][0]
            assert command[command.index("--tol")+1]=="1e-9"
            assert command[command.index("--max-relative-residual")+1]=="1e-7"
            events.append("spawn")
        def poll(self): return 0
        def wait(self,**_k): return 0
    def atomic(path,payload):
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("x") as stream: json.dump(payload,stream)
    def validate(_json,_npz,_time,lower,upper):
        assert [lower,upper]==task["interval"]
        events.append("validate")
        if quality_failure: raise worker.v3.DirectRunError("mock new odd-child residual failure")
        return {"relative_residual_max":1e-8}
    def publish(_staged,canonical):
        assert canonical.name==task["prefix"]
        events.append("publish")
        return {},{}
    monkeypatch.setenv("SLURM_JOB_ID","19299")
    monkeypatch.setattr(worker.explicit.subprocess,"Popen",Process)
    monkeypatch.setattr(worker.v3,"atomic_json_no_replace",atomic)
    monkeypatch.setattr(worker.v3,"process_start_ticks",lambda _pid:1)
    monkeypatch.setattr(worker.v3,"discover_python_solver",lambda *_a:(778,2))
    monkeypatch.setattr(worker.v3,"validate_staged_result",validate)
    monkeypatch.setattr(worker.v3,"publish_no_replace",publish)
    run_id=worker.explicit.run_id_prefix(task)+"mock"
    args=(tmp_path,Path("/new_snapshot/solver.py"),task,run_id,"node001",tuple(range(12)),tuple(range(24)),Locks())
    if quality_failure:
        with pytest.raises(worker.v3.DirectRunError): worker.explicit.run_science(*args)
        assert "publish" not in events
    else:
        assert worker.explicit.run_science(*args)==0
        completed=json.loads((tmp_path/".slurm_claims/stage1_v10k"/task["prefix"]/"complete.json").read_text())
        assert completed["sequence"]==11 and completed["json_published_last"] is True
        assert completed["heartbeat_seconds"]==300 and completed["watchdog_seconds"]==82800
    assert events[-1]=="unlocked"


def test_launcher_and_import_closure_are_fixed_posix_and_no_requeue():
    launcher=(ROOT/worker.LAUNCHER_REL).read_text(encoding="utf-8")
    for directive in ("#SBATCH --partition=cpu","#SBATCH --nodes=1","#SBATCH --ntasks=1",
                      "#SBATCH --cpus-per-task=24","#SBATCH --mem=64G","#SBATCH --time=1-00:00:00","#SBATCH --no-requeue"):
        assert directive in launcher
    assert '9|11|13|15|17|19)' in launcher and '4|6|8)' not in launcher
    assert '--sequence "$S1_V10K_SEQUENCE" --expected-manifest-sha256 "$S1_MANIFEST_SHA256"' in launcher
    assert worker.WORKER_REL.as_posix() in launcher and "\\" not in worker.ROOT.as_posix()
    names={relative.name for relative in worker.BUNDLE_FILES}
    assert {"stage1_v10k_postpilot_siblings_slurm_runner_20261006.py","stage1_v10k_postpilot_slurm_runner_20261006.py",
            "stage1_v10k_slurm_runner_v1.py","stage1_v10k_parallel_runner_v3.py","stage1_slepc_spectrum_slice.py",
            "hpc_compute_guard.py","prepare_stage1_v10k_remaining_children_binding_20261006.py"}<=names
