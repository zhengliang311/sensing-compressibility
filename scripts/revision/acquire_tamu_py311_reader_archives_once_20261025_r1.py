"""First acquisition of the accepted39-package reader plan; GPU2 server only."""
import inspect
import json
import os
from pathlib import Path, PurePosixPath
import sys
import time
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provision_stage1_l5_tamu_pandas232_reader_once_20261020_r7 as access

BASE = access.LOCAL / "logs/tamu_py311_reader_archives_acquisition_20261025_r1"
PLAN = access.LOCAL / "logs/tamu_py311_reader_glibc217_resolution_20261023_r1.report.json"
MAIN = access.LOCAL / "logs/tamu_py311_reader_glibc217_resolution_main_actual_qualification_20261023_r1.json"
INDEPENDENT = access.LOCAL / "logs/tamu_py311_reader_glibc217_resolution_independent_qualification_20261023_r1.json"
PYTHON = "/home/erzhu419/miniconda3/envs/csbapr/bin/python"
DIRECTORY = "/home/erzhu419/sensing-compressibility-v10k/tamu_reader_archives_20261025_r1"
COUNT, TOTAL = 39, 103981526


def checked_packages(plan):
    packages = plan.get("packages", [])
    if (plan.get("state") != "TAMU_GLIBC217_READER_FULL_DEPENDENCY_PLAN_ONLY"
            or plan.get("complete_link_fetch_closure") is not True or plan.get("package_count") != COUNT
            or plan.get("package_bytes") != TOTAL or len(packages) != COUNT
            or len({row.get("name") for row in packages}) != COUNT):
        raise RuntimeError("accepted actual39-package plan required, not a new solve/candidate list")
    filenames = []
    for row in packages:
        parts = urlsplit(row["url"])
        filename = PurePosixPath(parts.path).name
        if (parts.scheme != "https" or parts.netloc != "conda.anaconda.org" or parts.query or parts.fragment
                or row["subdir"] not in ("linux-64", "noarch")
                or parts.path != "/conda-forge/" + row["subdir"] + "/" + filename
                or filename != row["name"] + "-" + row["version"] + "-" + row["build"] + ".conda"
                or type(row.get("bytes")) is not int or row["bytes"] <= 0):
            raise RuntimeError("actual package official URL/name/version/build/size differs")
        filenames.append(filename)
    if len(set(filenames)) != COUNT or sum(row["bytes"] for row in packages) != TOTAL:
        raise RuntimeError("actual39 package filenames/total bytes differ")
    return packages


def copy_response(response, output, expected, deadline):
    copied = 0
    while copied < expected:
        if time.monotonic() >= deadline:
            raise TimeoutError("fixed archive acquisition time budget exceeded")
        chunk = response.read(min(1048576, expected - copied))
        if not chunk:
            raise RuntimeError("official package response shorter than accepted byte count")
        output.write(chunk); copied += len(chunk)
    if response.read(1):
        raise RuntimeError("official package response exceeds accepted byte count")
    output.flush()
    return copied


REMOTE = r'''
import json,os,pathlib,pwd,socket,sys,time,urllib.request
from pathlib import PurePosixPath
from urllib.parse import urlsplit
COUNT,TOTAL=39,103981526
DIRECTORY='/home/erzhu419/sensing-compressibility-v10k/tamu_reader_archives_20261025_r1'
'''
DRIVER = r'''
def write(path,value):
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')

def run():
    if pwd.getpwuid(os.getuid()).pw_name!='erzhu419':raise RuntimeError('fixed GPU2 account differs')
    if pathlib.Path(sys.executable).resolve()!=pathlib.Path('/home/erzhu419/miniconda3/envs/csbapr/bin/python').resolve():raise RuntimeError('observed GPU2 wrapper interpreter differs')
    plan=json.loads(sys.argv[1]);packages=checked_packages(plan)
    work=pathlib.Path(DIRECTORY)
    if not work.parent.is_dir() or work.exists():raise RuntimeError('new GPU2 archive target absent/occupied; no retry or alternate destination')
    work.mkdir();archives=work/'archives';archives.mkdir()
    write(work/'intent.json',dict(state='ACQUISITION_CONSUMED_BEFORE_FIRST_HTTPS_REQUEST',packages=COUNT,bytes=TOTAL,
        bound_resolution='tamu_py311_reader_glibc217_resolution_20261023_r1',installation=False,scientific_cache_read=False))
    write(work/'accepted_manifest.json',plan)
    completed=[];active=None;failure=None;deadline=time.monotonic()+420
    try:
        for row in packages:
            filename=PurePosixPath(urlsplit(row['url']).path).name;path=archives/filename;active=dict(name=row['name'],path=str(path),expected_bytes=row['bytes'])
            remaining=deadline-time.monotonic()
            if remaining<=0:raise TimeoutError('fixed archive acquisition time budget exceeded')
            request=urllib.request.Request(row['url'],headers={'User-Agent':'sensing-compressibility-reader-acquisition/1'})
            with urllib.request.urlopen(request,timeout=min(60,remaining)) as response,path.open('xb') as output:
                if urlsplit(response.geturl()).scheme!='https':raise RuntimeError('official download redirected away from HTTPS')
                length=response.headers.get('Content-Length')
                if length is not None and int(length)!=row['bytes']:raise RuntimeError('official response Content-Length differs from accepted plan')
                copied=copy_response(response,output,row['bytes'],deadline)
            if path.stat().st_size!=row['bytes'] or copied!=row['bytes']:raise RuntimeError('new exclusive package byte count differs')
            completed.append(dict(name=row['name'],version=row['version'],build=row['build'],subdir=row['subdir'],url=row['url'],
                bytes=copied,server_path=str(path)))
            write(work/('acquired_%02d.json'%len(completed)),completed[-1]);active=None
    except Exception as exc:
        if active is not None:active['partial_bytes']=pathlib.Path(active['path']).stat().st_size if pathlib.Path(active['path']).is_file() else 0
        failure=dict(error_type=type(exc).__name__,error=str(exc)[:1024],active=active)
    report=dict(state='TAMU_READER_39_ARCHIVES_ACQUIRED_SIZE_BOUND_ONLY' if failure is None else 'HOLD_TAMU_READER_ARCHIVE_ACQUISITION_PARTIAL_OR_UNCERTAIN',
        gateway_host=socket.gethostname().split('.')[0],gateway_user=pwd.getpwuid(os.getuid()).pw_name,directory=DIRECTORY,
        accepted_manifest_server_only=str(work/'accepted_manifest.json'),archives=completed,package_count=len(completed),
        package_bytes=sum(row['bytes'] for row in completed),all39_size_bound=failure is None and len(completed)==COUNT,
        frozen_resolution_plan=True,plan_resolved_again=False,archive_body_local_disk=False,
        environment_installed=False,existing_environment_modified=False,stage2_environment_borrowed=False,
        scientific_cache_read=False,scientific_execution=False,new_hashes=False,failure=failure)
    encoded=json.dumps(report,sort_keys=True,allow_nan=False)
    if len(encoded.encode())>32768:raise RuntimeError('fixed archive acquisition summary exceeds32KiB; all artifacts preserved server-only')
    write(work/('report.json' if failure is None else 'failure.json'),report)
    print(encoded,flush=True);return 0 if failure is None else 2

raise SystemExit(run())
'''


def remote_source():
    return REMOTE + inspect.getsource(checked_packages) + inspect.getsource(copy_response) + DRIVER


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def accepted_plan():
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    main = json.loads(MAIN.read_text(encoding="utf-8")); independent = json.loads(INDEPENDENT.read_text(encoding="utf-8"))
    if (main.get("state") != "PASS_COMPLETE_SOFTWARE_DEPENDENCY_PLAN_ONLY" or independent.get("state") != "PASS_SOFTWARE_DEPENDENCY_PLAN_ONLY"
            or main.get("report") != str(PLAN.relative_to(access.LOCAL)).replace("\\", "/")
            or independent.get("report") != main.get("report")):
        raise RuntimeError("actual main and independent39-package plan acceptances required")
    checked_packages(plan)
    return plan


def qualify(report, packages):
    expected = [dict(name=row["name"],version=row["version"],build=row["build"],subdir=row["subdir"],url=row["url"],bytes=row["bytes"],
        server_path=DIRECTORY + "/archives/" + PurePosixPath(urlsplit(row["url"]).path).name) for row in packages]
    if (report.get("state"), report.get("gateway_user"), report.get("directory"), report.get("archives"), report.get("package_count"),
            report.get("package_bytes"), report.get("all39_size_bound"), report.get("environment_installed"), report.get("scientific_cache_read"),
            report.get("scientific_execution"), report.get("archive_body_local_disk"), report.get("plan_resolved_again")) != (
            "TAMU_READER_39_ARCHIVES_ACQUIRED_SIZE_BOUND_ONLY", "erzhu419", DIRECTORY, expected, COUNT, TOTAL, True, False, False, False, False, False):
        raise RuntimeError("new archive acquisition report differs from accepted39-package plan")
    return report


def acquire(session_factory=None):
    plan = accepted_plan()
    save("intent",dict(state="NEW_GPU2_ARCHIVE_ACQUISITION_CONSUMED_BEFORE_SESSION",plan=str(PLAN.relative_to(access.LOCAL)).replace("\\", "/"),
        package_count=COUNT,package_bytes=TOTAL,directory=DIRECTORY,local_archive=False,install=False,scientific_cache_read=False))
    keys = {name:Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2","GPU1","311linux","HPC")}
    factory = session_factory or (lambda: access.shared.KeyObservationSession(keys))
    with factory() as session:
        if session.selected_gateway != "GPU2":
            raise RuntimeError("fixed package acquisition target is GPU2; no command on another gateway")
        command=access.python_command(remote_source(),json.dumps(plan,separators=(",", ":")),python=PYTHON)
        stdin,stdout,stderr=session.gateway.exec_command(command,timeout=510);stdin.close()
        reply=access.shared.transport.Result(access.shared.transport.channel_text(stdout.read(32769),"new archive acquisition stdout"),
            access.shared.transport.channel_text(stderr.read(4097),"new archive acquisition stderr"),stdout.channel.recv_exit_status())
        save("result",dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>32768:
            raise RuntimeError("new acquisition incomplete/uncertain; no later request or replay")
        report=qualify(json.loads(reply.stdout),plan["packages"])
    save("report",report);return report


def main(argv=None):
    code=2
    try:
        if (sys.argv[1:] if argv is None else argv)!=["--acquire-only"] or Path.cwd().resolve()!=access.LOCAL.resolve():
            raise RuntimeError("canonical cwd and explicit new acquire-only scope required")
        report=acquire();code=0
    except Exception as exc:
        report=dict(state="HOLD_NEW_GPU2_ACQUISITION_NO_LATER_REQUEST_OR_REPLAY",error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save("disposition",report);print(json.dumps(report,sort_keys=True));return code


if __name__=="__main__":raise SystemExit(main())
