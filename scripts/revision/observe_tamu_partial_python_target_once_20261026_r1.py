"""First exact active Python destination stat after the interrupted reader relay."""
import inspect
import json
import os
from pathlib import Path
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provision_stage1_l5_tamu_pandas232_reader_once_20261020_r7 as access

BASE = access.LOCAL / "logs/tamu_partial_python_target_20261026_r1"
RELAY = access.LOCAL / "logs/tamu_py311_reader_offline_install_20261025_r1.dispatch.relay_result.json"
TARGET = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/software_readers/tamu_py311_pd302_glibc217_20261025_r1/archives/python-3.11.15-h8ab3286_2_cpython.conda"
EXPECTED_BYTES = 30812346
MAX_RESULT_BYTES = 4096


def target_metadata(stat_path):
    try:
        value = stat_path(TARGET)
    except FileNotFoundError:
        return dict(path=TARGET, exists=False, kind=None, bytes=None)
    kind = "regular_file" if stat.S_ISREG(value.st_mode) else "directory" if stat.S_ISDIR(value.st_mode) else "other"
    return dict(path=TARGET, exists=True, kind=kind, bytes=value.st_size)


def source():
    return ("import json,os,socket,stat\nTARGET=" + repr(TARGET) + "\n"
        + inspect.getsource(target_metadata) + r'''
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
 raise RuntimeError('fixed active-target login host/account differs')
value=target_metadata(os.stat)
print(json.dumps(dict(state='EXACT_ACTIVE_PYTHON_DESTINATION_STAT_ONLY',host='zndx',uid=1004,gid=1008,
 target=value,source_or_completed_archive_stat=False,worker_or_installer_or_glibc_probe=False,
 directory_scan=False,archive_body_read=False,new_hashes=False,remote_write=False,
 transfer_or_installation_or_submission=False),sort_keys=True,allow_nan=False))
''')


def qualify(value):
    if (value.get("state"), value.get("host"), value.get("uid"), value.get("gid")) != (
            "EXACT_ACTIVE_PYTHON_DESTINATION_STAT_ONLY", "zndx", 1004, 1008):
        raise RuntimeError("active Python destination capture identity differs")
    if any(value.get(key) is not False for key in ("source_or_completed_archive_stat",
            "worker_or_installer_or_glibc_probe", "directory_scan", "archive_body_read", "new_hashes",
            "remote_write", "transfer_or_installation_or_submission")):
        raise RuntimeError("active Python destination metadata scope differs")
    item = value["target"]
    if item.get("path") != TARGET or type(item.get("exists")) is not bool:
        raise RuntimeError("exact active destination required")
    if item["exists"]:
        if item.get("kind") not in ("regular_file", "directory", "other") or type(item.get("bytes")) is not int or item["bytes"] < 0:
            raise RuntimeError("actual destination kind/size missing")
    elif item.get("kind") is not None or item.get("bytes") is not None:
        raise RuntimeError("absent destination metadata differs")
    return dict(value, state="TAMU_ACTIVE_PYTHON_TARGET_METADATA_OBSERVED_ONLY", expected_archive_bytes=EXPECTED_BYTES,
        continuation_released=False, next="Review a same-root named continuation using these actual facts; no automatic transfer or installation")


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def capture(session):
    reply = session.login(access.python_command(source()), timeout=45)
    save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
        stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > MAX_RESULT_BYTES:
        raise RuntimeError("selected active-target stat incomplete; no later request or replay")
    return qualify(json.loads(reply.stdout))


def observe():
    old = json.loads(RELAY.read_text(encoding="utf-8"))
    active = old.get("active", {})
    if (old.get("state"), active.get("name"), active.get("destination"), active.get("expected_bytes"),
            old.get("later_request_or_cleanup")) != (
            "HOLD_NEW_READER_RELAY_PARTIAL_OR_UNCERTAIN_NO_REPLAY", "python", TARGET, EXPECTED_BYTES, False):
        raise RuntimeError("original retained active Python destination binding required")
    save("intent", dict(state="FIRST_ACTIVE_PYTHON_TARGET_STAT_CONSUMED_BEFORE_SESSION", target=TARGET,
        relay_record=str(RELAY.relative_to(access.LOCAL)).replace("\\", "/"), expected_bytes=EXPECTED_BYTES,
        old_preparation_replayed=False, completed_archives_revisited=False, transfer_or_installation=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.shared.KeyObservationSession(keys) as session:
        report = capture(session)
    save("report", report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--observe-only"] or Path.cwd().resolve() != access.LOCAL.resolve():
            raise RuntimeError("canonical cwd and exact new metadata-only scope required")
        report = observe(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_ACTIVE_PYTHON_TARGET_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
