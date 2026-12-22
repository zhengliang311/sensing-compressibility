"""One new stat-only request for six fixed EEA CSVs and two conflict details."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1b_eea_conflict_subset_visibility_20261022_r1"
SOURCE = r'''
import json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('EEA subset visibility account differs')
declared=json.loads(sys.argv[1]);records=[]
for item in declared:
    path=pathlib.Path(item['path']);present=path.is_file()
    row=dict(item,present=present,bytes=path.stat().st_size if present else None)
    row['ready']=present and row['bytes']>0 and (item['expected_bytes'] is None or row['bytes']==item['expected_bytes'])
    records.append(row)
print(json.dumps(dict(state='EEA_CONFLICT_SUBSET_FIXED_INPUT_STAT_ONLY',host='zndx',uid=1004,gid=1008,
    files=records,all_declared_present_unchanged=all(row['ready'] for row in records),
    csv_details_or_observational_bodies_opened=False,filesystem_writes=False,scientific_execution=False,
    annual_metadata_source_invented=False),sort_keys=True))
'''


def inputs():
    observed = json.loads((LOCAL / "logs/stage1b_expanded_real_sources_metadata_20261020_r7.report.json").read_text(encoding="utf-8"))
    qualification = json.loads((LOCAL / "logs/stage1b_eea_station_conflicts_independent_qualification_20261021_r1.json").read_text(encoding="utf-8"))
    if qualification.get("verdict") != "PASS_TWO_EEA_METADATA_DIAGNOSES_ONLY_TRAINING_AXIS_HELD":
        raise RuntimeError("accepted two-case diagnostic facts required")
    declared = []
    for scope in ("west_central_europe_L1", "europe_L2"):
        case = next(row for row in observed["cases"] if (row["family"], row["view"]) == ("EEA", scope))
        for item in case["metadata"]:
            declared.append(dict(case="eea_" + scope, role=Path(item["path"]).stem.rsplit("_2018_2024_", 1)[-1],
                path=item["path"], expected_bytes=item["bytes"]))
        declared.append(dict(case="eea_" + scope, role="accepted_server_conflict_details",
            path="/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage1b_eea_station_conflicts_20261021_r1__eea_" + scope + "/details.json",
            expected_bytes=None))
    if len(declared) != 8:
        raise RuntimeError("exact six CSV/two details metadata scope differs")
    return declared


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def run():
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError("canonical cwd required")
    declared = inputs()
    save("intent", dict(state="NEW_FIXED_STAT_SCOPE_CONSUMED_BEFORE_SESSION", files=declared,
        accepted_CSV_or_diagnostic_contents_reread=False, observational_bodies_opened=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        reply = session.login(access.transport.python_command(SOURCE, json.dumps(declared),
            environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=35)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 16384:
            raise RuntimeError("EEA selected metadata request incomplete; no later request/replay")
        value = json.loads(reply.stdout)
    if ((value.get("state"), value.get("host"), value.get("uid"), value.get("gid"), value.get("csv_details_or_observational_bodies_opened")) != (
            "EEA_CONFLICT_SUBSET_FIXED_INPUT_STAT_ONLY", "zndx", 1004, 1008, False)
            or [{key: row.get(key) for key in ("case", "role", "path", "expected_bytes")} for row in value.get("files", [])] != declared):
        raise RuntimeError("fixed eight-file EEA subset visibility identity differs")
    save("report", value); return value


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--execute"]:
            raise RuntimeError("explicit new fixed stat scope required")
        report = run(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_EEA_FIXED_VISIBILITY_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
