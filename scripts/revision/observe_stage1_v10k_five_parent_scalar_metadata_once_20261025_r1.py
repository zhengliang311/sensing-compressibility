"""First exact ten historical-parent scalar-file stats; no file contents."""
import json
import os
from pathlib import Path, PurePosixPath
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provision_stage1_l5_tamu_pandas232_reader_once_20261020_r7 as access

BASE = access.LOCAL / "logs/stage1_v10k_five_parent_scalar_metadata_20261025_r1"
MATRIX = access.LOCAL / "configs/stage1_v10k_five_remaining_boundaries_workorder_20261025_r1.json"
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
PARENTS = ((10, "all4_w10_10125_10250"), (12, "all4_w10_10250_10375"),
    (14, "all4_w10_0900_0925"), (16, "all4_w10_080_0825"), (20, "all4_w10_10000_10125"))
MAX_BYTES = 16384
SOURCE = r'''
import json,os,pathlib,socket,stat,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
 raise RuntimeError('fixed scalar metadata login host/account differs')
scope=json.loads(sys.argv[1]);paths=[];complete=True
for item in scope:
 try:
  observed=pathlib.Path(item['path']).stat()
  metadata=dict(exists=True,kind='regular_file' if stat.S_ISREG(observed.st_mode) else 'other',
   bytes=observed.st_size)
 except FileNotFoundError:
  metadata=dict(exists=False,kind=None,bytes=None)
 except OSError as exc:
  metadata=dict(exists=None,kind=None,bytes=None,error_type=type(exc).__name__,errno=exc.errno)
  complete=False
 paths.append(dict(item,metadata=metadata))
 if not complete:break
print(json.dumps(dict(state='FIRST_TEN_PARENT_SCALAR_STATS_ONLY',host='zndx',uid=1004,gid=1008,
 capture_complete=complete,paths=paths,file_contents_read=False,npz_opened=False,
 arrays_read=False,new_hashes=False,directory_scan=False,producer_runtime_import=False,
 filesystem_modified=False,scientific_execution=False),sort_keys=True,allow_nan=False))
'''


def exact_scope():
    matrix = json.loads(MATRIX.read_text(encoding="utf-8"))
    if matrix.get("schema") != "stage1_v10k_five_remaining_boundaries_workorder_20261025_r1":
        raise RuntimeError("named five-boundary matrix required")
    targets = matrix.get("targets", [])
    if [(row["right_sequence"], row["historical_parent"]["prefix"]) for row in targets] != list(PARENTS):
        raise RuntimeError("fixed five-parent order differs")
    scope = []
    base = PurePosixPath(ROOT) / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices"
    for row, (sequence, prefix) in zip(targets, PARENTS):
        for kind in ("json", "npz"):
            path = str(base / (prefix + "." + kind))
            if row["historical_parent"][kind]["path"] != path:
                raise RuntimeError("exact historical scalar metadata path differs")
            scope.append(dict(right_sequence=sequence, role="parent_" + kind, path=path))
    return scope


def qualify(report, scope):
    if ((report.get("state"), report.get("host"), report.get("uid"), report.get("gid")) !=
            ("FIRST_TEN_PARENT_SCALAR_STATS_ONLY", "zndx", 1004, 1008)
            or report.get("capture_complete") is not True
            or len(report.get("paths", [])) != 10
            or any(report.get(key) is not False for key in ("file_contents_read", "npz_opened", "arrays_read",
                "new_hashes", "directory_scan", "producer_runtime_import", "filesystem_modified", "scientific_execution"))):
        raise RuntimeError("first metadata capture incomplete; no further request or replay")
    for expected, observed in zip(scope, report["paths"]):
        if any(observed.get(key) != value for key, value in expected.items()):
            raise RuntimeError("first scalar stat target or order differs")
    regular = all(row["metadata"].get("exists") is True and row["metadata"].get("kind") == "regular_file"
        and type(row["metadata"].get("bytes")) is int and 0 < row["metadata"]["bytes"] <= (
            65536 if row["role"] == "parent_json" else 262144) for row in report["paths"])
    return dict(report, state="FIRST_TEN_PARENT_SCALAR_METADATA_OBSERVED_ONLY",
        bounded_regular_files=regular, scientific_execution_authorized=False,
        next="Source binding may be prepared from these exact observed sizes" if regular else "HOLD missing/nonregular/out-of-existing-reader-bound file",
        historical_npz_hash_or_exact_producer_runtime_required=False)


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def observe():
    scope = exact_scope()
    save("intent", dict(state="FIRST_TEN_PARENT_STATS_CONSUMED_BEFORE_SESSION", scope=scope,
        file_contents_read=False, filesystem_modified=False, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.shared.KeyObservationSession(keys) as session:
        command = access.shared.transport.python_command(SOURCE, json.dumps(scope),
            environment={"PYTHONDONTWRITEBYTECODE": "1"})
        result = session.login(command, timeout=45)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=result.returncode,
            stdout=result.stdout, stderr=result.stderr))
        if result.returncode or result.stderr or len(result.stdout.encode()) > MAX_BYTES:
            raise RuntimeError("selected first stat request incomplete; no later request or replay")
        report = qualify(json.loads(result.stdout), scope)
    save("report", report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--observe-only"] or Path.cwd().resolve() != access.LOCAL.resolve():
            raise RuntimeError("canonical cwd and explicit first metadata-only scope required")
        report = observe(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_FIRST_STATS_NO_FURTHER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save("disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
