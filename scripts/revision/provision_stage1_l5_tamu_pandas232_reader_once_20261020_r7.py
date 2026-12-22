"""One offline pandas reader; archive relay uses RAM, never local disk."""
import argparse
import base64
import inspect
import json
import os
from pathlib import Path
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_tamu_load_fixed_basis_held_once_20261020 as shared

LOCAL, ROOT, PYTHON, NODES = shared.LOCAL, shared.ROOT, shared.PYTHON, shared.NODES
NAME = "stage1_l5_tamu_pandas232_reader_20261020_r7"
BASE = LOCAL / ("logs/" + NAME + ".provision")
TOOL = ROOT + "/software_readers/" + NAME
TARGET = TOOL + "/site"
WHEEL = "pandas-2.3.2-cp310-cp310-manylinux_2_17_x86_64.manylinux2014_x86_64.whl"
ARCHIVE = TOOL + "/archives/" + WHEEL
ABI_RECORD = LOCAL / "logs/stage1_l5_tamu_pandas233_reader_prerequisites_20261020_r5.report.json"


def official_wheel(release):
    if (release.get("info", {}).get("name"), release.get("info", {}).get("version")) != ("pandas", "2.3.2"):
        raise ValueError("official release identity differs")
    rows = [row for row in release.get("urls", []) if row.get("filename") == WHEEL]
    if len(rows) != 1:
        raise ValueError("one matching cp310 manylinux2014 wheel required")
    row = rows[0]
    if row.get("packagetype") != "bdist_wheel" or row.get("yanked") or not row.get("url", "").startswith("https://files.pythonhosted.org/") or not 0 < row.get("size", 0) < 33554432:
        raise ValueError("official wheel filename/URL/size differs")
    return dict(filename=row["filename"], url=row["url"], bytes=row["size"], requires_python=row.get("requires_python"))


def wheel_requirements(metadata_text, wheel_text, versions, environment):
    from email.parser import Parser
    from pip._vendor.packaging.requirements import Requirement
    from pip._vendor.packaging.specifiers import SpecifierSet
    metadata, wheel = Parser().parsestr(metadata_text), Parser().parsestr(wheel_text)
    if (metadata["Name"], metadata["Version"]) != ("pandas", "2.3.2"):
        raise ValueError("actual wheel METADATA name/version differs")
    if not {"cp310-cp310-manylinux_2_17_x86_64", "cp310-cp310-manylinux2014_x86_64"}.issubset(set(wheel.get_all("Tag", []))):
        raise ValueError("actual wheel tags do not match settled glibc2.17/cp310")
    if not SpecifierSet(metadata["Requires-Python"]).contains(environment["python_full_version"]):
        raise ValueError("actual wheel Python requirement differs")
    checked = []
    for text in metadata.get_all("Requires-Dist", []):
        requirement = Requirement(text)
        if requirement.marker is not None and not requirement.marker.evaluate(dict(environment, extra="")):
            continue
        name = requirement.name.lower().replace("_", "-")
        if name not in versions or not requirement.specifier.contains(versions[name]):
            raise ValueError("actual wheel installed dependency missing/incompatible: " + name)
        checked.append(dict(requirement=text, installed=versions[name]))
    return dict(name=metadata["Name"], version=metadata["Version"], requires_python=metadata["Requires-Python"],
        applicable_requires_dist=checked, tags=wheel.get_all("Tag", []))


def pip_failure_message(code, stdout_path, stderr_path):
    tails = []
    for path in (stdout_path, stderr_path):
        with path.open("rb") as stream:
            stream.seek(0, 2); size = stream.tell(); stream.seek(max(0, size - 2048))
            tails.append(stream.read(2048).decode("utf-8", "replace"))
    return "offline target-only pip failed=" + str(code) + "; stdout_tail=" + repr(tails[0]) + "; stderr_tail=" + repr(tails[1])


CLAIM = r'''
import json,os,pathlib,socket,sys
tool=pathlib.Path(sys.argv[1])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('reader installation account differs')
if tool.exists():raise RuntimeError('new reader identity occupied; no replay')
import pip
from pip._vendor.packaging import requirements,specifiers,markers
tool.parent.mkdir(exist_ok=True);tool.mkdir();(tool/'archives').mkdir()
with (tool/'intent.json').open('x') as stream:json.dump(dict(state='CONSUMED_BEFORE_READER_DOWNLOAD',shared_environment_modified=False),stream)
print(json.dumps(dict(state='NEW_READER_TARGET_CLAIMED_ONLY',tool=str(tool),target=str(tool/'site'),target_absent=not (tool/'site').exists(),pip_version=pip.__version__,pip_packaging_imported=True)))
'''

DOWNLOAD = r'''
import json,os,pathlib,pwd,socket,sys,urllib.request
name,filename=sys.argv[1:3];tool=pathlib.Path.home()/'scheduleurm_offline_readers'/name
if tool.exists():raise RuntimeError('new gateway wheel identity occupied; no replay')
tool.parent.mkdir(exist_ok=True);tool.mkdir()
with (tool/'intent.json').open('x') as stream:json.dump(dict(state='CONSUMED_BEFORE_OFFICIAL_WHEEL_DOWNLOAD'),stream)
with urllib.request.urlopen('https://pypi.org/pypi/pandas/2.3.2/json',timeout=45) as response:raw=response.read(1048577)
if len(raw)>1048576:raise RuntimeError('official release metadata oversized')
binding=official_wheel(json.loads(raw));path=tool/filename;count=0
with urllib.request.urlopen(binding['url'],timeout=60) as response,path.open('xb') as out:
    while True:
        chunk=response.read(1048576)
        if not chunk:break
        count+=len(chunk)
        if count>binding['bytes']:raise RuntimeError('wheel response exceeds official size')
        out.write(chunk)
if count!=binding['bytes'] or path.stat().st_size!=count:raise RuntimeError('official wheel byte count differs')
report=dict(state='OFFICIAL_MATCHED_WHEEL_DOWNLOADED_ON_GATEWAY_ONLY',binding=binding,path=str(path),gateway_host=socket.gethostname().split('.')[0],gateway_user=pwd.getpwuid(os.getuid()).pw_name,new_hashes_computed=False)
with (tool/'download.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

INSTALL = r'''
import importlib.metadata as metadata
import json,os,pathlib,socket,subprocess,sys,zipfile
from pip._vendor.packaging.markers import default_environment
tool=pathlib.Path(sys.argv[1]);filename=sys.argv[2];expected_bytes=int(sys.argv[3]);archive=tool/'archives'/filename;target=tool/'site'
if (socket.gethostname().split('.')[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('offline reader installation account differs')
if not (tool/'intent.json').is_file() or target.exists() or archive.stat().st_size!=expected_bytes:raise RuntimeError('new reader archive/target identity differs')
versions={name:metadata.version(name) for name in ('numpy','python-dateutil','pytz','tzdata','six')}
with zipfile.ZipFile(archive) as package:
    actual=wheel_requirements(package.read('pandas-2.3.2.dist-info/METADATA').decode(),package.read('pandas-2.3.2.dist-info/WHEEL').decode(),versions,default_environment())
with (tool/'actual_wheel_metadata.json').open('x') as stream:json.dump(actual,stream,sort_keys=True)
command=[sys.executable,'-B','-m','pip','--isolated','--disable-pip-version-check','install','--no-index','--no-deps','--no-compile','--target',str(target),str(archive)]
with (tool/'install.stdout.log').open('xb') as out,(tool/'install.stderr.log').open('xb') as err:
    result=subprocess.run(command,stdout=out,stderr=err,timeout=180)
if result.returncode:raise RuntimeError(pip_failure_message(result.returncode,tool/'install.stdout.log',tool/'install.stderr.log'))
report=dict(state='PANDAS232_TARGET_INSTALLED_NATIVE_RUNTIME_NOT_YET_VERIFIED',target=str(target),actual_wheel_metadata=actual,shared_environment_modified=False,dependency_installation=False,new_hashes_computed=False)
with (tool/'installation.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

NATIVE = r'''
import json,math,os,pathlib,socket,sys
node,target,python=sys.argv[1:4];expected=json.loads(sys.argv[4])
if (socket.gethostname().split('.')[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('native reader node/account differs')
if pathlib.Path(sys.executable).resolve()!=pathlib.Path(python).resolve():raise RuntimeError('original Python changed')
sys.path.insert(0,target)
import numpy,scipy,pandas
runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,scipy=scipy.__version__,pandas=pandas.__version__)
if runtime!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1',pandas='2.3.2'):raise RuntimeError('target-only reader runtime differs')
for name,module in [('numpy',numpy),('scipy',scipy)]:
    if pathlib.Path(module.__file__).resolve()!=pathlib.Path(expected[name]).resolve():raise RuntimeError('original numerical package path changed: '+name)
if pathlib.Path(pandas.__file__).resolve()!=pathlib.Path(target,'pandas/__init__.py').resolve():raise RuntimeError('pandas not imported from the new reader target')
dtype=pandas.StringDtype(storage='python',na_value=float('nan'))
if dtype.storage!='python' or not math.isnan(dtype.na_value) or getattr(pandas.StringDtype.__init__,'_scomp_pickle_compat',False):raise RuntimeError('native NaN dtype semantics differ')
print(json.dumps(dict(state='PANDAS232_NATIVE_NAN_READER_SOFTWARE_ONLY',node=node,uid=1004,gid=1008,target=target,runtime=runtime,numerical_package_paths=dict(numpy=numpy.__file__,scipy=scipy.__file__),pandas_path=pandas.__file__,native_storage=dtype.storage,native_na_value='NaN',compatibility_monkeypatch=False,source_cache_read=False,scientific_execution=False),sort_keys=True))
'''

READY = r'''
import json,os,pathlib,socket,sys
tool=pathlib.Path(sys.argv[1]);value=json.loads(sys.argv[2])
if (socket.gethostname().split('.')[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('reader ready publication account differs')
if not (tool/'installation.json').is_file() or not (tool/'site/pandas/__init__.py').is_file():raise RuntimeError('reader target installation absent')
with (tool/'READY.json').open('x') as stream:json.dump(value,stream,sort_keys=True)
print(json.dumps(dict(state='PANDAS232_SOFTWARE_READY_RECORD_PUBLISHED_ONLY',path=str(tool/'READY.json'))))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("reader selected request incomplete; no later request/reconnection/replay")
    return json.loads(reply.stdout)


def python_command(source, *arguments, python=PYTHON):
    encoded = base64.b64encode(source.encode()).decode("ascii")
    driver = "import base64;exec(compile(base64.b64decode(" + repr(encoded) + "),'<pandas232-offline-reader>','exec'))"
    return shlex.join(["env", "PYTHONDONTWRITEBYTECODE=1", "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", python, "-B", "-c", driver, *arguments])


def gateway_call(session, command):
    stdin, stdout, stderr = session.gateway.exec_command(command, timeout=180)
    stdin.close()
    return shared.transport.Result(shared.transport.channel_text(stdout.read(65537), "reader gateway stdout"),
        shared.transport.channel_text(stderr.read(65537), "reader gateway stderr"), stdout.channel.recv_exit_status())


def original_numerical_paths():
    value = json.loads(ABI_RECORD.read_text(encoding="utf-8"))
    observations = value.get("observations", [])
    if [row.get("node") for row in observations] != list(NODES):
        raise RuntimeError("settled six-node dependency record differs")
    return {row["node"]: {item["distribution"]: item["package_file"] for item in row["packages"] if item["distribution"] in ("numpy", "scipy")} for row in observations}


def relay(session, source, count):
    """One authenticated pair, bounded RAM; package bytes are never emitted."""
    copied = 0
    try:
        with session.gateway.open_sftp() as origin, session.hpc.open_sftp() as destination:
            origin.get_channel().settimeout(120); destination.get_channel().settimeout(120)
            if origin.stat(source).st_size != count:
                raise RuntimeError("new gateway wheel size differs")
            with origin.open(source, "rb") as inp, destination.open(ARCHIVE, "wx") as out:
                while copied < count:
                    chunk = inp.read(min(1048576, count - copied))
                    if not chunk:
                        raise RuntimeError("gateway wheel ended before official byte count")
                    out.write(chunk); copied += len(chunk)
                out.flush()
            if destination.stat(ARCHIVE).st_size != count:
                raise RuntimeError("first HPC wheel transfer size differs")
    except Exception as exc:
        save("relay_result", dict(state="RAM_RELAY_FAILED_OR_UNCERTAIN_NO_REPLAY", copied_bytes=copied, error_type=type(exc).__name__, error=str(exc)))
        raise
    result = dict(state="NEW_WHEEL_RAM_RELAY_COMPLETED_ONLY", source=source, destination=ARCHIVE, bytes=copied,
        chunk_bytes_max=1048576, local_disk_archive=False, direct_server_connection_claimed=False, new_hashes_computed=False)
    save("relay_result", result)
    return result


def provision():
    expected = original_numerical_paths()
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", tool=TOOL, target=TARGET, wheel=WHEEL,
        transport="existing_authenticated_gateway_and_HPC_SFTP_bounded_RAM_relay", local_disk_archive=False,
        shared_environment_upgrade=False, no_gateway_order_change=True, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with shared.KeyObservationSession(keys) as session:
        value = retain("new_target_claim", session.login(python_command(CLAIM, TOOL)), session.selected_gateway)
        if (value.get("state"), value.get("tool"), value.get("target"), value.get("target_absent"), value.get("pip_packaging_imported")) != (
                "NEW_READER_TARGET_CLAIMED_ONLY", TOOL, TARGET, True, True) or not isinstance(value.get("pip_version"), str) or not value["pip_version"]:
            raise RuntimeError("new reader target claim differs")
        source = "WHEEL=" + repr(WHEEL) + "\n" + inspect.getsource(official_wheel) + DOWNLOAD
        downloaded = retain("gateway_download", gateway_call(session, python_command(source, NAME, WHEEL, python="python3")), session.selected_gateway)
        if downloaded.get("state") != "OFFICIAL_MATCHED_WHEEL_DOWNLOADED_ON_GATEWAY_ONLY" or downloaded["binding"]["filename"] != WHEEL:
            raise RuntimeError("official gateway wheel download identity differs")
        relay(session, downloaded["path"], downloaded["binding"]["bytes"])
        source = inspect.getsource(wheel_requirements) + inspect.getsource(pip_failure_message) + INSTALL
        installed = retain("target_installation", session.login(python_command(source, TOOL, WHEEL, str(downloaded["binding"]["bytes"])), timeout=240), session.selected_gateway)
        if installed.get("state") != "PANDAS232_TARGET_INSTALLED_NATIVE_RUNTIME_NOT_YET_VERIFIED" or installed.get("target") != TARGET:
            raise RuntimeError("offline target installation differs")
        observations = []
        for node in NODES:
            native = retain("native_" + node, session.node(node, python_command(NATIVE, node, TARGET, PYTHON, json.dumps(expected[node])), timeout=40), session.selected_gateway)
            if (native.get("state"), native.get("node"), native.get("target"), native.get("native_na_value"), native.get("source_cache_read"), native.get("compatibility_monkeypatch")) != (
                    "PANDAS232_NATIVE_NAN_READER_SOFTWARE_ONLY", node, TARGET, "NaN", False, False):
                raise RuntimeError("native NaN reader scope differs")
            observations.append(native)
        report = dict(state="TAMU_PANDAS232_NATIVE_READER_SOFTWARE_READY_ONLY", reader_tool=TOOL, reader_target=TARGET,
            wheel=downloaded["binding"], actual_wheel_metadata=installed["actual_wheel_metadata"], nodes=observations,
            native_nan_semantics=True, source_cache_native_load_verified=False, source_cache_modified=False,
            shared_environment_upgrade=False, local_disk_archive=False, archive_transport="bounded_RAM_relay_existing_Session",
            new_hashes_computed=False, scientific_acceptance=False)
        published = retain("ready_publication", session.login(python_command(READY, TOOL, json.dumps(report))), session.selected_gateway)
        if published != dict(state="PANDAS232_SOFTWARE_READY_RECORD_PUBLISHED_ONLY", path=TOOL + "/READY.json"):
            raise RuntimeError("reader software-ready publication differs")
    save("report", report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--execute"] or Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd and explicit execute required")
        report = provision(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_READER_PROVISION_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for key in shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)
    save("disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
