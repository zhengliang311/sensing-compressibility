"""One PATH-visible conda/version and exact new-reader destination observation."""
import inspect
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provision_stage1_l5_tamu_pandas232_reader_once_20261020_r7 as access

BASE = access.LOCAL / "logs/tamu_py311_reader_installer_target_20261025_r1"
ACQUISITION = access.LOCAL / "logs/tamu_py311_reader_archives_acquisition_20261025_r1.report.json"
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
TOOL = ROOT + "/software_readers/tamu_py311_pd302_glibc217_20261025_r1"
MAX_BYTES = 8192


def probe_conda(which, run):
    path = which("conda")
    if path is None:
        return dict(state="HOLD_NO_CONDA_VISIBLE_IN_THIS_LOGIN_PATH", path=None, version_result=None)
    result = run([path, "--version"], capture_output=True, check=False, timeout=20)
    if len(result.stdout) + len(result.stderr) > 1024:
        raise RuntimeError("PATH-visible conda version result exceeds1KiB")
    version = dict(returncode=result.returncode, stdout=result.stdout.decode("utf-8"), stderr=result.stderr.decode("utf-8"))
    return dict(state="PATH_VISIBLE_CONDA_VERSION_OBSERVED_ONLY", path=path, version_result=version)


def source():
    return ("import json,os,pathlib,shutil,socket,stat,subprocess\nTOOL=" + repr(TOOL) + "\n"
        + inspect.getsource(probe_conda) + r'''
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
 raise RuntimeError('fixed reader metadata login host/account differs')
tool=pathlib.Path(TOOL)
paths=dict(parent=tool.parent,tool=tool,archives=tool/'archives',package_cache=tool/'pkgs',reader_prefix=tool/'reader_prefix')
observed={}
for key,path in paths.items():
 try:
  item=path.stat()
  observed[key]=dict(path=str(path),exists=True,kind='directory' if stat.S_ISDIR(item.st_mode) else 'other',
   operator_writable=os.access(path,os.W_OK|os.X_OK))
 except FileNotFoundError:
  observed[key]=dict(path=str(path),exists=False,kind=None,operator_writable=False)
installer=probe_conda(shutil.which,subprocess.run)
print(json.dumps(dict(state='TAMU_READER_INSTALLER_TARGET_METADATA_ONLY',host='zndx',uid=1004,gid=1008,
 paths=observed,installer=installer,glibc_reprobed=False,file_contents_read=False,home_scanned=False,
 directories_created=False,archive_bodies_read=False,cache_read=False,new_hashes=False,
 package_or_environment_installed=False,existing_environment_modified=False,stage2_environment_borrowed=False,
 scientific_execution=False),sort_keys=True,allow_nan=False))
''')


def qualify(report):
    if ((report.get("state"), report.get("host"), report.get("uid"), report.get("gid")) !=
            ("TAMU_READER_INSTALLER_TARGET_METADATA_ONLY", "zndx", 1004, 1008)
            or any(report.get(key) is not False for key in ("glibc_reprobed", "file_contents_read", "home_scanned",
                "directories_created", "archive_bodies_read", "cache_read", "new_hashes", "package_or_environment_installed",
                "existing_environment_modified", "stage2_environment_borrowed", "scientific_execution"))):
        raise RuntimeError("fixed reader metadata capture differs; no later request")
    expected = dict(parent=TOOL.rsplit("/", 1)[0], tool=TOOL, archives=TOOL + "/archives",
        package_cache=TOOL + "/pkgs", reader_prefix=TOOL + "/reader_prefix")
    if set(report.get("paths", {})) != set(expected) or any(report["paths"][key].get("path") != value for key, value in expected.items()):
        raise RuntimeError("exact new independent reader destinations differ")
    installer = report["installer"]
    version = installer.get("version_result")
    visible = bool(installer.get("state") == "PATH_VISIBLE_CONDA_VERSION_OBSERVED_ONLY" and installer.get("path")
        and version is not None and version.get("returncode") == 0 and version.get("stdout") and not version.get("stderr"))
    available = bool(report["paths"]["parent"].get("exists") is True
        and report["paths"]["parent"].get("kind") == "directory" and report["paths"]["parent"].get("operator_writable") is True
        and all(report["paths"][key].get("exists") is False for key in expected if key != "parent"))
    return dict(report, state="TAMU_READER_INSTALLER_TARGET_OBSERVED_ONLY",
        path_visible_installer_and_unoccupied_destination=visible and available,
        next="Review actual installer/version and exact destination before a linked offline installation" if visible and available
            else "HOLD this PATH/destination observation; no alternate search, environment borrowing or installation",
        installed_prefix_shared_or_compute_native_proven=False, full_cache_compatibility_proven=False)


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def observe():
    acquired = json.loads(ACQUISITION.read_text(encoding="utf-8"))
    if (acquired.get("state"), acquired.get("all39_size_bound"), acquired.get("package_count"), acquired.get("package_bytes")) != (
            "TAMU_READER_39_ARCHIVES_ACQUIRED_SIZE_BOUND_ONLY", True, 39, 103981526):
        raise RuntimeError("actual completed39-package acquisition required")
    save("intent", dict(state="NEW_INSTALLER_TARGET_METADATA_CONSUMED_BEFORE_SESSION", tool=TOOL,
        acquisition=str(ACQUISITION.relative_to(access.LOCAL)).replace("\\", "/"),
        target_glibc_from_existing_evidence="2.17", existing_abi_record=str(access.ABI_RECORD.relative_to(access.LOCAL)).replace("\\", "/"),
        installation=False, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.shared.KeyObservationSession(keys) as session:
        result = session.login(access.python_command(source()), timeout=45)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
        if result.returncode or result.stderr or len(result.stdout.encode()) > MAX_BYTES:
            raise RuntimeError("selected installer metadata request incomplete; no later request or replay")
        report = qualify(json.loads(result.stdout))
    save("report", report); return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--observe-only"] or Path.cwd().resolve() != access.LOCAL.resolve():
            raise RuntimeError("canonical cwd and explicit new metadata-only scope required")
        report = observe(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_INSTALLER_METADATA_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save("disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
