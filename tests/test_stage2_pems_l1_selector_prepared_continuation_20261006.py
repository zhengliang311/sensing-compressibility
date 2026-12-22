"""Focused contracts for the observed prepared-source, no-sbatch continuation only."""

import hashlib
import json
from pathlib import Path
from uuid import uuid4

import pytest

from scripts.revision import submit_stage2_pems_l1_selector_offline_install_20261006_via_gpu2 as entry


@pytest.fixture
def prepared(monkeypatch):
    root=Path(__file__).resolve().parents[1]/'.tmp'/('selector_prepared_continuation_'+uuid4().hex)
    (root/'logs').mkdir(parents=True)
    tool=root/'tool'; source=tool/entry.worker.SOURCE_DIRECTORY; source.mkdir(parents=True)
    files={}
    for name in entry.SOURCE_FILES:
        body=('mock frozen '+name).encode(); (source/name).write_bytes(body)
        files[name]=hashlib.sha256(body).hexdigest()
    manifest=dict(tool_root=str(tool),source_files=files)
    body=json.dumps(manifest,sort_keys=True).encode()+b'\n'
    (source/entry.worker.MANIFEST_NAME).write_bytes(body)
    digest=hashlib.sha256(body).hexdigest()
    intent=dict(state='SOFTWARE_SUBMIT_DISPATCH_STARTED',phase_id=entry.worker.PHASE_ID,
        tool_root=str(tool),automatic_retry_forbidden=True,scientific_computation_performed=False)
    receipt=dict(state='UNKNOWN_SOFTWARE_INSTALL_DISPATCH',submit_dispatch_attempted=True,sbatch_called=False,
        error='software target/input admission failed: FileNotFoundError: '+str(tool)+'/'+entry.worker.SOURCE_DIRECTORY+'/'+entry.SOURCE_FILES[0],
        automatic_retry_forbidden=True,scientific_computation_performed=False)
    for relative,record in ((entry.LOCAL_INTENT_REL,intent),(entry.LOCAL_RECEIPT_REL,receipt)):
        (root/relative).write_text(json.dumps(record),encoding='utf-8')
    monkeypatch.setattr(entry,'LOCAL_ROOT',root)
    monkeypatch.setattr(entry,'local_contract',lambda:manifest)
    return root,tool,source,manifest,digest


def controller(monkeypatch,prepared,mode='success'):
    calls=[]
    class Session:
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def login(self,command):
            calls.append(command)
            if mode=='intent_loss' and len(calls)==1: raise EOFError('mock intent response lost')
            if mode=='sbatch_loss' and command.startswith('sbatch '): raise EOFError('mock sbatch response lost')
            return entry.transport.Result('19400\n' if command.startswith('sbatch ') else '{}','',0)
    def preflight(session,manifest,digest):
        return entry.prepared_source_check(manifest,digest)
    monkeypatch.setattr(entry,'Session',Session)
    monkeypatch.setattr(entry,'prepared_preflight',preflight)
    monkeypatch.setattr(entry,'install_source',lambda *args:pytest.fail('prepared continuation must not install source'))
    return calls


def test_prior_sbatch_or_unknown_failure_is_held_before_connection(monkeypatch,prepared,capsys):
    root,tool,source,manifest,digest=prepared
    path=root/entry.LOCAL_RECEIPT_REL
    receipt=json.loads(path.read_text()); receipt['sbatch_called']=True
    path.write_text(json.dumps(receipt))
    monkeypatch.setattr(entry,'Session',lambda:pytest.fail('connect after prior sbatch'))
    assert entry.main(['--prepared-preflight'])==2
    assert json.loads(capsys.readouterr().out)['state']=='BLOCKED'
    receipt['sbatch_called']=False; receipt['state']='UNKNOWN_SUBMITTED'
    path.write_text(json.dumps(receipt))
    assert entry.main(['--continue-prepared'])==2
    assert json.loads(capsys.readouterr().out)['state']=='BLOCKED'


@pytest.mark.parametrize('changed',['source','manifest'])
def test_complete_original_source_and_manifest_bytes_required(prepared,changed):
    root,tool,source,manifest,digest=prepared
    assert len(entry.prepared_source_check(manifest,digest)['files'])==4
    path=source/(entry.SOURCE_FILES[0] if changed=='source' else entry.worker.MANIFEST_NAME)
    path.write_bytes(b'changed frozen bytes')
    with pytest.raises(ValueError,match='differs'): entry.prepared_source_check(manifest,digest)


def test_remote_actual_attempt_evidence_forbids_continuation(prepared,monkeypatch,capsys):
    root,tool,source,manifest,digest=prepared
    controller(monkeypatch,prepared)
    (tool/'runtime_install_intent.json').write_text('{}')
    assert entry.main(['--continue-prepared'])==2
    result=json.loads(capsys.readouterr().out)
    assert result['state']=='BLOCKED' and result['sbatch_called'] is False
    assert not (root/entry.LOCAL_CONTINUATION_INTENT_REL).exists()
    assert 'sacct' in entry.PREPARED_ATTEMPTS_READONLY and '--name=scomp-selector-software-install' in entry.PREPARED_ATTEMPTS_READONLY


@pytest.mark.parametrize('name',[
    'selector_software_install_20261006T123000Z_19400.out',
    'selector_software_install_continue_20261006T123000Z_19400.err'])
def test_output_only_software_attempt_forbids_prepared_continuation(prepared,name):
    root,tool,source,manifest,digest=prepared
    (tool/name).write_bytes(b'')
    with pytest.raises(FileExistsError,match='prior software Slurm output'):
        entry.prepared_source_check(manifest,digest)
    assert not (root/entry.LOCAL_CONTINUATION_INTENT_REL).exists()


def test_prepared_preflight_is_readonly_and_original_records_unchanged(monkeypatch,prepared,capsys):
    root,tool,source,manifest,digest=prepared
    originals=[(root/name).read_bytes() for name in (entry.LOCAL_INTENT_REL,entry.LOCAL_RECEIPT_REL)]
    calls=controller(monkeypatch,prepared)
    assert entry.main(['--prepared-preflight'])==0
    result=json.loads(capsys.readouterr().out)
    assert result['state']=='PREPARED_PREFLIGHT_OK' and result['write_performed'] is False and calls==[]
    assert not (root/entry.LOCAL_CONTINUATION_INTENT_REL).exists()
    assert originals==[(root/name).read_bytes() for name in (entry.LOCAL_INTENT_REL,entry.LOCAL_RECEIPT_REL)]


def test_single_continuation_uses_frozen_launcher_and_preserves_original_attempt(monkeypatch,prepared,capsys):
    root,tool,source,manifest,digest=prepared
    originals=[(root/name).read_bytes() for name in (entry.LOCAL_INTENT_REL,entry.LOCAL_RECEIPT_REL)]
    calls=controller(monkeypatch,prepared)
    assert entry.main(['--continue-prepared'])==0
    result=json.loads(capsys.readouterr().out)
    assert result['job_id']=='19400' and result['execution_manifest_sha256']==digest
    assert result['prepared_source_continuation'] is True and result['scientific_computation_performed'] is False
    command=next(command for command in calls if command.startswith('sbatch '))
    assert digest in command and (entry.worker.SOURCE_DIRECTORY+'/'+entry.SOURCE_FILES[-1]) in command
    assert len(calls)==3 and sum(command.startswith('sbatch ') for command in calls)==1
    assert (root/entry.LOCAL_CONTINUATION_INTENT_REL).is_file() and (root/entry.LOCAL_CONTINUATION_RECEIPT_REL).is_file()
    assert originals==[(root/name).read_bytes() for name in (entry.LOCAL_INTENT_REL,entry.LOCAL_RECEIPT_REL)]
    assert entry.main(['--submit'])==2
    capsys.readouterr()
    assert len(calls)==3


@pytest.mark.parametrize('mode,called,state',[
    ('intent_loss',False,'UNKNOWN_PREPARED_SOFTWARE_DISPATCH'),('sbatch_loss',True,'UNKNOWN_SUBMITTED')])
def test_lost_response_retained_without_continuation_replay(monkeypatch,prepared,capsys,mode,called,state):
    root,tool,source,manifest,digest=prepared
    calls=controller(monkeypatch,prepared,mode)
    assert entry.main(['--continue-prepared'])==2
    result=json.loads(capsys.readouterr().out)
    assert result['state']==state and result['sbatch_called'] is called
    assert result['continuation_dispatch_attempted'] is True and result['automatic_retry_forbidden'] is True
    saved=(root/entry.LOCAL_CONTINUATION_RECEIPT_REL).read_bytes(); count=len(calls)
    assert entry.main(['--continue-prepared'])==2
    assert json.loads(capsys.readouterr().out)['state']=='BLOCKED'
    assert len(calls)==count and (root/entry.LOCAL_CONTINUATION_RECEIPT_REL).read_bytes()==saved
