"""Observe by default; --prepare bootstraps GPU2 and resolves software once only."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as pinned_transport
import stage2_pems_l1_selector_offline_runtime_contract_20261002 as contract

LOCAL_ROOT = Path(__file__).resolve().parents[2]
PLAN_REL = "configs/stage2_pems_l1_selector_offline_runtime_plan_20261001.json"
MICROMAMBA_URL = "https://api.anaconda.org/download/conda-forge/micromamba/2.9.0/linux-64/micromamba-2.9.0-0.tar.bz2"
MICROMAMBA_SHA256 = "8761c382127e6363bd9e0a2451aa3ef90d071a79133f736e2f759a3bf13040dd"
Session = pinned_transport.Session

FACTS_SOURCE = r'''
import json, os, pathlib, platform, pwd, socket, sys
request=json.loads(sys.argv[1]); account=pwd.getpwuid(os.getuid())
home=str(pathlib.Path.home()); root=home+'/'+request['relative'] if 'relative' in request else None
paths=[root,root+'/resolve-prefix',root+'/download-prefix'] if root else request['paths']
print(json.dumps(dict(host=socket.gethostname().split('.',1)[0],user=account.pw_name,
    uid=os.getuid(),gid=os.getgid(),home=home,account_home=account.pw_dir,
    system=platform.system(),machine=platform.machine(),linux_release=platform.release(),
    libc=os.confstr('CS_GNU_LIBC_VERSION'),occupied=[p for p in paths if pathlib.Path(p).exists()]),sort_keys=True))
'''


def target_and_commands(plan, gpu2, hpc):
    if (gpu2["host"] != plan["gpu2"]["hostname"] or gpu2["user"] != pinned_transport.GATEWAY[2]
            or gpu2["uid"] <= 0 or gpu2["home"] != gpu2["account_home"]
            or gpu2["system"] != "Linux" or gpu2["machine"] != "x86_64"):
        raise ValueError("GPU2 authenticated host/home/UID identity differs")
    if (hpc["host"] != "node004" or (hpc["uid"], hpc["gid"]) != (1004, 1008)
            or hpc["system"] != "Linux" or hpc["machine"] != "x86_64" or hpc["libc"] != "glibc 2.17"):
        raise ValueError("observed node004 CPU/glibc identity differs")
    if gpu2["occupied"] or hpc["occupied"]:
        raise FileExistsError("existing software paths or ambiguous prior attempt forbid preparation/retry")
    bootstrap = plan["software_contract"]["micromamba"]
    if bootstrap != dict(version="2.9.0", url=MICROMAMBA_URL, sha256=MICROMAMBA_SHA256, member="bin/micromamba"):
        raise ValueError("pinned micromamba bootstrap differs")
    target = dict(platform="linux-64", glibc="2.17", archspec="x86_64", linux_release=hpc["linux_release"], cuda=None)
    return target, contract.command_bundle(plan, gpu2["home"], hpc["linux_release"], {})


def validate_native_target(info, target, tool):
    expected = {"__glibc": "2.17=0", "__linux": target["linux_release"] + "=0",
                "__archspec": "1=x86_64", "__unix": "0=0"}
    virtual = dict(value.split("=", 1) for value in info.get("virtual packages", []))
    if (info.get("micromamba version") != "2.9.0" or info.get("platform") != "linux-64"
            or any(virtual.get(name) != value for name, value in expected.items())
            or "__cuda" in virtual or info.get("package cache") != [tool + "/root/pkgs"]):
        raise ValueError("native micromamba virtual target/cache differs from observed node004")


REMOTE_PREPARE = r'''
import hashlib, json, os, pathlib, platform, pwd, shutil, socket, subprocess, sys, tarfile, time, urllib.request
plan,gpu,target,bundle=json.loads(sys.argv[1]); tool=pathlib.Path(bundle['gpu2_tool_root'])
pure={}; exec(compile(sys.argv[2],'<offline-contract>','exec'),pure)
target_check={}; exec(compile(sys.argv[3],'<native-target-check>','exec'),target_check)
def exclusive_json(path,payload):
    with path.open('x') as stream:
        json.dump(payload,stream,sort_keys=True); stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
def run_json(argv,env,name,timeout):
    stdout=tool/(name+'.json'); stderr=tool/(name+'.stderr.log')
    with stdout.open('xb') as out,stderr.open('xb') as err:
        result=subprocess.run(argv,env=env,stdout=out,stderr=err,timeout=timeout)
    if result.returncode: raise RuntimeError(name+' failed; exit='+str(result.returncode)+'; logs retained on GPU2')
    return json.loads(stdout.read_text())
created=False; phase='precheck'
receipt=dict(state='BLOCKED',tool_root=str(tool),automatic_retry_forbidden=True,
    dependency_archives_downloaded=False,software_transferred=False,hpc_runtime_installed=False,
    scientific_computation_performed=False,runtime_verified=False)
try:
    account=pwd.getpwuid(os.getuid())
    current=dict(host=socket.gethostname().split('.',1)[0],user=account.pw_name,uid=os.getuid(),gid=os.getgid(),
        home=str(pathlib.Path.home()),account_home=account.pw_dir,system=platform.system(),machine=platform.machine())
    if any(current[key]!=gpu[key] for key in current): raise RuntimeError('GPU2 identity changed after observation')
    if any(path.exists() for path in (tool,tool/'resolve-prefix',tool/'download-prefix')):
        raise FileExistsError('existing GPU2 preparation path/intent forbids retry')
    tool.mkdir(parents=True,exist_ok=False); created=True
    exclusive_json(tool/'prepare_intent.json',dict(receipt,state='PREPARATION_STARTED',gpu2_identity=current,
        observed_target=target,created_at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())))
    for relative in ('bin','root/pkgs','root/envs','cache','tmp'):
        (tool/relative).mkdir(parents=True,exist_ok=False)
    phase='bootstrap_download'; archive=tool/'micromamba-2.9.0-0.tar.bz2'; digest=hashlib.sha256()
    with urllib.request.urlopen(plan['software_contract']['micromamba']['url'],timeout=60) as response,archive.open('xb') as out:
        while True:
            chunk=response.read(1024*1024)
            if not chunk: break
            out.write(chunk); digest.update(chunk)
    if digest.hexdigest()!=plan['software_contract']['micromamba']['sha256']:
        raise RuntimeError('micromamba digest differs; extraction refused')
    with tarfile.open(archive,'r:bz2') as package:
        with package.extractfile('bin/micromamba') as source,(tool/'bin/micromamba').open('xb') as out:
            shutil.copyfileobj(source,out)
    os.chmod(tool/'bin/micromamba',0o755)
    env=pure['_environment'](os.environ,str(tool),None,target)
    env['MAMBA_PLATFORM']='linux-64'
    phase='native_target'
    info_argv=[str(tool/'bin/micromamba'),'--no-rc','--root-prefix',str(tool/'root'),'info','--json']
    info=run_json(info_argv,env,'native_target',60)
    target_check['validate_native_target'](info,target,str(tool))
    phase='native_resolution'
    solution=run_json(bundle['resolve_argv'],env,'native_resolution',1200)
    records=pure['native_link_records'](solution,target)
    exclusive_json(tool/'closure.json',dict(target=target,packages=records))
    with (tool/'source_explicit.txt').open('x') as out:
        out.write(pure['source_explicit'](records,target)); out.flush(); os.fsync(out.fileno())
    safe_environment={key:env[key] for key in ('CONDA_OVERRIDE_GLIBC','CONDA_OVERRIDE_LINUX','CONDA_OVERRIDE_ARCHSPEC',
        'CONDA_OVERRIDE_CUDA','MAMBA_PLATFORM','MAMBA_ROOT_PREFIX','CONDA_PKGS_DIRS','TMPDIR','PATH')}
    receipt.update(state='TARGET_BOUND_NATIVE_CLOSURE_PREPARED',package_count=len(records),
        observed_target=target,native_target=info,resolve_argv=bundle['resolve_argv'],solver_environment=safe_environment,
        native_solver_target_bound=True,native_resolution_success=True,closure=str(tool/'closure.json'))
except Exception as exc:
    receipt.update(state='GPU2_PREPARATION_FAILED' if created else 'BLOCKED',phase=phase,error=str(exc))
if created:
    exclusive_json(tool/'prepare_receipt.json',receipt)
receipt['receipt']=str(tool/'prepare_receipt.json') if created else None
print(json.dumps(receipt,sort_keys=True),flush=True)
raise SystemExit(0 if receipt['state']=='TARGET_BOUND_NATIVE_CLOSURE_PREPARED' else 20)
'''


def gpu_command(source, *args):
    return shlex.join(["python3", "-B", "-c", source, *args])


def gateway_request(session, command, timeout):
    stdin, stdout, stderr = session.gateway.exec_command(command, timeout=timeout)
    stdin.close()
    return pinned_transport.Result(pinned_transport.channel_text(stdout.read(), "GPU2 stdout"),
        pinned_transport.channel_text(stderr.read(), "GPU2 stderr"), stdout.channel.recv_exit_status())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args(argv)
    attempted = False
    try:
        plan = json.loads((LOCAL_ROOT / PLAN_REL).read_text(encoding="utf-8"))
        with Session() as session:
            gpu_request = dict(relative=plan["gpu2"]["tool_root_relative_to_authenticated_home"])
            gpu = json.loads(gateway_request(session, gpu_command(FACTS_SOURCE, json.dumps(gpu_request)), 60).require("GPU2 observation").stdout)
            paths = [plan["hpc"]["tool_root"], plan["hpc"]["archive_directory"], plan["hpc"]["runtime_prefix"]]
            hpc = json.loads(session.node("node004", pinned_transport.python_command(FACTS_SOURCE, json.dumps(dict(paths=paths)),
                environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=60).require("node004 OS/path observation").stdout)
            target, bundle = target_and_commands(plan, gpu, hpc)
            if not args.prepare:
                print(json.dumps(dict(state="READ_ONLY_OBSERVATION_OK",gpu2=gpu,node004=hpc,target=target,
                    write_performed=False,package_resolution_performed=False,scientific_computation_performed=False),sort_keys=True))
                return 0
            pure_source = (LOCAL_ROOT / "scripts/revision/stage2_pems_l1_selector_offline_runtime_contract_20261002.py").read_text(encoding="utf-8")
            import inspect
            check_source = inspect.getsource(validate_native_target)
            command = gpu_command(REMOTE_PREPARE, json.dumps([plan,gpu,target,bundle]), pure_source, check_source)
            attempted = True
            reply = gateway_request(session, command, 1500)
            receipt = json.loads(reply.stdout.splitlines()[-1])
            print(json.dumps(receipt,sort_keys=True))
            return 0 if reply.returncode == 0 and receipt["state"] == "TARGET_BOUND_NATIVE_CLOSURE_PREPARED" else 2
    except Exception as exc:
        print(json.dumps(dict(state="UNKNOWN_PREPARATION_OUTCOME" if attempted else "BLOCKED",error=str(exc),
            automatic_retry_forbidden=attempted or isinstance(exc,FileExistsError),scientific_computation_performed=False),sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
