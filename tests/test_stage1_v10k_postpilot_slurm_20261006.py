"""Focused mocked continuation contracts; no eigensolver or remote invocation."""

from __future__ import annotations

from copy import deepcopy
import base64
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from uuid import uuid4

import pytest

from scripts.revision import stage1_v10k_postpilot_slurm_runner_20261006 as worker
from scripts.revision import submit_stage1_v10k_postpilot_slurm_20261006_via_gpu2 as submitter

release = worker.release_builder


def test_control_host_emits_canonical_posix_remote_root():
    assert submitter.REMOTE_ROOT=="/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
    assert submitter.REMOTE_ROOT==worker.ROOT.as_posix()
    assert "\\" not in submitter.REMOTE_ROOT


@pytest.fixture
def tmp_path():
    # Default Windows pytest's mode-0700 temp dirs are inaccessible in this
    # desktop sandbox. Use a new inherited-permission project test directory.
    path=Path(__file__).resolve().parents[1]/".tmp"/("stage1_postpilot_fixture_"+uuid4().hex)
    path.mkdir()
    return path


@pytest.fixture
def record():
    reviews=[]
    for sequence,parent,boundary,indices,count in release.GROUPS:
        left,right=boundary-0.001,boundary+0.001
        accepted=sum(release.LEAVES[i]["count"] for i in indices)
        reviews.append(dict(sequence=sequence,parent_prefix=parent,boundary=boundary,
            accepted_leaf_prefixes=[release.LEAVES[i]["prefix"] for i in indices],accepted_count=accepted,
            parent_diagnostic_count=count,diagnostic_lower_count=accepted,boundary_review_passed=True,
            left_max=left,right_min=right,gap=right-left,spectral_match_max_abs=0,modal_match_max_abs=0))
    paths={release.BATCH_REL}
    for leaf in release.LEAVES:
        paths.update(f"{release.RESULT_REL}/{leaf['prefix']}{suffix}" for suffix in (".json",".npz",".time.txt"))
        paths.update(release.terminal_relative_paths(leaf).values())
    for _,parent,*_other in release.GROUPS:
        paths.update(f"{release.PARENT_REL}/{parent}{suffix}" for suffix in (".json",".npz"))
    known={release.BATCH_REL:release.BATCH_SHA256}
    copied=[]
    for leaf in release.LEAVES:
        known.update({f"{release.RESULT_REL}/{leaf['prefix']}{suffix}":leaf["sha256"][label]
            for label,suffix in (("json",".json"),("npz",".npz"),("time",".time.txt"))})
        copied.extend(dict(prefix=leaf["prefix"],name=f"{label}.json",remote_relative_path=path,sha256="0"*64,size=1)
            for label,path in release.terminal_relative_paths(leaf).items())
    return dict(schema="stage1_v10k_post_pilot_release_v1",state="RELEASE_VERIFIED",
        batch_id="stage1_v10k_parallel_v3_20260901",batch_csv_sha256=release.BATCH_SHA256,
        target=deepcopy(release.TARGET),scientific_contract=deepcopy(release.SCIENTIFIC_CONTRACT),
        pilot_release=deepcopy(release.PILOT_RELEASE),accepted_leaves=deepcopy(list(release.LEAVES)),
        boundary_reviews=reviews,evidence_files=[dict(remote_relative_path=path,sha256=known.get(path,"0"*64),
            size=(submitter.LOCAL_ROOT/release.BATCH_REL).stat().st_size if path==release.BATCH_REL else 1) for path in sorted(paths)],
        terminal_copy_manifest=dict(state="SMALL_TERMINAL_RECORDS_COPIED",file_count=18,remote_root=release.REMOTE_ROOT,
            total_bytes=18,records=copied),
        historical_parent_reconciliation="pending_all_ten_original_parents",submission_evidence_status="provisional_excluded")


def test_released_target_and_frozen_scientific_requirements(record):
    assert worker.validated_release(record) is record
    assert worker.PREFIX==release.TARGET["prefix"] and list(worker.INTERVAL)==release.TARGET["interval"]
    assert worker.MEMORY_LIMIT==68719476736
    assert submitter.Session is submitter.transport.Session


@pytest.mark.parametrize("field",["state","target","pilot_release","boundary_reviews","evidence_files"])
def test_incomplete_or_changed_release_cannot_start(field,record):
    record[field]=None
    with pytest.raises((release.ReleaseError,TypeError,KeyError)):
        worker.validated_release(record)


def test_command_retains_grid_tolerances_and_changes_no_old_target_globals(tmp_path):
    before=(worker.engine.PREFIX,worker.engine.LOWER,worker.engine.UPPER)
    command=worker.solver_command(tmp_path,Path("/snapshot/solver.py"),tmp_path/"staging"/worker.PREFIX,tuple(range(12)))
    assert command[3]=="/usr/bin/time"
    assert command[command.index("--tol")+1]=="1e-9"
    assert command[command.index("--max-relative-residual")+1]=="1e-7"
    assert "--lower=1.046875" in command and "--upper=1.05" in command
    assert "--force" not in command
    assert (worker.engine.PREFIX,worker.engine.LOWER,worker.engine.UPPER)==before


def test_run_identity_cannot_reuse_consumed_slot3_identity():
    assert worker.validate_run_id({"S1_V10K_RUN_ID":worker.RUN_ID_PREFIX+"20261006T080000Z"}).startswith("seq2_")
    with pytest.raises(worker.engine.SlurmRunError):
        worker.validate_run_id({"S1_V10K_RUN_ID":"slot3_09750000_09875000_r3_slurm_old"})


def test_guard_precedes_any_input_read(monkeypatch):
    def fail(): raise worker.hpc_compute_guard.SlurmComputeContextError("mock workstation")
    monkeypatch.setattr(worker.hpc_compute_guard,"assert_slurm_compute_context",fail)
    monkeypatch.setattr(Path,"read_text",lambda *_args,**_kwargs:pytest.fail("read before compute guard"))
    with pytest.raises(worker.hpc_compute_guard.SlurmComputeContextError):
        worker.main(["--expected-manifest-sha256","0"*64])


def test_local_contract_requires_actual_release_and_complete_exclusive_bundle(tmp_path,monkeypatch,record):
    monkeypatch.setattr(submitter,"LOCAL_ROOT",tmp_path)
    with pytest.raises(FileNotFoundError): submitter.local_contract("node004")
    real_root=Path(__file__).resolve().parents[1]
    for relative in submitter.EXECUTION_FILES:
        destination=tmp_path/relative
        destination.parent.mkdir(parents=True,exist_ok=True)
        destination.write_bytes(json.dumps(record).encode() if relative==worker.RELEASE_REL else (real_root/relative).read_bytes())
    batch=tmp_path/release.BATCH_REL
    batch.parent.mkdir(parents=True,exist_ok=True)
    batch.write_bytes((real_root/release.BATCH_REL).read_bytes())
    contract=submitter.local_contract("node004")
    assert len(contract["files"])==len(submitter.EXECUTION_FILES)
    assert contract["sequence"]==2 and contract["allocated_logical_cpus"]==24
    assert contract["scientific_physical_cores"]==12 and contract["memory_gib"]==64
    assert contract["watchdog_seconds"]==82800 and contract["heartbeat_seconds"]==300
    assert contract['scientific_dependencies']=={path.as_posix():digest for path,digest in worker.v3.EXPECTED_HASHES.items()}
    assert contract['cache_bytes']==submitter.transport.EXPECTED_CACHE_BYTES
    control=contract['prepared_control_file']
    assert control['remote_relative_path']==release.BATCH_REL and control['sha256']==release.BATCH_SHA256
    assert base64.b64decode(control['body_b64'])==(real_root/release.BATCH_REL).read_bytes()
    with pytest.raises(submitter.base.SubmissionError): submitter.local_contract("node007")


def fake_submission(monkeypatch,mode):
    calls=[]
    class FakeSession:
        def __enter__(self): return self
        def __exit__(self,*_args): pass
        def login(self,command):
            calls.append(("login",command))
            login_count=sum(kind=="login" for kind,*_ in calls)
            if (mode=="intent_loss" and login_count==1) or (mode=="sbatch_loss" and command.startswith("sbatch ")):
                raise EOFError("mock interrupted transport")
            return submitter.transport.Result("19299\n" if command.startswith("sbatch ") else "{}","",0)
    def preflight(_session,_contract,installed=False):
        calls.append(("preflight",installed))
        if mode=="postinstall_failure" and installed: raise ValueError("mock changed admission")
        return {}
    def install(_session,_contract):
        calls.append(("install",))
        return "f"*64
    monkeypatch.setattr(submitter,"Session",FakeSession)
    monkeypatch.setattr(submitter,"local_contract",lambda _node:{"prefix":worker.PREFIX,"sequence":2})
    monkeypatch.setattr(submitter,"preflight",preflight)
    monkeypatch.setattr(submitter,"install",install)
    return calls


def test_default_performs_no_install_intent_or_submission(monkeypatch,capsys):
    calls=fake_submission(monkeypatch,"success")
    assert submitter.main(["--node","node004"])==0
    assert calls==[("preflight",False)]
    payload=json.loads(capsys.readouterr().out)
    assert payload["state"]=="PREFLIGHT_OK" and payload["write_performed"] is False


@pytest.mark.parametrize("mode,state,count",[("success","SUBMITTED",1),("intent_loss","UNKNOWN_ACTIVE",0),
    ("sbatch_loss","UNKNOWN_SUBMITTED",1),("postinstall_failure","BLOCKED",0)])
def test_submission_is_once_and_uncertainty_forbids_automatic_replay(monkeypatch,capsys,mode,state,count):
    calls=fake_submission(monkeypatch,mode)
    assert submitter.main(["--node","node004","--submit"])==(0 if mode=="success" else 2)
    payload=json.loads(capsys.readouterr().out)
    assert payload["state"]==state and payload["automatic_retry_forbidden"] is True
    assert sum(kind=="install" for kind,*_ in calls)==1
    commands=[row[1] for row in calls if row[0]=="login"]
    assert sum(command.startswith("sbatch ") for command in commands)==count
    if mode=="sbatch_loss": assert payload["scientific_computation_performed"] is None


@pytest.mark.parametrize("quality_error",[False,True])
def test_new_result_only_is_verified_then_published_with_cleanup(tmp_path,monkeypatch,record,quality_error):
    events=[]
    class FakeLocks:
        fds=tuple(range(100,114))
        def close(self): events.append("locks_closed")
    class FakeProcess:
        pid=777
        returncode=0
        def __init__(self,*_args,**kwargs):
            assert kwargs["pass_fds"]==FakeLocks.fds
            events.append("spawn")
        def poll(self): return 0
        def wait(self,**_kwargs): return 0
    def validate(_json,_npz,_time,lower,upper):
        events.append("validate")
        assert (lower,upper)==worker.INTERVAL and worker.PREFIX in str(_json)
        if quality_error: raise worker.v3.DirectRunError("mock new-slice residual failure")
        return {"relative_residual_max":1e-8}
    def publish(_staged,canonical):
        events.append("publish")
        assert canonical.name==worker.PREFIX
        return {},{}
    def atomic_json(path,payload):
        # The approved helper fsyncs a Linux directory. This mocked worker
        # test exercises exclusive publication without that OS primitive.
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('x',encoding='utf-8') as stream: json.dump(payload,stream)
    monkeypatch.setenv("SLURM_JOB_ID","19299")
    monkeypatch.setattr(worker.subprocess,"Popen",FakeProcess)
    monkeypatch.setattr(worker.v3,"process_start_ticks",lambda _pid:1)
    monkeypatch.setattr(worker.v3,"discover_python_solver",lambda *_args:(778,2))
    monkeypatch.setattr(worker.v3,"validate_staged_result",validate)
    monkeypatch.setattr(worker.v3,"publish_no_replace",publish)
    monkeypatch.setattr(worker.v3,"atomic_json_no_replace",atomic_json)
    run_id=worker.RUN_ID_PREFIX+"mock"
    args=(tmp_path,Path("/snapshot/solver.py"),record,run_id,"node004",tuple(range(12)),tuple(range(24)),FakeLocks())
    if quality_error:
        with pytest.raises(worker.v3.DirectRunError): worker.run_science(*args)
        assert "publish" not in events
    else:
        assert worker.run_science(*args)==0
        assert events==["spawn","validate","publish","locks_closed"]
    exit_record=json.loads((tmp_path/".slurm_runs/stage1_v10k"/run_id/"exit.json").read_text())
    assert exit_record["prefix"]==worker.PREFIX
    assert exit_record["status"]==("runner_failed" if quality_error else "complete")
    assert events[-1]=="locks_closed"


def test_remote_preflight_only_reads_bound_small_evidence_and_declared_admission():
    compile(submitter.REMOTE_PREFLIGHT,"<new-preflight>","exec")
    compile(submitter.NODE_OBSERVATION,"<new-node-observation>","exec")
    assert "verify_release_record" in submitter.REMOTE_PREFLIGHT and "missing_release_evidence" in submitter.REMOTE_PREFLIGHT
    assert "build_release(" not in submitter.REMOTE_PREFLIGHT and "np.load" not in submitter.REMOTE_PREFLIGHT
    assert "len(peers)>=6" in submitter.REMOTE_PREFLIGHT and "fcntl.LOCK_SH" in submitter.REMOTE_PREFLIGHT
    assert "S1_MANIFEST_SHA256" in Path(submitter.LOCAL_ROOT/submitter.LAUNCHER_REL).read_text()


@pytest.mark.parametrize('claim_exists',[False,True])
def test_claim_only_target_blocks_but_first_node_use_is_unoccupied(tmp_path,monkeypatch,capsys,claim_exists):
    claim=tmp_path/'.direct_claims/stage1_v10k'/worker.PREFIX
    if claim_exists: claim.mkdir(parents=True)
    path=tmp_path/'.direct_locks/stage1_v10k.lock'
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(b'')
    fake_fcntl=SimpleNamespace(LOCK_SH=1,LOCK_EX=2,LOCK_NB=4,LOCK_UN=8,flock=lambda *_args:None)
    monkeypatch.setitem(sys.modules,'fcntl',fake_fcntl)
    def query(command,**_kwargs):
        assert command[0] in ('squeue','sinfo')
        return SimpleNamespace(returncode=0,stderr='',stdout='' if command[0]=='squeue' else 'node004|idle|0|100000|200000|192')
    monkeypatch.setattr(submitter.worker.subprocess,'run',query)
    body=(Path(__file__).resolve().parents[1]/release.BATCH_REL).read_bytes()
    source=f'BATCH_REL={release.BATCH_REL!r}\nBATCH_SHA256={release.BATCH_SHA256!r}\ndef verify_release_record(record): return record\n'
    contract=dict(prefix=worker.PREFIX,requested_node='node004',code_snapshot='unused_new_snapshot',files={},release={},
        scientific_dependencies={},cache_relative_path='unused_mock_cache',cache_bytes=0)
    control=dict(remote_relative_path=release.BATCH_REL,sha256=release.BATCH_SHA256,size=len(body))
    contract['release']['evidence_files']=[control]
    contract['prepared_control_file']=dict(control,body_b64=base64.b64encode(body).decode())
    monkeypatch.setattr(sys,'argv',['mock',str(tmp_path),json.dumps(contract),'0',source])
    if claim_exists:
        with pytest.raises(SystemExit) as error:
            exec(compile(submitter.REMOTE_PREFLIGHT,'<mock-new-preflight>','exec'),{})
        assert error.value.code==20
    else:
        exec(compile(submitter.REMOTE_PREFLIGHT,'<mock-new-preflight>','exec'),{})
    observation=json.loads(capsys.readouterr().out)
    assert observation['existing']==([str(claim)] if claim_exists else [])
    assert observation['node_lock_available'] is True


@pytest.mark.parametrize('changed',[False,True])
def test_original_dependency_guard_is_used_once_only_after_fixed_map_match(monkeypatch,changed):
    expected={path.as_posix():digest for path,digest in worker.v3.EXPECTED_HASHES.items()}
    calls=[]
    def original_reader():
        calls.append('original_v3_reader')
        return expected
    monkeypatch.setattr(worker.v3,'verify_dependency_hashes',original_reader)
    manifest=dict(scientific_dependencies=deepcopy(expected))
    if changed:
        manifest['scientific_dependencies'][worker.v3.CACHE_REL.as_posix()]='0'*64
        with pytest.raises(worker.engine.SlurmRunError): worker.verify_scientific_dependencies(manifest)
        assert calls==[]
    else:
        assert worker.verify_scientific_dependencies(manifest)==expected
        assert calls==['original_v3_reader']


@pytest.mark.parametrize('missing,installed,blocked',[
    ('control',False,False),('scientific',False,True),('control',True,True)])
def test_prepared_control_file_exception_never_allows_missing_scientific_input(
        tmp_path,monkeypatch,capsys,missing,installed,blocked):
    batch_bytes=(Path(__file__).resolve().parents[1]/release.BATCH_REL).read_bytes()
    control=dict(remote_relative_path=release.BATCH_REL,sha256=release.BATCH_SHA256,size=len(batch_bytes))
    scientific_bytes=b'accepted small scientific evidence'
    scientific=dict(remote_relative_path='figures/accepted_slice.json',
        sha256=submitter.base.sha256_bytes(scientific_bytes),size=len(scientific_bytes))
    for binding,body in ((control,batch_bytes),(scientific,scientific_bytes)):
        if binding==control and missing=='control' or binding==scientific and missing=='scientific': continue
        path=tmp_path/binding['remote_relative_path']
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(body)
    legacy=tmp_path/'.direct_locks/stage1_v10k.lock'
    legacy.parent.mkdir(parents=True,exist_ok=True)
    legacy.write_bytes(b'')
    monkeypatch.setitem(sys.modules,'fcntl',SimpleNamespace(
        LOCK_SH=1,LOCK_EX=2,LOCK_NB=4,LOCK_UN=8,flock=lambda *_args:None))
    def query(command,**_kwargs):
        assert command[0] in ('squeue','sinfo')
        return SimpleNamespace(returncode=0,stderr='',stdout='' if command[0]=='squeue' else 'node004|idle|0|100000|200000|192')
    monkeypatch.setattr(submitter.worker.subprocess,'run',query)
    contract=dict(prefix=worker.PREFIX,requested_node='node004',code_snapshot='unused_new_snapshot',files={},
        release=dict(evidence_files=[control,scientific]),scientific_dependencies={},
        cache_relative_path='unused_mock_cache',cache_bytes=0,
        prepared_control_file=dict(control,body_b64=base64.b64encode(batch_bytes).decode()))
    source=f'BATCH_REL={release.BATCH_REL!r}\nBATCH_SHA256={release.BATCH_SHA256!r}\ndef verify_release_record(record): return record\n'
    monkeypatch.setattr(sys,'argv',['mock',str(tmp_path),json.dumps(contract),'1' if installed else '0',source])
    if blocked:
        with pytest.raises(SystemExit) as error: exec(compile(submitter.REMOTE_PREFLIGHT,'<new-control-preflight>','exec'),{})
        assert error.value.code==20
    else:
        exec(compile(submitter.REMOTE_PREFLIGHT,'<new-control-preflight>','exec'),{})
    observation=json.loads(capsys.readouterr().out)
    assert observation['missing_release_evidence']==([scientific['remote_relative_path']] if missing=='scientific'
        else [control['remote_relative_path']] if installed else [])
    assert observation['prepared_control_file_uninstalled'] is (missing=='control' and not installed)
