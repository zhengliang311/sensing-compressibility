"""Zero-action by default; --provision creates the distinct selector runtime once."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dispatch_stage1_v10k_direct_via_gpu2 as direct

Session = direct.Session
PLAN = {
    "node": "node004", "uid": 1004, "gid": 1008,
    "tool_root": "/home/zhengliang01/scheduleurm_work/runtime_tools/scomp-selector-20261001",
    "runtime_prefix": "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-selector-py313-np244",
    "micromamba_url": "https://api.anaconda.org/download/conda-forge/micromamba/2.9.0/linux-64/micromamba-2.9.0-0.tar.bz2",
    "micromamba_sha256": "8761c382127e6363bd9e0a2451aa3ef90d071a79133f736e2f759a3bf13040dd",
    "micromamba_member": "bin/micromamba",
    "specs": ["python=3.13", "python_abi=3.13=*_cp313", "numpy=2.4.4=py313hf6604e3_0"],
    "download_timeout_seconds": 60, "create_timeout_seconds": 1200,
}
CONTROL_TIMEOUT_SECONDS = 1500

RUNTIME_IDENTITY_SOURCE = r'''
import json, pathlib, sys, sysconfig, numpy
prefix=pathlib.Path(sys.argv[1]).resolve()
if sys.version_info[:2]!=(3,13) or numpy.__version__!='2.4.4':
    raise SystemExit('selector Python/NumPy version differs')
if 't' in sys.abiflags or sysconfig.get_config_var('Py_GIL_DISABLED'):
    raise SystemExit('selector runtime is not the conventional CPython ABI')
if not pathlib.Path(sys.executable).resolve().is_relative_to(prefix) or not pathlib.Path(numpy.__file__).resolve().is_relative_to(prefix):
    raise SystemExit('runtime modules are not loaded from the dedicated prefix')
print(json.dumps(dict(python_version=sys.version.split()[0],numpy_version=numpy.__version__,
    python_executable=sys.executable,numpy_file=numpy.__file__,abi_flags=sys.abiflags,
    conventional_cpython_abi=True),sort_keys=True))
'''

REMOTE_PROVISION = r'''
import hashlib, json, os, pathlib, shutil, socket, subprocess, sys, tarfile, time, urllib.request
def precheck(plan):
    if socket.gethostname().split('.',1)[0]!=plan['node'] or (os.getuid(),os.getgid())!=(plan['uid'],plan['gid']):
        raise RuntimeError('runtime provisioning requires node004 UID1004/GID1008')
    tool=pathlib.Path(plan['tool_root']); prefix=pathlib.Path(plan['runtime_prefix'])
    if prefix.exists() or tool.exists() or (tool/'provision_intent.json').exists():
        raise FileExistsError('existing runtime/tool prefix or intent forbids provisioning or retry')
    return tool,prefix
def create_argv(plan):
    tool=pathlib.Path(plan['tool_root'])
    return [str(tool/'bin/micromamba'),'--no-rc','--root-prefix',str(tool/'root'),'create',
            '--yes','--copy','--prefix',plan['runtime_prefix'],'--override-channels',
            '--channel','conda-forge','--strict-channel-priority',*plan['specs']]
def isolated_environment(plan):
    tool=pathlib.Path(plan['tool_root']); env=dict(os.environ)
    for name in ('PYTHONHOME','PYTHONPATH','LD_LIBRARY_PATH','CONDA_PREFIX','CONDA_DEFAULT_ENV',
                 'CONDA_SHLVL','CONDA_PYTHON_EXE','CONDA_OVERRIDE_GLIBC','CONDA_OVERRIDE_CUDA',
                 'GPU2_PASSWORD','HPC_PASSWORD'):
        env.pop(name,None)
    env.update(MAMBA_ROOT_PREFIX=str(tool/'root'),CONDA_PKGS_DIRS=str(tool/'root/pkgs'),
               CONDA_ENVS_PATH=str(tool/'root/envs'),XDG_CACHE_HOME=str(tool/'cache'),
               TMPDIR=str(tool/'tmp'),PYTHONNOUSERSITE='1',
               PATH=plan['runtime_prefix']+'/bin:'+str(tool/'bin')+':/usr/bin:/bin')
    return env
def exclusive_json(path,payload):
    with path.open('x') as stream:
        json.dump(payload,stream,sort_keys=True); stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
def log_tail(path):
    with path.open('rb') as stream:
        stream.seek(max(0,path.stat().st_size-1500)); return stream.read().decode('utf-8','replace')
def provision(plan,identity_source):
    created=False; phase='precheck'; tool=pathlib.Path(plan['tool_root']); receipt=tool/'runtime_receipt.json'
    outcome=dict(runtime_prefix=plan['runtime_prefix'],tool_root=plan['tool_root'],node=plan['node'],
                 scientific_computation_performed=False,automatic_retry_forbidden=True)
    try:
        tool,prefix=precheck(plan)
        tool.mkdir(parents=True,exist_ok=False); created=True
        exclusive_json(tool/'provision_intent.json',dict(outcome,state='PROVISIONING_STARTED',
            expected_specs=plan['specs'],created_at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())))
        for relative in ('bin','root/pkgs','root/envs','cache','tmp'):
            (tool/relative).mkdir(parents=True,exist_ok=False)
        phase='micromamba_download'; archive_path=tool/'micromamba-2.9.0-0.tar.bz2'; digest=hashlib.sha256()
        with urllib.request.urlopen(plan['micromamba_url'],timeout=plan['download_timeout_seconds']) as response, archive_path.open('xb') as archive_file:
            while chunk:=response.read(1024*1024):
                archive_file.write(chunk); digest.update(chunk)
        if digest.hexdigest()!=plan['micromamba_sha256']:
            raise RuntimeError('official micromamba artifact digest differs; extraction refused')
        phase='micromamba_extract'
        with tarfile.open(archive_path,'r:bz2') as archive:
            with archive.extractfile(plan['micromamba_member']) as source, (tool/'bin/micromamba').open('xb') as target:
                shutil.copyfileobj(source,target)
        os.chmod(tool/'bin/micromamba',0o755)
        phase='environment_create'; env=isolated_environment(plan)
        with (tool/'create.stdout.log').open('xb') as stdout, (tool/'create.stderr.log').open('xb') as stderr:
            result=subprocess.run(create_argv(plan),env=env,stdout=stdout,stderr=stderr,
                                  timeout=plan['create_timeout_seconds'])
        if result.returncode:
            outcome['create_stderr_tail']=log_tail(tool/'create.stderr.log')
            raise RuntimeError('micromamba create failed: exit_code='+str(result.returncode))
        phase='runtime_identity'
        numpy_record=json.loads((prefix/'conda-meta/numpy-2.4.4-py313hf6604e3_0.json').read_text())
        if numpy_record.get('version')!='2.4.4' or numpy_record.get('build')!='py313hf6604e3_0':
            raise RuntimeError('installed NumPy conda build differs')
        identity=subprocess.run([str(prefix/'bin/python'),'-I','-B','-c',identity_source,str(prefix)],
                                env=env,capture_output=True,text=True,timeout=60)
        if identity.returncode: raise RuntimeError('dedicated runtime import/version verification failed')
        outcome.update(state='RUNTIME_VERIFIED',identity=json.loads(identity.stdout),
                       numpy_conda_build=numpy_record['build'],receipt=str(receipt))
    except Exception as exc:
        outcome.update(state='RUNTIME_PROVISIONING_FAILED' if created else 'BLOCKED',phase=phase,
                       error=str(exc),receipt=str(receipt) if created else None)
    if created: exclusive_json(receipt,outcome)
    return outcome
if __name__=='__main__':
    outcome=provision(json.loads(sys.argv[1]),sys.argv[2])
    print(json.dumps(outcome,sort_keys=True),flush=True)
    raise SystemExit(0 if outcome['state']=='RUNTIME_VERIFIED' else 20)
'''


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provision", action="store_true")
    args = parser.parse_args(argv)
    if not args.provision:
        print(json.dumps(dict(state="PROVISIONING_NOT_STARTED", action="plan", write_performed=False,
            runtime_provisioning_performed=False, scientific_computation_performed=False,
            runtime_status="UNPROVISIONED_UNVERIFIED", retry_policy="never_reuse_existing_tool_or_runtime_prefix",
            plan=PLAN), sort_keys=True))
        return 0
    attempted = False
    try:
        with Session() as session:
            command = direct.python_command(REMOTE_PROVISION, json.dumps(PLAN), RUNTIME_IDENTITY_SOURCE,
                                            environment={"PYTHONDONTWRITEBYTECODE": "1"})
            attempted = True
            reply = session.node(PLAN["node"], command, timeout=CONTROL_TIMEOUT_SECONDS)
            outcome = json.loads(reply.stdout.splitlines()[-1])
            print(json.dumps(outcome, sort_keys=True))
            return 0 if reply.returncode == 0 and outcome["state"] == "RUNTIME_VERIFIED" else 2
    except Exception as exc:
        print(json.dumps(dict(state="UNKNOWN_PROVISIONING_OUTCOME" if attempted else "BLOCKED",
            error=str(exc), automatic_retry_forbidden=attempted, scientific_computation_performed=False), sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
