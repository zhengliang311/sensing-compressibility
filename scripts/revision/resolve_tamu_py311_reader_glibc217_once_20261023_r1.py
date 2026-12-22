"""One GPU2 conda dependency-resolution-only request; no archive or install."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provision_stage1_l5_tamu_pandas232_reader_once_20261020_r7 as access

BASE = access.LOCAL / "logs/tamu_py311_reader_glibc217_resolution_20261023_r1"
PYTHON = "/home/erzhu419/miniconda3/envs/csbapr/bin/python"
SOURCE = r'''
import json,os,pathlib,pwd,socket,subprocess,sys
from urllib.parse import urlsplit
CONDA='/home/erzhu419/miniconda3/bin/conda'
PROJECT=pathlib.Path('/home/erzhu419/sensing-compressibility-v10k')
WORK=PROJECT/'tamu_reader_resolution_20261023_r1'
PREFIX=WORK/'reader_prefix'
PKGS=WORK/'metadata_pkgs'
WANTED={'python':'3.11.15','pandas':'3.0.2','numpy':'2.4.4','scipy':'1.17.1'}
OVERRIDES={'CONDA_SUBDIR':'linux-64','CONDA_OVERRIDE_GLIBC':'2.17','CONDA_OVERRIDE_ARCHSPEC':'x86_64','CONDA_OVERRIDE_CUDA':''}
PASSWORDS=('GPU2_PASSWORD','GPU1_PASSWORD','LINUX311_PASSWORD','HPC_PASSWORD')

def solver_argv():
    return [CONDA,'create','--dry-run','--json','--yes','--no-default-packages','--override-channels',
        '--channel','https://conda.anaconda.org/conda-forge','--prefix',str(PREFIX)]+[name+'='+version for name,version in WANTED.items()]

def solver_environment(inherited):
    environment=dict(inherited)
    for name in PASSWORDS:environment.pop(name,None)
    environment.update(OVERRIDES)
    environment.update(CONDA_PKGS_DIRS=str(PKGS),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
    return environment

def closure_summary(raw):
    if raw.get('success') is not True:raise RuntimeError('conda dry-run did not report success')
    actions=raw.get('actions',{})
    if actions.get('UNLINK'):raise RuntimeError('new-prefix resolution unexpectedly plans an unlink')
    linked=actions.get('LINK',[]);fetched=actions.get('FETCH',[])
    if not linked or not fetched:raise RuntimeError('fresh metadata-cache dry-run has no complete LINK/FETCH plan')
    def key(row):return row['name'],row['version'],row.get('build',row.get('build_string'))
    link_keys=[key(row) for row in linked];fetch_keys=[key(row) for row in fetched]
    if len(set(link_keys))!=len(link_keys) or len(set(fetch_keys))!=len(fetch_keys) or set(link_keys)!=set(fetch_keys):
        raise RuntimeError('dry-run LINK/FETCH complete closure differs')
    packages=[]
    for row in fetched:
        name,version,build=key(row);subdir=row.get('subdir');url=row.get('url','');parts=urlsplit(url)
        depends=row.get('depends');size=row.get('size')
        if (not all(isinstance(value,str) and value for value in (name,version,build,url)) or subdir not in ('linux-64','noarch')
                or parts.scheme!='https' or parts.netloc!='conda.anaconda.org'
                or not parts.path.startswith('/conda-forge/'+subdir+'/')
                or not isinstance(depends,list) or any(not isinstance(value,str) for value in depends)
                or type(size) is not int or size<=0):raise RuntimeError('dry-run package identity/source/dependencies/bytes incomplete')
        if any(value.split()[0]=='__cuda' for value in depends):raise RuntimeError('generic CPU reader closure unexpectedly requires CUDA')
        packages.append(dict(name=name,version=version,build=build,subdir=subdir,url=url,dependencies=depends,bytes=size))
    if len({row['name'] for row in packages})!=len(packages):raise RuntimeError('reader closure has duplicate package names')
    actual={row['name']:row['version'] for row in packages}
    if any(actual.get(name)!=version for name,version in WANTED.items()):raise RuntimeError('four frozen reader versions differ')
    virtual={'__glibc','__linux','__unix','__archspec'}
    if any(dependency.split()[0] not in actual and dependency.split()[0] not in virtual for row in packages for dependency in row['dependencies']):
        raise RuntimeError('dry-run closure omits a required package dependency')
    return sorted(packages,key=lambda row:row['name'])

def write(path,value):
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')

def run():
    if pwd.getpwuid(os.getuid()).pw_name!='erzhu419':raise RuntimeError('fixed GPU2 account differs')
    if pathlib.Path(sys.executable).resolve()!=pathlib.Path('/home/erzhu419/miniconda3/envs/csbapr/bin/python').resolve():raise RuntimeError('observed GPU2 wrapper interpreter differs')
    if not PROJECT.is_dir() or not pathlib.Path(CONDA).is_file() or not os.access(CONDA,os.X_OK):raise RuntimeError('fixed base conda/project unavailable')
    if WORK.exists():raise RuntimeError('new GPU2 reader-resolution identity occupied; no replay')
    WORK.mkdir();PKGS.mkdir()
    write(WORK/'intent.json',dict(state='DEPENDENCY_RESOLUTION_CONSUMED_BEFORE_DRY_RUN',argv=solver_argv(),overrides=OVERRIDES,
        metadata_cache=str(PKGS),target_prefix=str(PREFIX),archive_download_or_environment_install=False))
    stdout_path,stderr_path=WORK/'dryrun.stdout.json',WORK/'dryrun.stderr.txt'
    failure=None;code=None
    try:
        with stdout_path.open('xb') as out,stderr_path.open('xb') as err:
            process=subprocess.run(solver_argv(),env=solver_environment(os.environ),stdout=out,stderr=err,timeout=300,check=False)
            code=process.returncode
        if code!=0:raise RuntimeError('fixed conda dependency dry-run failed with exit '+str(code))
        if PREFIX.exists() or any(path.is_file() and path.name.endswith(('.conda','.tar.bz2')) for path in PKGS.iterdir()):
            raise RuntimeError('dry-run created a prefix or package archive')
        with stdout_path.open(encoding='utf-8') as stream:packages=closure_summary(json.load(stream))
    except Exception as exc:
        failure=dict(error_type=type(exc).__name__,error=str(exc)[:1024]);packages=[]
    with stderr_path.open('rb') as stream:
        stream.seek(0,2);stderr_bytes=stream.tell();stream.seek(max(0,stderr_bytes-2048));stderr_tail=stream.read(2048).decode('utf-8','replace')
    prefix_created=PREFIX.exists()
    archives_present=any(path.is_file() and path.name.endswith(('.conda','.tar.bz2')) for path in PKGS.iterdir())
    report=dict(state='TAMU_GLIBC217_READER_FULL_DEPENDENCY_PLAN_ONLY' if failure is None else 'HOLD_TAMU_READER_RESOLUTION_ONLY',
        gateway_host=socket.gethostname().split('.')[0],gateway_user=pwd.getpwuid(os.getuid()).pw_name,
        conda=CONDA,wrapper_interpreter=sys.executable,solver_exit=code,overrides=OVERRIDES,
        target_prefix=str(PREFIX),metadata_cache=str(PKGS),packages=packages,package_count=len(packages),
        package_bytes=sum(row['bytes'] for row in packages),complete_link_fetch_closure=failure is None,
        dryrun_stdout_server_only=str(stdout_path),dryrun_stdout_bytes=stdout_path.stat().st_size,
        dryrun_stderr_server_only=str(stderr_path),dryrun_stderr_bytes=stderr_bytes,dryrun_stderr_tail=stderr_tail,
        archive_downloaded=archives_present,target_prefix_created=prefix_created,
        environment_installed=None if prefix_created else False,existing_environment_modified=False,
        cache_read=False,scientific_execution=False,new_hashes=False,stage2_environment_borrowed=False,failure=failure)
    encoded=json.dumps(report,sort_keys=True,allow_nan=False)
    if len(encoded.encode())>32768:raise RuntimeError('fixed dependency closure summary exceeds32KiB; full dry-run remains server-only')
    write(WORK/'report.json',report);print(encoded,flush=True)
    return 0 if failure is None else 2

if __name__=='__main__':raise SystemExit(run())
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def resolve(session_factory=None):
    save("intent", dict(state="NEW_GPU2_RESOLUTION_ONLY_CONSUMED_BEFORE_SESSION", metadata_only=True,
        wrapper_interpreter=PYTHON, frozen_versions=dict(python="3.11.15", pandas="3.0.2", numpy="2.4.4", scipy="1.17.1"),
        archive_download=False, environment_install=False, cache_read=False, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    factory = session_factory or (lambda: access.shared.KeyObservationSession(keys))
    with factory() as session:
        if session.selected_gateway != "GPU2":
            raise RuntimeError("fixed base conda is on GPU2; stop before command on any other gateway")
        stdin, stdout, stderr = session.gateway.exec_command(access.python_command(SOURCE, python=PYTHON), timeout=330)
        stdin.close()
        reply = access.shared.transport.Result(access.shared.transport.channel_text(stdout.read(32769), "new reader resolution stdout"),
            access.shared.transport.channel_text(stderr.read(4097), "new reader resolution stderr"), stdout.channel.recv_exit_status())
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
            raise RuntimeError("new reader dependency resolution incomplete; no later request or replay")
        report = json.loads(reply.stdout)
        if (report.get("state"), report.get("gateway_user"), report.get("complete_link_fetch_closure"), report.get("archive_downloaded"),
                report.get("environment_installed"), report.get("existing_environment_modified"), report.get("cache_read"), report.get("scientific_execution")) != (
                "TAMU_GLIBC217_READER_FULL_DEPENDENCY_PLAN_ONLY", "erzhu419", True, False, False, False, False, False):
            raise RuntimeError("new reader dependency report scope differs")
    save("report", report); return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--resolve-only"] or Path.cwd().resolve() != access.LOCAL.resolve():
            raise RuntimeError("canonical cwd and explicit new dependency-resolution-only scope required")
        report = resolve(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_NEW_GPU2_READER_RESOLUTION_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
