"""One small, new-purpose inventory read for the two roll-forward analyses.

No graph, array, prediction, validation or future file is opened.  This is not
the retired accepted-science readback or any credential-loading observer.
"""
from __future__ import annotations

import datetime
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import (
    KEY_LABELS, PASSWORD_ENVIRONMENTS, KeyObservationSession, transport,
)

ROOT = Path(__file__).resolve().parents[2]
INTENT = ROOT / "logs/rollforward_training_inventory_20261015_r1.intent.json"
OUTPUT = ROOT / "logs/rollforward_training_inventory_20261015_r1.json"
REMOTE = r'''
import json, os, socket
from pathlib import Path
root=Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data")
if (os.getuid(),os.getgid())!=(1004,1008):
    raise RuntimeError("project account differs")
report={"purpose":"NEW_ROLLFORWARD_TRAINING_INPUT_BINDING_ONLY","host":socket.gethostname(),"uid":os.getuid(),"gid":os.getgid(),"root":str(root),"directories":[],"metadata":[],"array_or_scientific_data_opened":False}
for directory in sorted(root.iterdir()):
    name=directory.name.lower()
    if not directory.is_dir() or not any(s in name for s in ("pems","simbench")):
        continue
    if any(s in name for s in ("prediction","transformer","service","resample","guidance")):
        continue
    if not any(s in name for s in ("graph","boundary","raw")):
        continue
    report["directories"].append(str(directory))
    # Only metadata at the bundle root and the explicitly named training view.
    for path in (directory/"inventory.json",directory/"manifest.json",directory/"training_graph_input/manifest.json"):
        if path.is_file():
            size=path.stat().st_size
            if size>262144:
                report["metadata"].append({"path":str(path),"state":"TOO_LARGE_NOT_READ","bytes":size})
                continue
            with path.open("rb") as stream:
                raw=stream.read(262145)
            if len(raw)>262144:
                raise RuntimeError("small metadata limit exceeded")
            report["metadata"].append({"path":str(path),"bytes":len(raw),"json":json.loads(raw)})
    if len(report["directories"])>12:
        raise RuntimeError("fixed training scope unexpectedly broad")
print(json.dumps(report,sort_keys=True))
'''


def main():
    if Path.cwd().resolve() != ROOT:
        raise ValueError("canonical repository cwd required")
    with INTENT.open("x", encoding="utf-8") as stream:
        json.dump({"state":"CONSUMED_BEFORE_SESSION", "purpose":"NEW_TRAINING_ROLLFORWARD_INPUT_BINDING",
                   "created_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat()}, stream)
    code, report = 2, {"state":"HOLD_NO_REPLAY", "scientific_computation":False}
    try:
        identities={label:Path("C:/Users/Liang/.ssh/id_ed25519") for label in KEY_LABELS}
        with KeyObservationSession(identities) as session:
            report["selected_gateway"]=session.selected_gateway
            reply=session.login(transport.python_command(REMOTE,environment={"PYTHONDONTWRITEBYTECODE":"1"}),timeout=60)
            report.update(remote_stdout=reply.stdout,remote_stderr=reply.stderr,remote_returncode=reply.returncode)
            # Persist the original Result before attempting local JSON parsing.
            with OUTPUT.open("x",encoding="utf-8") as stream:
                json.dump(report,stream,ensure_ascii=False,indent=2)
            if reply.returncode or reply.stderr:
                raise RuntimeError("small inventory capture incomplete; no further remote request")
            parsed=json.loads(reply.stdout)
            if (parsed.get("uid"),parsed.get("gid"),parsed.get("array_or_scientific_data_opened"))!=(1004,1008,False):
                raise RuntimeError("small inventory scope differs")
            print(json.dumps({"state":"CAPTURED_TRAINING_METADATA_ONLY","directories":parsed["directories"],
                              "metadata_count":len(parsed["metadata"]),"retained_result":str(OUTPUT)},ensure_ascii=False))
            code=0
    except Exception as exc:
        if not OUTPUT.exists():
            with OUTPUT.open("x",encoding="utf-8") as stream:
                json.dump(dict(report,error_type=type(exc).__name__,error=str(exc)),stream,indent=2)
        print(json.dumps({"state":"HOLD_NO_REPLAY","error_type":type(exc).__name__,"error":str(exc)}))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name,None)
    return code


if __name__=="__main__":
    raise SystemExit(main())
