"""Once-only ABI and installed dependency metadata for a proposed reader target."""
import base64
import datetime
import json
import os
from pathlib import Path
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1_l5_tamu_pandas233_reader_prerequisites_20261020_r5"
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
TARGET = ROOT + "/software_readers/stage1_l5_tamu_pandas233_20261020_r5"
NODES = tuple(f"node{i:03d}" for i in range(1, 7))

SOURCE = r'''
import importlib.metadata as metadata
import json,os,pathlib,platform,socket,sys,sysconfig
node,python,target=sys.argv[1:4]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('reader prerequisite node/account differs')
if pathlib.Path(sys.executable).resolve()!=pathlib.Path(python).resolve():raise RuntimeError('original scientific Python differs')
packages=[]
for distribution,relative in [('numpy','numpy/__init__.py'),('scipy','scipy/__init__.py'),('pandas','pandas/__init__.py'),('python-dateutil','dateutil/__init__.py'),('pytz','pytz/__init__.py'),('tzdata','tzdata/__init__.py'),('six','six.py')]:
    try:
        installed=metadata.distribution(distribution)
    except metadata.PackageNotFoundError:
        packages.append(dict(distribution=distribution,installed=False));continue
    path=installed.locate_file(relative)
    packages.append(dict(distribution=distribution,installed=True,version=installed.version,
        distribution_root=str(installed.locate_file('')),package_file=str(path),package_file_exists=path.is_file(),
        requires_python=installed.metadata.get('Requires-Python'),requires_dist=installed.requires or []))
report=dict(state='TAMU_PANDAS_READER_ABI_AND_DEPENDENCY_METADATA_ONLY',node=node,uid=1004,gid=1008,
    python_version=sys.version.split()[0],python_executable=sys.executable,python_realpath=str(pathlib.Path(sys.executable).resolve()),
    soabi=sysconfig.get_config_var('SOABI'),machine=platform.machine(),libc=list(platform.libc_ver()),
    packages=packages,proposed_reader_target=target,proposed_reader_target_exists=pathlib.Path(target).exists(),
    cache_or_array_read=False,package_bodies_imported=False,package_installation=False,download=False,
    original_environment_changed=False,new_hashes_computed=False,scientific_execution=False,capacity_reserved=False)
body=json.dumps(report,sort_keys=True)
if len(body.encode())>32768:raise RuntimeError('reader prerequisite metadata exceeds32KiB')
print(body)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def command(node):
    encoded = base64.b64encode(SOURCE.encode()).decode("ascii")
    driver = "import base64;exec(compile(base64.b64decode(" + repr(encoded) + "),'<reader-prerequisite-metadata>','exec'))"
    return shlex.join(["env", "PYTHONDONTWRITEBYTECODE=1", PYTHON, "-B", "-c", driver, node, PYTHON, TARGET])


def observe():
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", nodes=list(NODES), python=PYTHON,
        gateway_order="existing_pinned_observation_session_unchanged", proposed_reader_target=TARGET, target_presence_only=True,
        scope="fixed_ABI_and_seven_distribution_metadata_only", cache_or_array_read=False,
        download=False, package_installation=False, scientific_execution=False,
        created_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
    observations = []
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with KeyObservationSession(keys) as session:
        for node in NODES:
            reply = session.node(node, command(node), timeout=35)
            save(node + "_result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
                raise RuntimeError("metadata request incomplete; no later request/reconnection/replay")
            value = json.loads(reply.stdout)
            if (value.get("state"), value.get("node"), value.get("uid"), value.get("gid"), value.get("proposed_reader_target")) != (
                    "TAMU_PANDAS_READER_ABI_AND_DEPENDENCY_METADATA_ONLY", node, 1004, 1008, TARGET):
                raise RuntimeError("fixed reader prerequisite identity differs")
            if any(value.get(key) is not False for key in ("cache_or_array_read", "package_bodies_imported", "package_installation",
                    "download", "original_environment_changed", "new_hashes_computed", "scientific_execution", "capacity_reserved")):
                raise RuntimeError("reader prerequisite exceeded metadata-only scope")
            observations.append(value)
        gateway = session.selected_gateway
    report = dict(state="SIX_NODE_READER_PREREQUISITE_METADATA_CAPTURED_NOT_INSTALLATION_AUTHORITY", selected_gateway=gateway,
        observations=observations, download=False, package_installation=False, original_environment_changed=False,
        scientific_execution=False, producer_pandas_version="UNOBSERVED")
    save("report", report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--execute"] or Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd and explicit execute required")
        report = observe(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_READER_METADATA_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for key in PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)
    save("disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
