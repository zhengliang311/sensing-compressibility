"""One new narrow native identity, without package manifests or cache bodies."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provision_stage1_l5_tamu_pandas232_reader_once_20261020_r7 as access

BASE = access.LOCAL / "logs/tamu_recorded_csbapr_native_identity_20261022_r2"
CANDIDATE = "/home/erzhu419/miniconda3/envs/csbapr/bin/python"

SOURCE = r'''
import importlib,json,os,pathlib,platform,pwd,socket,sys,sysconfig
candidate='/home/erzhu419/miniconda3/envs/csbapr/bin/python'
if pwd.getpwuid(os.getuid()).pw_name!='erzhu419':raise RuntimeError('fixed GPU2 candidate account differs')
if pathlib.Path(sys.executable).resolve()!=pathlib.Path(candidate).resolve():raise RuntimeError('fixed documented candidate interpreter differs')
packages={}
for name in ('pandas','numpy','scipy'):
    try:
        module=importlib.import_module(name)
        packages[name]=dict(native_import_success=True,version=module.__version__,file=module.__file__)
    except Exception as exc:
        packages[name]=dict(native_import_success=False,error_type=type(exc).__name__,error=str(exc)[:512])
complete=all(item['native_import_success'] for item in packages.values())
report=dict(state='RECORDED_CSBAPR_NATIVE_IDENTITY_ONLY',candidate=candidate,
    gateway_host=socket.gethostname().split('.')[0],gateway_user=pwd.getpwuid(os.getuid()).pw_name,
    uid=os.getuid(),gid=os.getgid(),python=sys.version.split()[0],interpreter=sys.executable,python_prefix=sys.prefix,
    SOABI=sysconfig.get_config_var('SOABI'),MULTIARCH=sysconfig.get_config_var('MULTIARCH'),
    platform=dict(system=platform.system(),machine=platform.machine(),libc=platform.libc_ver()),
    packages=packages,native_imports_complete=complete,package_manifest_read=False,
    historically_documented_reader_not_producer_proof=True,full_cache_read=False,
    scientific_execution=False,environment_modified=False,network_download=False,
    numerical_runtime_upgrade=False,stage2_environment_borrowed=False)
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>65536:raise RuntimeError('native candidate identity exceeds unchanged64KiB output bound')
print(encoded)
raise SystemExit(0 if complete else 2)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def observe(session_factory=None):
    save("intent", dict(state="CONSUMED_BEFORE_NEW_NARROW_NATIVE_IDENTITY_SESSION", fixed_gateway="GPU2",
        candidate=CANDIDATE, predecessor="logs/tamu_recorded_csbapr_reader_metadata_20261022_r1.disposition.json",
        old_failed_scope_replayed=False, package_manifest_read=False, cache_body_read=False,
        download=False, environment_modified=False, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    factory = session_factory or (lambda: access.shared.KeyObservationSession(keys))
    with factory() as session:
        if session.selected_gateway != "GPU2":
            raise RuntimeError("documented candidate is on GPU2; no request through another gateway")
        reply = access.gateway_call(session, access.python_command(SOURCE, python=CANDIDATE))
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
            stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError("native candidate identity incomplete; no later request/replay")
        report = json.loads(reply.stdout)
        if (report.get("state"), report.get("candidate"), report.get("gateway_user"),
                report.get("native_imports_complete"), report.get("package_manifest_read"),
                report.get("full_cache_read"), report.get("scientific_execution"), report.get("environment_modified")) != (
                "RECORDED_CSBAPR_NATIVE_IDENTITY_ONLY", CANDIDATE, "erzhu419", True, False, False, False, False):
            raise RuntimeError("new narrow native candidate identity or scope differs")
    save("report", report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--observe"] or Path.cwd().resolve() != access.LOCAL.resolve():
            raise RuntimeError("canonical cwd and explicit new native identity observation required")
        report = observe()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_NEW_NATIVE_IDENTITY_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
