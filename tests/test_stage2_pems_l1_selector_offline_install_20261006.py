"""New software-only Slurm contracts; no remote, archive download or runtime execution."""

from copy import deepcopy
import hashlib
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from scripts.revision import stage2_pems_l1_selector_offline_install_worker_20261006 as worker
from scripts.revision import submit_stage2_pems_l1_selector_offline_install_20261006_via_gpu2 as entry


@pytest.fixture
def tmp_path():
    path=Path(__file__).resolve().parents[1]/'.tmp'/('selector_software_install_contract_'+uuid4().hex)
    path.mkdir()
    return path


@pytest.fixture
def manifest():
    plan=json.loads((entry.LOCAL_ROOT/entry.download.PLAN_REL).read_text(encoding='utf-8'))
    context=entry.download.load_local_preparation(plan)
    context['download_bindings']=entry.transfer.load_local_download(context)
    inventory=dict(entry.transfer.transfer_identity(context,plan),state='HPC_FROZEN_ARCHIVES_READY',
        software_transferred=True,inventory_published_last=True,
        archives=[dict(item,archive_relative_path='archives/'+item['filename']) for item in context['packages']])
    verified={item['filename']:{key:item[key] for key in ('archive_size','sha256')} for item in context['packages']}
    return dict(phase_id=worker.PHASE_ID,node='node004',uid=1004,gid=1008,
        tool_root=worker.pure.HPC_TOOL,runtime_prefix=worker.pure.HPC_PREFIX,target=context['target'],
        packages=context['packages'],transfer_inventory=inventory,
        local_explicit=worker.pure.local_explicit(context['packages'],context['target'],worker.pure.HPC_TOOL+'/archives',verified),
        allocation=dict(cpus=2,memory_gib=4,walltime_minutes=30),registry_append_disclosed=True,input_bindings={},source_files={})


def test_contract_uses_frozen_software_closure_and_file_urls_only(manifest):
    assert len(worker.validate_manifest(manifest))==31
    assert len(worker.archives(manifest))==32
    command=worker.install_argv(manifest)
    assert '--no-rc' in command and '--offline' in command and '--copy' in command
    assert not {'--channel','--dry-run','--download-only'} & set(command)
    assert manifest['local_explicit'].startswith('@EXPLICIT\nfile:///')
    assert 'https://' not in manifest['local_explicit']
    assert worker.BOOTSTRAP_SHA256==entry.transfer.prepared.MICROMAMBA_SHA256
    assert entry.Session is entry.transport.Session


@pytest.mark.parametrize('change',['python','build','transfer','explicit','allocation'])
def test_changed_installation_contract_is_held(manifest,change):
    changed=deepcopy(manifest)
    if change=='python': next(item for item in changed['packages'] if item['name']=='python')['version']='3.13.14'
    elif change=='build': next(item for item in changed['packages'] if item['name']=='numpy')['build']='other_build'
    elif change=='transfer': changed['transfer_inventory']['inventory_published_last']=False
    elif change=='explicit': changed['local_explicit']='@EXPLICIT\nhttps://other/url\n'
    else: changed['allocation']['memory_gib']=176
    with pytest.raises(ValueError): worker.validate_manifest(changed)


def test_worker_guard_precedes_input_reads_or_runtime_loads(monkeypatch):
    def guard(): raise worker.hpc_compute_guard.SlurmComputeContextError('mock workstation')
    monkeypatch.setattr(worker.hpc_compute_guard,'assert_slurm_compute_context',guard)
    monkeypatch.setattr(worker,'read_small',lambda *_args:pytest.fail('input read before compute guard'))
    monkeypatch.setattr(worker.subprocess,'run',lambda *_args,**_kw:pytest.fail('runtime before compute guard'))
    with pytest.raises(worker.hpc_compute_guard.SlurmComputeContextError): worker.main(['--expected-manifest-sha256','0'*64])


@pytest.mark.parametrize('node',['node007','node003'])
def test_software_worker_cannot_use_another_compute_node(monkeypatch,node):
    monkeypatch.setattr(worker.hpc_compute_guard,'assert_slurm_compute_context',lambda:node)
    monkeypatch.setattr(worker,'read_small',lambda *_args:pytest.fail('read on wrong node'))
    with pytest.raises(ValueError,match='node004'): worker.main(['--expected-manifest-sha256','0'*64])


def test_local_entry_is_held_before_session_without_actual_transfer_copy(tmp_path,monkeypatch):
    real_root=entry.LOCAL_ROOT
    plan=tmp_path/entry.download.PLAN_REL
    plan.parent.mkdir(parents=True)
    plan.write_bytes((real_root/entry.download.PLAN_REL).read_bytes())
    monkeypatch.setattr(entry,'LOCAL_ROOT',tmp_path)
    monkeypatch.setattr(entry.download,'load_local_preparation',lambda _plan:{'source_bindings':{}})
    monkeypatch.setattr(entry.transfer,'load_local_download',lambda _context:{})
    monkeypatch.setattr(entry,'Session',lambda:pytest.fail('connect before actual transfer inputs'))
    with pytest.raises(FileNotFoundError): entry.local_contract()


def test_readonly_entry_has_no_archive_body_hash_or_install_operation():
    source=entry.readonly_source()
    compile(source,'<software-readonly>','exec')
    assert 'verify_archive_bytes' not in source and 'subprocess.run' not in source
    assert 'runtime_install_intent.json' in source and 'transfer_inventory.json' in source
    assert 'install_runtime' not in source and 'extractfile' not in source
    assert 'install_submit_intent.json' in source
    launcher=(entry.LOCAL_ROOT/'scripts/revision'/entry.SOURCE_FILES[-1]).read_text()
    for value in ('--nodelist=node004','--cpus-per-task=2','--mem=4G','--time=00:30:00','--no-requeue'):
        assert value in launcher
    assert 'sudo' not in launcher and '--provision' not in launcher


def fake_runtime(monkeypatch,tmp_path,manifest,mode):
    tool=tmp_path/'tool'; tool.mkdir()
    manifest=deepcopy(manifest); manifest['tool_root']=str(tool); manifest['runtime_prefix']=str(tmp_path/'dedicated_runtime')
    calls=[]
    def verify(inputs):
        assert len(worker.archives(inputs))==32
        assert (tool/'runtime_install_intent.json').is_file()
        calls.append('verify32')
        if mode=='archive_error': raise ValueError('mock archive SHA mismatch')
    monkeypatch.setattr(worker,'verify_archive_bytes',verify)
    class Archive:
        def __enter__(self): return self
        def __exit__(self,*_args): pass
        def extractfile(self,name):
            assert name=='bin/micromamba'
            return BytesIO(b'fake bootstrap, never executable')
    monkeypatch.setattr(worker.tarfile,'open',lambda *_args:Archive())
    def run(command,**kwargs):
        calls.append(command)
        assert not {'GPU2_PASSWORD','HPC_PASSWORD','PYTHONPATH','LD_LIBRARY_PATH','CONDA_OVERRIDE_GLIBC'} & set(kwargs['env'])
        if '--offline' in command:
            assert kwargs['timeout']==1200 and '--copy' in command
            if mode=='install_error': return SimpleNamespace(returncode=1)
            prefix=Path(manifest['runtime_prefix']); (prefix/'conda-meta').mkdir(parents=True)
            for item in manifest['packages']:
                record={key:item[key] for key in ('name','version','build','subdir')}
                if mode=='build_error' and item['name']=='numpy': record['build']='wrong_numpy_build'
                (prefix/'conda-meta'/(item['name']+'.json')).write_text(json.dumps(record))
            return SimpleNamespace(returncode=0)
        assert command[1:3]==['-I','-B'] and kwargs['timeout']==60
        assert command[0]==str(Path(manifest['runtime_prefix'])/'bin/python')
        identity=dict(python_version='3.13.14' if mode=='version_error' else '3.13.15',numpy_version='2.4.4',
            conventional_cpython_abi=mode!='abi_error',python_executable=command[0],numpy_file='mock_prefix/numpy/__init__.py',
            abi_flags='',soabi='cpython-313-x86_64-linux-gnu')
        kwargs['stdout'].write(json.dumps(identity).encode())
        return SimpleNamespace(returncode=0)
    monkeypatch.setenv('SLURM_JOB_ID','19399')
    monkeypatch.setenv('GPU2_PASSWORD','mock-secret')
    monkeypatch.setenv('HPC_PASSWORD','mock-secret')
    monkeypatch.setenv('CONDA_OVERRIDE_GLIBC','mock_wrong_glibc')
    monkeypatch.setattr(worker.subprocess,'run',run)
    return manifest,tool,calls


def test_software_installation_identity_and_inventory_last(monkeypatch,tmp_path,manifest):
    inputs,tool,calls=fake_runtime(monkeypatch,tmp_path,manifest,'success')
    publications=[]; original=worker.exclusive_json
    def publish(path,payload): publications.append(path.name); original(path,payload)
    monkeypatch.setattr(worker,'exclusive_json',publish)
    result=worker.install_runtime(inputs,'a'*64)
    assert result['state']=='SOFTWARE_RUNTIME_VERIFIED' and result['scientific_computation_performed'] is False
    assert result['package_count']==31 and result['numpy_conda_build']=='py313hf6604e3_0'
    assert result['registry_append_disclosed'] is True
    assert publications==['runtime_install_intent.json','runtime_install_receipt.json','runtime_install_inventory.json']
    assert len(calls)==3 and calls[0]=='verify32'
    assert worker.install_runtime(inputs,'a'*64)['state']=='BLOCKED'
    assert len(calls)==3


@pytest.mark.parametrize('mode',['archive_error','install_error','build_error','version_error','abi_error'])
def test_failed_software_attempt_preserves_receipt_and_never_publishes_or_replays(monkeypatch,tmp_path,manifest,mode):
    inputs,tool,calls=fake_runtime(monkeypatch,tmp_path,manifest,mode)
    result=worker.install_runtime(inputs,'a'*64)
    assert result['state']=='SOFTWARE_INSTALL_FAILED' and result['automatic_retry_forbidden'] is True
    assert (tool/'runtime_install_receipt.json').is_file() and not (tool/'runtime_install_inventory.json').exists()
    before=len(calls)
    assert worker.install_runtime(inputs,'a'*64)['state']=='BLOCKED' and len(calls)==before


def fake_controller(monkeypatch,tmp_path,mode):
    calls=[]; (tmp_path/'logs').mkdir()
    class Session:
        def __enter__(self): return self
        def __exit__(self,*_args): pass
        def login(self,command):
            calls.append(command)
            if mode=='sbatch_loss' and command.startswith('sbatch '): raise EOFError('mock lost sbatch response')
            if mode=='intent_loss' and sum(isinstance(call,str) for call in calls)==1:
                raise EOFError('mock intent response loss')
            return entry.transport.Result('19399\n' if command.startswith('sbatch ') else '{}','',0)
    def preflight(_session,_manifest,installed=False):
        calls.append(('preflight',installed))
        if mode=='changed_admission' and installed: raise ValueError('mock changed admission')
        return {}
    monkeypatch.setattr(entry,'LOCAL_ROOT',tmp_path)
    monkeypatch.setattr(entry,'local_contract',lambda:{'tool_root':worker.pure.HPC_TOOL})
    monkeypatch.setattr(entry,'Session',Session)
    monkeypatch.setattr(entry,'preflight',preflight)
    monkeypatch.setattr(entry,'install_source',lambda *_args:'a'*64)
    return calls


def test_default_is_readonly_and_has_no_local_or_remote_submit_intent(monkeypatch,tmp_path,capsys):
    calls=fake_controller(monkeypatch,tmp_path,'success')
    assert entry.main([])==0 and calls==[('preflight',False)]
    assert json.loads(capsys.readouterr().out)['write_performed'] is False
    assert not (tmp_path/entry.LOCAL_INTENT_REL).exists()


@pytest.mark.parametrize('mode,state',[
    ('success','SOFTWARE_SUBMITTED'),('sbatch_loss','UNKNOWN_SUBMITTED'),
    ('intent_loss','UNKNOWN_SOFTWARE_INSTALL_DISPATCH'),('changed_admission','UNKNOWN_SOFTWARE_INSTALL_DISPATCH')])
def test_one_actual_software_submission_and_uncertain_responses_cannot_replay(monkeypatch,tmp_path,capsys,mode,state):
    calls=fake_controller(monkeypatch,tmp_path,mode)
    assert entry.main(['--submit'])==(0 if mode=='success' else 2)
    result=json.loads(capsys.readouterr().out)
    assert result['state']==state and result['automatic_retry_forbidden'] is True
    sbatch_calls=sum(isinstance(call,str) and call.startswith('sbatch ') for call in calls)
    assert sbatch_calls==(1 if mode in ('success','sbatch_loss') else 0)
    assert entry.main(['--submit'])==2
    assert json.loads(capsys.readouterr().out)['automatic_retry_forbidden'] is True
    assert sum(isinstance(call,str) and call.startswith('sbatch ') for call in calls)==sbatch_calls
