"""Install and verify only the dedicated frozen selector software on node004."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import sys
import tarfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hpc_compute_guard
import stage2_pems_l1_selector_offline_runtime_contract_20261002 as pure

PHASE_ID = "scomp-selector-offline-install-20261006-r1"
SOURCE_DIRECTORY = "install-source-20261006-r1"
MANIFEST_NAME = "execution_manifest.json"
BOOTSTRAP_NAME = "micromamba-2.9.0-0.tar.bz2"
BOOTSTRAP_BYTES = 6988090
# The original plan's exact value, not a newly generated archive identity.
BOOTSTRAP_SHA256 = "8761c382127e6363bd9e0a2451aa3ef90d071a79133f736e2f759a3bf13040dd"
MIN_FREE_BYTES = 2 * 1024**3
INSTALL_SECONDS = 1200
IDENTITY_SECONDS = 60
NEW_PATHS = ("bin", "root", "cache", "tmp", "runtime_install_intent.json",
             "runtime_install_receipt.json", "runtime_install_inventory.json",
             "install.stdout.log", "install.stderr.log", "runtime_identity.json", "runtime_identity.stderr.log")

RUNTIME_IDENTITY_SOURCE = r'''
import json,pathlib,sys,sysconfig,numpy
prefix=pathlib.Path(sys.argv[1]).resolve()
if sys.version.split()[0]!='3.13.15' or numpy.__version__!='2.4.4':
    raise SystemExit('fixed Python/NumPy versions differ')
soabi=sysconfig.get_config_var('SOABI') or ''
if 't' in sys.abiflags or sysconfig.get_config_var('Py_GIL_DISABLED') or not soabi.startswith('cpython-313-'):
    raise SystemExit('runtime is not the conventional cp313 ABI')
if not pathlib.Path(sys.executable).resolve().is_relative_to(prefix) or not pathlib.Path(numpy.__file__).resolve().is_relative_to(prefix):
    raise SystemExit('runtime modules do not come from the dedicated prefix')
print(json.dumps(dict(python_version=sys.version.split()[0],numpy_version=numpy.__version__,
    python_executable=sys.executable,numpy_file=numpy.__file__,abi_flags=sys.abiflags,soabi=soabi,
    conventional_cpython_abi=True),sort_keys=True))
'''


def read_small(path):
    if not 0 < path.stat().st_size <= 65536:
        raise ValueError("software control metadata is missing or larger than 64KiB: " + str(path))
    return path.read_bytes()


def validate_manifest(manifest):
    if (manifest.get("phase_id") != PHASE_ID or manifest.get("tool_root") != pure.HPC_TOOL
            or manifest.get("runtime_prefix") != pure.HPC_PREFIX or manifest.get("node") != "node004"
            or (manifest.get("uid"), manifest.get("gid")) != (1004, 1008)
            or manifest.get("allocation") != dict(cpus=2, memory_gib=4, walltime_minutes=30)
            or manifest.get("registry_append_disclosed") is not True):
        raise ValueError("dedicated software installation contract differs")
    packages = pure.validate_closure(manifest["packages"], manifest["target"])
    if len(packages) != 31 or next(item for item in packages if item["name"] == "python")["version"] != "3.13.15":
        raise ValueError("the fixed complete Python3.13.15 31-package closure is required")
    inventory = manifest["transfer_inventory"]
    expected_archives = [dict(item, archive_relative_path="archives/" + item["filename"]) for item in packages]
    if (inventory.get("state") != "HPC_FROZEN_ARCHIVES_READY" or inventory.get("archives") != expected_archives
            or inventory.get("software_transferred") is not True or inventory.get("inventory_published_last") is not True
            or inventory.get("runtime_verified") is not False or inventory.get("hpc_runtime_installed") is not False
            or inventory.get("scientific_computation_performed") is not False
            or inventory.get("target") != manifest["target"] or inventory.get("tool_root") != pure.HPC_TOOL
            or inventory.get("archive_directory") != pure.HPC_TOOL + "/archives"
            or inventory.get("runtime_prefix") != pure.HPC_PREFIX or inventory.get("package_count") != 31
            or inventory.get("bootstrap") != dict(filename=BOOTSTRAP_NAME,archive_size=BOOTSTRAP_BYTES,sha256=BOOTSTRAP_SHA256)):
        raise ValueError("actual terminal software transfer inventory differs")
    verified = {item["filename"]: {key:item[key] for key in ("archive_size","sha256")} for item in packages}
    expected_explicit = pure.local_explicit(packages, manifest["target"], pure.HPC_TOOL + "/archives", verified)
    if manifest["local_explicit"] != expected_explicit:
        raise ValueError("offline installation must use only the frozen file URLs")
    return packages


def verify_input_metadata(manifest):
    tool = Path(manifest["tool_root"])
    for name, binding in manifest["input_bindings"].items():
        body = read_small(tool / name)
        if len(body) != binding["size"] or hashlib.sha256(body).hexdigest() != binding["sha256"]:
            raise ValueError("transferred software metadata differs: " + name)
    if json.loads(read_small(tool / "transfer_inventory.json")) != manifest["transfer_inventory"]:
        raise ValueError("actual terminal transfer inventory differs from the execution input")
    if read_small(tool / "local_explicit.txt").decode("utf-8") != manifest["local_explicit"]:
        raise ValueError("actual local-file explicit input differs")


def target_identity(manifest):
    identity = dict(node=socket.gethostname().split(".",1)[0], uid=os.getuid(), gid=os.getgid(),
                    system=platform.system(), machine=platform.machine(),
                    linux_release=platform.release(), libc=list(platform.libc_ver()))
    if (identity["node"] != "node004" or (identity["uid"],identity["gid"]) != (1004,1008)
            or identity["system"] != "Linux" or identity["machine"] != "x86_64"
            or identity["libc"] != ["glibc","2.17"]
            or identity["linux_release"] != manifest["target"]["linux_release"]):
        raise ValueError("actual node004/kernel/glibc software target differs")
    return identity


def archives(manifest):
    return [dict(relative=BOOTSTRAP_NAME,archive_size=BOOTSTRAP_BYTES,sha256=BOOTSTRAP_SHA256)] + [
        dict(relative="archives/"+item["filename"],archive_size=item["archive_size"],sha256=item["sha256"])
        for item in manifest["packages"]]


def readonly_check(manifest, installed_source=False):
    validate_manifest(manifest)
    identity = target_identity(manifest)
    verify_input_metadata(manifest)
    tool, prefix = Path(manifest["tool_root"]), Path(manifest["runtime_prefix"])
    occupied = [str(tool/name) for name in NEW_PATHS if (tool/name).exists()]
    if prefix.exists(): occupied.append(str(prefix))
    source = tool/SOURCE_DIRECTORY
    if source.exists() and not installed_source: occupied.append(str(source))
    if installed_source:
        for name, digest in manifest["source_files"].items():
            if hashlib.sha256((source/name).read_bytes()).hexdigest() != digest:
                raise ValueError("installed software execution source differs: " + name)
    for item in archives(manifest):
        if (tool/item["relative"]).stat().st_size != item["archive_size"]:
            raise ValueError("transferred software archive is missing or resized: " + item["relative"])
    mem = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
               if line.startswith("MemAvailable:"))
    load = float(Path("/proc/loadavg").read_text().split()[0])
    free = min(shutil.disk_usage(tool).free,shutil.disk_usage(prefix.parent).free)
    if occupied or mem < 4*1024**2 or load > 2 or free < MIN_FREE_BYTES:
        raise ValueError("software installation paths or live resource admission unavailable")
    return dict(state="READ_ONLY_INSTALL_READY",identity=identity,mem_available_kib=mem,load_1m=load,
                free_bytes=free,archive_count=32,write_performed=False,scientific_computation_performed=False)


def exclusive_json(path, payload):
    with path.open("x",encoding="utf-8") as stream:
        json.dump(payload,stream,sort_keys=True,allow_nan=False); stream.write("\n")
        stream.flush(); os.fsync(stream.fileno())


def install_argv(manifest):
    tool, prefix = manifest["tool_root"], manifest["runtime_prefix"]
    return [tool+"/bin/micromamba","--no-rc","--root-prefix",tool+"/root","create","--yes",
            "--offline","--copy","--prefix",prefix,"--platform","linux-64","--file",tool+"/local_explicit.txt"]


def verify_archive_bytes(manifest):
    for item in archives(manifest):
        path = Path(manifest["tool_root"])/item["relative"]
        if path.stat().st_size != item["archive_size"]: raise ValueError("software archive size differs")
        digest=hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda:stream.read(1024*1024),b""): digest.update(chunk)
        if digest.hexdigest() != item["sha256"]: raise ValueError("software archive SHA256 differs: "+item["relative"])


def install_runtime(manifest, manifest_sha256):
    tool, prefix = Path(manifest["tool_root"]), Path(manifest["runtime_prefix"])
    outcome=dict(phase_id=PHASE_ID,tool_root=str(tool),runtime_prefix=str(prefix),
        execution_manifest_sha256=manifest_sha256,slurm_job_id=os.environ["SLURM_JOB_ID"],
        registry_append_disclosed=True,automatic_retry_forbidden=True,scientific_computation_performed=False)
    created, phase = False, "exclusive_install_intent"
    try:
        exclusive_json(tool/"runtime_install_intent.json",dict(outcome,state="SOFTWARE_INSTALL_STARTED"))
        created=True
        phase="frozen_archive_verification"; verify_archive_bytes(manifest)
        for name in ("bin","root","cache","tmp"):
            (tool/name).mkdir(exist_ok=False)
        phase="bootstrap_extraction"
        with tarfile.open(tool/BOOTSTRAP_NAME,"r:bz2") as archive:
            with archive.extractfile("bin/micromamba") as source,(tool/"bin/micromamba").open("xb") as destination:
                shutil.copyfileobj(source,destination,1024*1024)
        (tool/"bin/micromamba").chmod(0o755)
        environment=pure._environment(os.environ,str(tool),str(prefix))
        environment.update(OMP_NUM_THREADS="2",OPENBLAS_NUM_THREADS="2",MKL_NUM_THREADS="2")
        phase="offline_installation"
        with (tool/"install.stdout.log").open("xb") as stdout,(tool/"install.stderr.log").open("xb") as stderr:
            result=subprocess.run(install_argv(manifest),env=environment,cwd=tool,stdin=subprocess.DEVNULL,
                                  stdout=stdout,stderr=stderr,timeout=INSTALL_SECONDS)
        if result.returncode: raise RuntimeError("offline software installation failed; logs retained")
        phase="installed_complete_closure_identity"
        records=[]
        for path in (prefix/"conda-meta").glob("*.json"):
            record=json.loads(path.read_text(encoding="utf-8"))
            records.append({key:record[key] for key in ("name","version","build","subdir")})
        pure.installed_identity_matches(manifest["packages"],manifest["target"],records)
        phase="dedicated_runtime_identity"
        with (tool/"runtime_identity.json").open("xb") as stdout,(tool/"runtime_identity.stderr.log").open("xb") as stderr:
            result=subprocess.run([str(prefix/"bin/python"),"-I","-B","-c",RUNTIME_IDENTITY_SOURCE,str(prefix)],
                env=environment,cwd=tool,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,timeout=IDENTITY_SECONDS)
        if result.returncode: raise RuntimeError("dedicated Python/NumPy/ABI identity failed; logs retained")
        identity=json.loads(read_small(tool/"runtime_identity.json"))
        if (identity["python_version"]!="3.13.15" or identity["numpy_version"]!="2.4.4"
                or identity["conventional_cpython_abi"] is not True):
            raise ValueError("dedicated runtime identity differs")
        outcome.update(state="SOFTWARE_RUNTIME_VERIFIED",runtime_verified=True,hpc_runtime_installed=True,
            identity=identity,installed_packages=records,package_count=31,numpy_conda_build="py313hf6604e3_0")
        exclusive_json(tool/"runtime_install_receipt.json",outcome)
        exclusive_json(tool/"runtime_install_inventory.json",dict(outcome,inventory_published_last=True))
        return outcome
    except Exception as exc:
        outcome.update(state="SOFTWARE_INSTALL_FAILED" if created else "BLOCKED",phase=phase,error=str(exc),runtime_verified=False)
        if created and not (tool/"runtime_install_receipt.json").exists():
            exclusive_json(tool/"runtime_install_receipt.json",outcome)
        return outcome


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-manifest-sha256",required=True)
    args=parser.parse_args(argv)
    node=hpc_compute_guard.assert_slurm_compute_context()
    if node not in {f"node{i:03d}" for i in range(1,7)} or node!="node004" or (os.getuid(),os.getgid())!=(1004,1008):
        raise ValueError("software worker requires node004 UID1004/GID1008")
    if os.environ.get("SLURM_JOB_PARTITION")!="cpu" or os.environ.get("SLURM_CPUS_PER_TASK")!="2":
        raise ValueError("software-only CPU allocation differs")
    path=Path(pure.HPC_TOOL)/SOURCE_DIRECTORY/MANIFEST_NAME
    body=read_small(path)
    if hashlib.sha256(body).hexdigest()!=args.expected_manifest_sha256:
        raise ValueError("software execution manifest differs from submit intent")
    manifest=json.loads(body)
    readonly_check(manifest,installed_source=True)
    result=install_runtime(manifest,args.expected_manifest_sha256)
    print(json.dumps(result,sort_keys=True),flush=True)
    return 0 if result["state"]=="SOFTWARE_RUNTIME_VERIFIED" else 20


if __name__=="__main__":
    raise SystemExit(main())
