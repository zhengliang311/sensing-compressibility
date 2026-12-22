"""Read the existing GPU2 wheel and HPC claim before any linked installation."""
import inspect
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provision_stage1_l5_tamu_pandas232_reader_once_20261020_r7 as original

BASE = original.LOCAL / "logs/stage1_l5_tamu_pandas232_reader_reconciliation_20261021_r1"

GATEWAY = r'''
import json,os,pathlib,pwd,socket,sys,urllib.request,zipfile
from email.parser import Parser
name,filename,expected_user=sys.argv[1:4]
if pwd.getpwuid(os.getuid()).pw_name!=expected_user:raise RuntimeError('original GPU2 wheel account differs')
tool=pathlib.Path.home()/'scheduleurm_offline_readers'/name;path=tool/filename
if not tool.is_dir() or not (tool/'intent.json').is_file():raise RuntimeError('original GPU2 download claim absent')
if (tool/'intent.json').stat().st_size>4096:raise RuntimeError('original GPU2 intent oversized')
intent=json.loads((tool/'intent.json').read_text())
if intent!={'state':'CONSUMED_BEFORE_OFFICIAL_WHEEL_DOWNLOAD'}:raise RuntimeError('original GPU2 intent differs')
if not path.is_file():raise RuntimeError('original GPU2 wheel absent; no redownload')
with urllib.request.urlopen('https://pypi.org/pypi/pandas/2.3.2/json',timeout=45) as response:raw=response.read(1048577)
if len(raw)>1048576:raise RuntimeError('official release metadata oversized')
binding=official_wheel(json.loads(raw))
if path.stat().st_size!=binding['bytes']:raise RuntimeError('existing GPU2 wheel size differs; no redownload')
with zipfile.ZipFile(path) as package:
    members={}
    for name in ('METADATA','WHEEL'):
        member='pandas-2.3.2.dist-info/'+name
        if package.getinfo(member).file_size>131072:raise RuntimeError('wheel small metadata oversized')
        members[name]=Parser().parsestr(package.read(member).decode('utf-8'))
metadata,wheel=members['METADATA'],members['WHEEL']
if (metadata['Name'],metadata['Version'])!=('pandas','2.3.2'):raise RuntimeError('existing wheel metadata identity differs')
tags=wheel.get_all('Tag',[])
if not {'cp310-cp310-manylinux_2_17_x86_64','cp310-cp310-manylinux2014_x86_64'}.issubset(set(tags)):raise RuntimeError('existing wheel tags differ')
print(json.dumps(dict(state='ORIGINAL_GPU2_WHEEL_RECONCILED_ONLY',path=str(path),binding=binding,
    gateway_host=socket.gethostname().split('.')[0],gateway_user=pwd.getpwuid(os.getuid()).pw_name,
    original_intent=intent,download_record_present=(tool/'download.json').exists(),
    metadata=dict(name=metadata['Name'],version=metadata['Version'],requires_python=metadata['Requires-Python'],requires_dist=metadata.get_all('Requires-Dist',[]),tags=tags),
    archive_relay=False,installation=False,new_hashes_computed=False),sort_keys=True))
'''

HPC = r'''
import json,os,pathlib,socket,sys
tool=pathlib.Path(sys.argv[1]);archive=pathlib.Path(sys.argv[2])
if (socket.gethostname().split('.')[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('reader reconciliation HPC account differs')
if not tool.is_dir() or not (tool/'intent.json').is_file() or not (tool/'archives').is_dir():raise RuntimeError('original HPC claim absent')
if (tool/'intent.json').stat().st_size>4096:raise RuntimeError('original HPC intent oversized')
intent=json.loads((tool/'intent.json').read_text())
if intent!={'state':'CONSUMED_BEFORE_READER_DOWNLOAD','shared_environment_modified':False}:raise RuntimeError('original HPC intent differs')
entries=sorted(item.name for item in tool.iterdir());archive_entries=sorted(item.name for item in (tool/'archives').iterdir())
if len(entries)>16 or len(archive_entries)>4:raise RuntimeError('reader claim contains unexpected occupancy')
occupied={name:(tool/name).exists() for name in ('site','actual_wheel_metadata.json','install.stdout.log','install.stderr.log','installation.json','READY.json')}
print(json.dumps(dict(state='ORIGINAL_HPC_READER_CLAIM_RECONCILED_ONLY',host='zndx',uid=1004,gid=1008,
    tool=str(tool),target=str(tool/'site'),original_intent=intent,tool_entries=entries,archive_entries=archive_entries,
    archive_present=archive.exists(),occupied=occupied,filesystem_writes=False,source_cache_read=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("linked reader reconciliation incomplete; no later request/reconnect/replay")
    return json.loads(reply.stdout)


def qualify_gateway(gateway):
    if (gateway.get("state"), gateway.get("download_record_present")) != ("ORIGINAL_GPU2_WHEEL_RECONCILED_ONLY", False):
        raise RuntimeError("original gateway download state differs; linked continuation held")
    binding = gateway.get("binding", {})
    if binding.get("filename") != original.WHEEL or not 0 < binding.get("bytes", 0) < 33554432 or not binding.get("url", "").startswith("https://files.pythonhosted.org/"):
        raise RuntimeError("original wheel binding incomplete")


def qualify(gateway, hpc):
    qualify_gateway(gateway)
    if (hpc.get("state"), hpc.get("tool"), hpc.get("target"), hpc.get("archive_present"), hpc.get("tool_entries"), hpc.get("archive_entries")) != (
            "ORIGINAL_HPC_READER_CLAIM_RECONCILED_ONLY", original.TOOL, original.TARGET, False, ["archives", "intent.json"], []):
        raise RuntimeError("original HPC claim is not an unattempted relay/install target")
    if hpc.get("occupied") != {name: False for name in ("site", "actual_wheel_metadata.json", "install.stdout.log", "install.stderr.log", "installation.json", "READY.json")}:
        raise RuntimeError("reader installation may have been attempted; no continuation")
    return dict(state="EXISTING_WHEEL_AND_UNATTEMPTED_TARGET_RECONCILED_ONLY", original_tool=original.TOOL,
        original_target=original.TARGET, gateway=gateway, hpc=hpc, linked_installation_review_required=True,
        new_download=False, archive_relay=False, installation=False, scientific_execution=False, scientific_acceptance=False)


def reconcile(session_factory=None):
    save("intent", dict(state="CONSUMED_BEFORE_RECONCILIATION_SESSION", fixed_gateway="GPU2", original_tool=original.TOOL,
        original_wheel=original.WHEEL, scope="ONE_GATEWAY_METADATA_REQUEST_THEN_ONE_HPC_CLAIM_METADATA_REQUEST", filesystem_writes=False,
        archive_contents_local=False, new_download=False, installation=False, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    factory = session_factory or (lambda: original.shared.KeyObservationSession(keys))
    with factory() as session:
        if session.selected_gateway != "GPU2":
            raise RuntimeError("original wheel is on GPU2; no remote request through another gateway")
        user = next(row[4] for row in original.shared.transport.JUMP_GATEWAYS if row[0] == "GPU2")
        source = "WHEEL=" + repr(original.WHEEL) + "\n" + inspect.getsource(original.official_wheel) + GATEWAY
        gateway = retain("gateway", original.gateway_call(session, original.python_command(source, original.NAME, original.WHEEL, user, python="python3")), session.selected_gateway)
        qualify_gateway(gateway)
        hpc = retain("hpc", session.login(original.python_command(HPC, original.TOOL, original.ARCHIVE)), session.selected_gateway)
        report = qualify(gateway, hpc)
    save("report", report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--reconcile"] or Path.cwd().resolve() != original.LOCAL.resolve():
            raise RuntimeError("canonical cwd and explicit reconcile required")
        report = reconcile(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_LINKED_READER_RECONCILIATION_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in original.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
