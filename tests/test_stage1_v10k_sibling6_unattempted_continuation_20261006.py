"""Only the explicitly reviewed, genuinely unattempted seq6 continuation."""

from copy import deepcopy
import json
from pathlib import Path
from uuid import uuid4

import pytest

from scripts.revision import submit_stage1_v10k_postpilot_siblings_slurm_20261006_via_gpu2 as entry

ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture
def local(monkeypatch):
    path=ROOT/".tmp"/("sibling6_continuation_fixture_"+uuid4().hex)
    (path/"logs").mkdir(parents=True)
    for relative in (entry.CONTINUATION_DISPATCH_REL,entry.CONTINUATION_FAILED_REL,entry.CONTINUATION_ABSENCE_REL):
        (path/relative).write_bytes((ROOT/relative).read_bytes())
    monkeypatch.setattr(entry,"LOCAL_ROOT",path)
    return path


def fake_route(monkeypatch, mode="success"):
    calls=[]
    task=dict(sequence=6,prefix="all4_w10_07750000_08000000_recert_r2")
    contract=dict(sequence=6,task=task,prefix=task["prefix"],job_name="s1-v10k-postpilot-seq6",
        code_snapshot=entry.worker.snapshot_relative(6).as_posix())
    class Session:
        def __enter__(self):
            calls.append("enter")
            if mode=="connect_loss": raise EOFError()
            return self
        def __exit__(self,*_args): calls.append("exit")
        def node(self,*_args,**_kwargs): pytest.fail("unexpected native remote node invocation")
        def login(self,command):
            calls.append("sbatch" if command.startswith("sbatch ") else "login")
            if mode=="sbatch_loss" and command.startswith("sbatch "): raise EOFError("mock submit response lost")
            return entry.transport.Result("19299\n" if command.startswith("sbatch ") else "{}","",0)
    def preflight(_session,_contract,installed=False):
        calls.append("fresh_installed" if installed else "fresh")
        if mode=="resources_busy": raise entry.base.SubmissionError("mock resources not available")
        return {}
    def install(_session,_contract): calls.append("install"); return "f"*64
    save=entry.save_continuation_record
    def record(relative,payload):
        calls.append("local_intent" if relative==entry.CONTINUATION_INTENT_REL else "local_receipt")
        save(relative,payload)
    monkeypatch.setattr(entry,"local_contract",lambda *_args:deepcopy(contract))
    monkeypatch.setattr(entry,"Session",Session)
    monkeypatch.setattr(entry,"preflight",preflight)
    monkeypatch.setattr(entry,"install",install)
    monkeypatch.setattr(entry,"save_continuation_record",record)
    return calls


def test_saved_real_absence_allows_only_named_unattempted_seq6(local):
    before=(local/entry.CONTINUATION_FAILED_REL).read_bytes()
    evidence=entry.continuation_evidence(6,"node006")
    assert evidence["original_entry_response"]["state"]=="BLOCKED"
    assert evidence["sequence6"]["existing_target_paths"]==[]
    assert evidence["absence_observed_at_utc"]=="2026-10-06T08:35:16Z"
    assert (local/entry.CONTINUATION_FAILED_REL).read_bytes()==before
    with pytest.raises(entry.base.SubmissionError): entry.continuation_evidence(4,"node001")
    with pytest.raises(entry.base.SubmissionError): entry.continuation_evidence(6,"node004")


def test_actual_or_unknown_prior_attempt_and_nonabsence_are_held(local):
    original=json.loads((local/entry.CONTINUATION_FAILED_REL).read_text())
    changed=deepcopy(original)
    changed["entry_response"]["installation_attempted"]=True
    (local/entry.CONTINUATION_FAILED_REL).write_text(json.dumps(changed))
    with pytest.raises(entry.base.SubmissionError): entry.continuation_evidence(6,"node006")
    changed=deepcopy(original)
    changed["entry_response"]["state"]="UNKNOWN_SUBMITTED"
    (local/entry.CONTINUATION_FAILED_REL).write_text(json.dumps(changed))
    with pytest.raises(entry.base.SubmissionError): entry.continuation_evidence(6,"node006")
    (local/entry.CONTINUATION_FAILED_REL).write_text(json.dumps(original))
    absence=json.loads((local/entry.CONTINUATION_ABSENCE_REL).read_text())
    absence["sequence6"]["existing_target_paths"]=[".slurm_submit_intents/stage1_v10k/consumed.json"]
    (local/entry.CONTINUATION_ABSENCE_REL).write_text(json.dumps(absence))
    with pytest.raises(entry.base.SubmissionError): entry.continuation_evidence(6,"node006")


def test_original_submit_cannot_bypass_consumed_dispatch(local,monkeypatch,capsys):
    monkeypatch.setattr(entry,"Session",lambda:pytest.fail("consumed original submit reached Session"))
    assert entry.main(["--sequence","6","--node","node006","--submit"])==2
    result=json.loads(capsys.readouterr().out)
    assert result["state"]=="BLOCKED"
    assert result["automatic_retry_forbidden"] is True
    assert all(result[key] is False for key in ("installation_attempted","submit_intent_attempted","sbatch_called"))
    assert not (local/entry.CONTINUATION_INTENT_REL).exists()
    assert not (local/entry.CONTINUATION_RECEIPT_REL).exists()


def test_fresh_admission_then_exclusive_continuation_uses_existing_single_execution(local,monkeypatch,capsys):
    calls=fake_route(monkeypatch)
    assert entry.main(["--sequence","6","--node","node006","--continue-unattempted"])==0
    result=json.loads(capsys.readouterr().out)
    assert result["state"]=="SUBMITTED" and result["job_id"]=="19299"
    assert calls==["enter","fresh","local_intent","install","fresh_installed","login","sbatch","login","local_receipt","exit"]
    intent=json.loads((local/entry.CONTINUATION_INTENT_REL).read_text())
    receipt=json.loads((local/entry.CONTINUATION_RECEIPT_REL).read_text())
    assert intent["prefix"]==receipt["prefix"]=="all4_w10_07750000_08000000_recert_r2"
    assert intent["automatic_retry_forbidden"] is True
    assert receipt["continuation_mode"]=="continue_unattempted"
    with pytest.raises(FileExistsError): entry.save_continuation_record(entry.CONTINUATION_RECEIPT_REL,{})


@pytest.mark.parametrize("mode,state",[("connect_loss","BLOCKED"),("sbatch_loss","UNKNOWN_SUBMITTED")])
def test_continuation_response_loss_is_retained_and_cannot_replay(local,monkeypatch,capsys,mode,state):
    calls=fake_route(monkeypatch,mode)
    args=["--sequence","6","--node","node006","--continue-unattempted"]
    assert entry.main(args)==2
    first=json.loads(capsys.readouterr().out)
    assert first["state"]==state and first["automatic_retry_forbidden"] is True
    assert first["continuation_dispatch_started"] is True
    assert first["node"]=="node006" and first["prefix"]=="all4_w10_07750000_08000000_recert_r2"
    assert first["continuation_evidence"]["absence_observed_at_utc"]=="2026-10-06T08:35:16Z"
    retained=(local/entry.CONTINUATION_RECEIPT_REL).read_bytes()
    count=len(calls)
    assert entry.main(args)==2
    second=json.loads(capsys.readouterr().out)
    assert second["state"]=="BLOCKED" and second["continuation_dispatch_started"] is False
    assert second["automatic_retry_forbidden"] is True
    assert len(calls)==count
    assert (local/entry.CONTINUATION_RECEIPT_REL).read_bytes()==retained
    if mode=="connect_loss":
        assert calls==["enter","local_receipt"]
        assert first["installation_attempted"] is first["submit_intent_attempted"] is first["sbatch_called"] is False
    else: assert calls.count("sbatch")==1


def test_waiting_for_resources_remains_default_read_only_without_continuation_record(local,monkeypatch,capsys):
    calls=fake_route(monkeypatch,"resources_busy")
    assert entry.main(["--sequence","6","--node","node006"])==2
    result=json.loads(capsys.readouterr().out)
    assert result["state"]=="BLOCKED" and result["automatic_retry_forbidden"] is False
    assert calls==["enter","fresh","exit"]
    assert not (local/entry.CONTINUATION_INTENT_REL).exists()
    assert not (local/entry.CONTINUATION_RECEIPT_REL).exists()
