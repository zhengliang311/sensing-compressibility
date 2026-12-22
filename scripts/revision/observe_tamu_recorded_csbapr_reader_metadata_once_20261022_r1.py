"""One fixed GPU2 software identity for the historically documented cache reader."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provision_stage1_l5_tamu_pandas232_reader_once_20261020_r7 as access

BASE = access.LOCAL / "logs/tamu_recorded_csbapr_reader_metadata_20261022_r1"
CANDIDATE = "/home/erzhu419/miniconda3/envs/csbapr/bin/python"

SOURCE = r'''
import importlib,importlib.metadata,json,os,pathlib,platform,pwd,socket,sys
expected='/home/erzhu419/miniconda3/envs/csbapr/bin/python'
if pwd.getpwuid(os.getuid()).pw_name!='erzhu419':raise RuntimeError('documented GPU2 reader account differs')
if pathlib.Path(sys.executable).resolve()!=pathlib.Path(expected).resolve():raise RuntimeError('documented csbapr interpreter differs')
packages={}
for name in ('pandas','numpy','scipy'):
    try:
        module=importlib.import_module(name)
        distribution=importlib.metadata.distribution(name)
        packages[name]=dict(native_import_success=True,version=module.__version__,file=module.__file__,
            installed_distribution_version=distribution.version,requires_python=distribution.metadata.get('Requires-Python'),
            requires_dist=distribution.requires or [])
    except Exception as exc:
        packages[name]=dict(native_import_success=False,error_type=type(exc).__name__,error=str(exc)[:512])
prefix=pathlib.Path('/home/erzhu419/miniconda3/envs/csbapr')
metadata_dir=prefix/'conda-meta';conda_records={}
for name in ('python','pandas','numpy','scipy'):
    rows=[]
    if metadata_dir.is_dir():
        for path in sorted(metadata_dir.glob(name+'-*.json')):
            if path.stat().st_size>262144:raise RuntimeError('fixed conda package metadata oversized')
            value=json.loads(path.read_text())
            if value.get('name')==name:
                rows.append(dict(metadata_file=path.name,**{key:value.get(key) for key in
                    ('name','version','build','build_number','subdir','depends','constrains','fn')}))
    conda_records[name]=rows
report=dict(state='RECORDED_CSBAPR_READER_SOFTWARE_METADATA_ONLY',gateway_host=socket.gethostname().split('.')[0],
    gateway_user=pwd.getpwuid(os.getuid()).pw_name,uid=os.getuid(),gid=os.getgid(),
    interpreter=sys.executable,python=sys.version.split()[0],python_prefix=sys.prefix,
    platform=dict(system=platform.system(),machine=platform.machine(),libc=platform.libc_ver()),
    packages=packages,conda_meta_present=metadata_dir.is_dir(),conda_records=conda_records,
    historically_documented_reader_not_producer_proof=True,full_cache_read=False,
    scientific_execution=False,environment_modified=False,network_download=False,
    numerical_runtime_upgrade=False,stage2_environment_borrowed=False)
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>65536:raise RuntimeError('fixed candidate software metadata exceeds64KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def observe(session_factory=None):
    save("intent", dict(state="CONSUMED_BEFORE_FIXED_CANDIDATE_METADATA_SESSION", selected_gateway_required="GPU2",
        candidate=CANDIDATE, historical_record="docs/stage2_fullscale_execution_log.md:44-50",
        metadata_only=True, cache_body_read=False, download=False, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    factory = session_factory or (lambda: access.shared.KeyObservationSession(keys))
    with factory() as session:
        if session.selected_gateway != "GPU2":
            raise RuntimeError("documented candidate is on GPU2; no request through another gateway")
        reply = access.gateway_call(session, access.python_command(SOURCE, python=CANDIDATE))
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
            stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError("candidate metadata capture incomplete; no later request/replay")
        report = json.loads(reply.stdout)
        if (report.get("state"), report.get("gateway_user"), report.get("full_cache_read"),
                report.get("scientific_execution"), report.get("environment_modified")) != (
                "RECORDED_CSBAPR_READER_SOFTWARE_METADATA_ONLY", "erzhu419", False, False, False):
            raise RuntimeError("documented candidate metadata identity/scope differs")
    save("report", report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--observe"] or Path.cwd().resolve() != access.LOCAL.resolve():
            raise RuntimeError("canonical cwd and explicit software observation required")
        report = observe()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_FIXED_CANDIDATE_METADATA_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
