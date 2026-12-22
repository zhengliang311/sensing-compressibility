"""Fixed small-metadata observation source; no Session or local execution entry.

The coordinating caller retains Result.stdout/stderr/returncode before parsing.
This new scope reads only the not-yet-bound validation/guidance JSON inputs and
nonrecursive names under the two recorded project parents. It never reads the
accepted training manifest, graph inventory, arrays, logs or future contents.
"""

REMOTE_SOURCE = r'''
import json
import os
from pathlib import Path
import socket
import sys

ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
MAX_JSON_BYTES = 65536
MAX_PARENT_ENTRIES = 256
MAX_CANDIDATES = 8
MAX_OUTPUT_BYTES = 65536
report = {
    "purpose": "NEW_SIMBENCH_L0_SERVICE_FILE_BINDING_METADATA_ONLY",
    "host": socket.gethostname().split(".")[0],
    "uid": os.getuid(), "gid": os.getgid(),
    "metadata": [], "parents": [],
    "arrays_or_graphs_opened": False, "future_opened": False,
}

def small_json(path):
    if not path.is_file():
        return {"path": str(path), "exists": False}
    size = path.stat().st_size
    if size > MAX_JSON_BYTES:
        raise RuntimeError("required JSON exceeds the unchanged 64KiB limit: " + str(path))
    raw = path.read_bytes()
    if len(raw) != size or len(raw) > MAX_JSON_BYTES:
        raise RuntimeError("required small JSON size changed: " + str(path))
    value = json.loads(raw)
    if type(value) is not dict:
        raise RuntimeError("required small JSON is not an object: " + str(path))
    return {"path": str(path), "exists": True, "bytes": len(raw), "json": value}

try:
    if (report["host"], report["uid"], report["gid"]) != ("zndx", 1004, 1008):
        raise RuntimeError("established host/UID/GID does not match")
    report["metadata"].append(small_json(
        ROOT / "data/stage2_simbench_power_l0_boundary_v1/validation_visible/manifest.json"
    ))
    candidates = []
    for parent in (ROOT / "data", ROOT / "results"):
        record = {"path": str(parent), "exists": parent.is_dir(), "matching_names": []}
        if record["exists"]:
            with os.scandir(parent) as entries:
                for number, entry in enumerate(entries, 1):
                    if number > MAX_PARENT_ENTRIES:
                        raise RuntimeError("fixed parent listing exceeds 256 entries: " + str(parent))
                    if "simbench" not in entry.name.lower():
                        continue
                    is_directory = entry.is_dir(follow_symlinks=False)
                    record["matching_names"].append({"name": entry.name, "is_directory": is_directory})
                    if is_directory and "guidance" in entry.name.lower():
                        candidates.append(parent / entry.name / "manifest.json")
            record["matching_names"].sort(key=lambda item: item["name"])
        report["parents"].append(record)
    if len(candidates) > MAX_CANDIDATES:
        raise RuntimeError("more than 8 SimBench guidance directories; explicit scope needed")
    for path in sorted(candidates):
        report["metadata"].append(small_json(path))
    report["capture_complete"] = True
    payload = json.dumps(report, allow_nan=False, sort_keys=True)
    if len(payload.encode("utf-8")) > MAX_OUTPUT_BYTES:
        raise RuntimeError("combined metadata exceeds 64KiB; narrower explicit scope needed")
except Exception as exc:
    report["capture_complete"] = False
    report["error"] = str(exc)
    if len(json.dumps(report).encode("utf-8")) > MAX_OUTPUT_BYTES:
        report["metadata"] = [
            {key: value for key, value in record.items() if key != "json"}
            for record in report["metadata"]
        ]
        report["large_combined_json_not_returned"] = True
    print(json.dumps(report, allow_nan=False, sort_keys=True), flush=True)
    sys.exit(2)
print(payload, flush=True)
'''
