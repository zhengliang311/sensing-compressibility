"""One read-only reconciliation of the consumed A preparation's exact paths."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_t4124_shared_boundary_once_20261018 as original

LOCAL = original.LOCAL
BASE = LOCAL / "logs/stage1_t4124_shared_boundary_path_reconcile_20261019_r1"
ORIGINAL_BASE = LOCAL / "logs/stage1_t4124_shared_boundary_dispatch_20261018_r1"
MAX_RESPONSE_BYTES = 16384
SOURCE = r'''
import json,os,pathlib,socket,stat,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
 raise RuntimeError('exact-path reconciliation login host/account differs')
scope=json.loads(sys.argv[1]);cwd=os.getcwd();complete=True
def metadata(path):
 global complete
 try:
  value=path.stat()
 except FileNotFoundError:
  return dict(exists=False)
 except OSError as exc:
  complete=False
  return dict(exists=None,error_type=type(exc).__name__,errno=exc.errno)
 kind='directory' if stat.S_ISDIR(value.st_mode) else 'file' if stat.S_ISREG(value.st_mode) else 'other'
 return dict(exists=True,kind=kind,bytes=value.st_size,uid=value.st_uid,gid=value.st_gid,
  mode=oct(stat.S_IMODE(value.st_mode)))
cwd_metadata=metadata(pathlib.Path(cwd));observed={}
for target in scope['targets']:
 if not complete:break
 path=pathlib.Path(target['path'])
 entry=dict(requested=target['path'],is_absolute=path.is_absolute(),
  resolved_against_observed_cwd=os.path.abspath(path),metadata=metadata(path))
 if not complete:
  observed[target['key']]=entry;break
 if target['role']=='snapshot' and entry['metadata'].get('kind')=='directory':
  members=[]
  for member in scope['members']:
   members.append(dict(name=member['name'],expected_original_sent_bytes=member['bytes'],
    metadata=metadata(path/member['name'])))
   if not complete:break
  entry['exact_known_member_metadata']=members
 observed[target['key']]=entry
 if not complete:break
print(json.dumps(dict(state='EXACT_A_PREPARATION_PATH_METADATA_ONLY',host='zndx',uid=1004,gid=1008,
 login_cwd=cwd,login_cwd_metadata=cwd_metadata,paths=observed,capture_complete=complete,
 historical_login_cwd_was_not_recorded=True,directory_scan_performed=False,file_contents_read=False,
 arrays_or_scientific_payloads_read=False,filesystem_modified=False,scientific_execution=False,
 installation_or_continuation_authorized=False),sort_keys=True,allow_nan=False))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def exact_scope():
    """Bind the actual sent literals to retained evidence, not current Path(str)."""
    intent = json.loads(Path(str(ORIGINAL_BASE) + ".preparation_intent.json").read_text(encoding="utf-8"))
    installation = json.loads(Path(str(ORIGINAL_BASE) + ".installation.json").read_text(encoding="utf-8"))
    failed = json.loads(Path(str(ORIGINAL_BASE) + ".node001.json").read_text(encoding="utf-8"))
    absolute_snapshot = original.worker.SNAPSHOT.as_posix()
    absolute_output = original.worker.OUTPUT.as_posix()
    if (intent.get("state") != "CONSUMED_BEFORE_SESSION"
            or intent.get("lower_task") != "t8405" or intent.get("scientific_execution") is not False
            or intent.get("snapshot") != absolute_snapshot.replace("/", "\\")
            or intent.get("output") != absolute_output.replace("/", "\\")
            or installation.get("returncode") != 0 or installation.get("stderr") != ""
            or failed.get("returncode") != 1 or failed.get("stdout") != ""
            or "PermissionError" not in failed.get("stderr", "")):
        raise RuntimeError("retained original path-serialization failure evidence differs")
    installed = json.loads(installation["stdout"])
    members = [dict(name=original.NAME, bytes=8103), dict(name="binding.json", bytes=2073)]
    if installed != dict(state="NEW_SCALAR_COMPARISON_MEMBERS_INSTALLED_ONLY", installed=members):
        raise RuntimeError("retained original two-member installation report differs")
    return dict(targets=[
        dict(key="intended_absolute_snapshot", role="snapshot", path=absolute_snapshot),
        dict(key="intended_absolute_output", role="output", path=absolute_output),
        dict(key="sent_literal_snapshot", role="snapshot", path=intent["snapshot"]),
        dict(key="sent_literal_output", role="output", path=intent["output"])], members=members)


def reconcile():
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError("canonical project cwd required")
    scope = exact_scope()
    save("intent", dict(state="NEW_EXACT_PATH_READ_ONLY_SCOPE_CONSUMED_BEFORE_SESSION", scope=scope,
        original_preparation=str(ORIGINAL_BASE) + ".preparation_intent.json",
        scientific_execution=False, installation_or_continuation_authorized=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with original.access.KeyObservationSession(keys) as session:
        command = original.access.transport.python_command(SOURCE, json.dumps(scope),
            environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.login(command, timeout=45)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
            stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > MAX_RESPONSE_BYTES:
            raise RuntimeError("selected exact-path request incomplete; no later request or replay")
        observed = json.loads(reply.stdout)
    expected_keys = [target["key"] for target in scope["targets"]]
    if ((observed.get("state"), observed.get("host"), observed.get("uid"), observed.get("gid")) != (
            "EXACT_A_PREPARATION_PATH_METADATA_ONLY", "zndx", 1004, 1008)
            or observed.get("capture_complete") is not True or sorted(observed.get("paths", {})) != sorted(expected_keys)
            or any(observed.get(key) is not False for key in ("directory_scan_performed", "file_contents_read",
                "arrays_or_scientific_payloads_read", "filesystem_modified", "scientific_execution",
                "installation_or_continuation_authorized"))):
        raise RuntimeError("retained exact-path metadata scope incomplete; stop without continuation")
    for target in scope["targets"]:
        if observed["paths"][target["key"]].get("requested") != target["path"]:
            raise RuntimeError("retained literal or intended path differs")
    return dict(state="NEW_EXACT_A_PATH_RECONCILIATION_OBSERVED_ONLY", evidence=str(BASE) + ".result.json",
        observed_paths=observed["paths"], login_cwd=observed["login_cwd"],
        historical_login_cwd_was_not_recorded=True, no_path_absence_assumed_before_capture=True,
        filesystem_modified=False, scientific_execution=False, upper_submitted=False,
        installation_or_continuation_authorized=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="LOCAL_EXACT_A_PATH_SCOPE_ONLY", scope=exact_scope(), remote_requests=0,
            installation_or_continuation_authorized=False), sort_keys=True))
        return 0
    code = 2
    try:
        report = reconcile()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_NO_FURTHER_REMOTE_OR_REPLAY", error_type=type(exc).__name__, error=str(exc),
            filesystem_modified=False, scientific_execution=False, installation_or_continuation_authorized=False)
    finally:
        for name in original.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
