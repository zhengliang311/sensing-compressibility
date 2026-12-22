"""One exact historically used micromamba binary stat/version; no install."""
import inspect
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provision_stage1_l5_tamu_pandas232_reader_once_20261020_r7 as access

BASE = access.LOCAL / "logs/tamu_recorded_micromamba_binary_20261025_r1"
BINARY = "/home/zhengliang01/scheduleurm_work/runtime_tools/scomp-selector-offline-20261001-r1/bin/micromamba"
ASSET_RECORD = access.LOCAL / "logs/tamu_py311_reader_installer_scope_disposition_and_asset_lookup_20261025_r1.json"


def version_probe(run):
    reply = run([BINARY, "--version"], capture_output=True, check=False, timeout=20)
    if len(reply.stdout) + len(reply.stderr) > 1024:
        raise RuntimeError("exact micromamba version result exceeds1KiB")
    return dict(returncode=reply.returncode, stdout=reply.stdout.decode("utf-8"), stderr=reply.stderr.decode("utf-8"))


def source():
    return ("import json,os,pathlib,socket,stat,subprocess\nBINARY=" + repr(BINARY) + "\n"
        + inspect.getsource(version_probe) + r'''
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
 raise RuntimeError('fixed recorded-installer login host/account differs')
path=pathlib.Path(BINARY)
value=path.stat()
executable=os.access(path,os.X_OK)
if not stat.S_ISREG(value.st_mode) or not executable:raise RuntimeError('recorded micromamba binary unavailable/nonexecutable')
version=version_probe(subprocess.run)
print(json.dumps(dict(state='EXACT_RECORDED_MICROMAMBA_BINARY_METADATA_ONLY',host='zndx',uid=1004,gid=1008,
 path=BINARY,bytes=value.st_size,regular_file=True,executable=executable,version_result=version,
 PATH_search=False,home_scan=False,destination_stats_repeated=False,glibc_probe_repeated=False,
 archive_or_scientific_cache_read=False,old_tool_modified=False,environment_borrowed_or_installed=False,
 scientific_execution=False,new_hashes=False),sort_keys=True,allow_nan=False))
''')


def qualify(report):
    if ((report.get("state"), report.get("host"), report.get("uid"), report.get("gid"), report.get("path"),
            report.get("regular_file"), report.get("executable")) != (
            "EXACT_RECORDED_MICROMAMBA_BINARY_METADATA_ONLY", "zndx", 1004, 1008, BINARY, True, True)
            or type(report.get("bytes")) is not int or report["bytes"] <= 0
            or any(report.get(key) is not False for key in ("PATH_search", "home_scan", "destination_stats_repeated",
                "glibc_probe_repeated", "archive_or_scientific_cache_read", "old_tool_modified",
                "environment_borrowed_or_installed", "scientific_execution", "new_hashes"))):
        raise RuntimeError("exact recorded micromamba metadata scope differs")
    version = report["version_result"]
    suitable = bool(version.get("returncode") == 0 and version.get("stderr") == "" and version.get("stdout", "").strip() == "2.9.0")
    return dict(report, state="EXACT_RECORDED_MICROMAMBA_OBSERVED_ONLY", recorded_version_matches=suitable,
        next="Prepare a new independent-root/cache/prefix offline Scheduleurm software task" if suitable
            else "HOLD different/failed tool version for focused review; no alternative installer request",
        independent_reader_installed_or_compute_native_accepted=False)


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def observe():
    asset = json.loads(ASSET_RECORD.read_text(encoding="utf-8"))["local_recorded_asset_finding"]
    if asset.get("historically_used_installer") != BINARY or asset.get("version") != "2.9.0":
        raise RuntimeError("existing project-recorded exact installer path required")
    save("intent", dict(state="NEW_EXACT_BINARY_OBSERVATION_CONSUMED_BEFORE_SESSION", binary=BINARY,
        asset_record=str(ASSET_RECORD.relative_to(access.LOCAL)).replace("\\", "/"), installation=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.shared.KeyObservationSession(keys) as session:
        reply = session.login(access.python_command(source()), timeout=45)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 4096:
            raise RuntimeError("selected exact-installer request incomplete; no later request or replay")
        report = qualify(json.loads(reply.stdout))
    save("report", report); return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--observe-only"] or Path.cwd().resolve() != access.LOCAL.resolve():
            raise RuntimeError("canonical cwd and explicit new binary-only scope required")
        report = observe(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_EXACT_BINARY_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save("disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
