"""Offline evidence checks for the Round 12 release and synthetic staging caveats.

Run with Python 3.10+ and the v2 test dependencies in a non-root Linux fixture.
  python Round12_TierW_Probes.py --repo . --zip round12_tier1a_gate_closure_receipts.zip
The repo may be the pinned implementation or handoff. No station objects,
inventory access, network, scheduler requests, or real stage grants are needed.
The Arrow probe reports behavior at the installed version. It is not a census.
"""

import argparse
import json
import os
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

if not __debug__:
    raise RuntimeError("Run with assertions enabled.")
sys.dont_write_bytecode = True
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--repo", type=Path, default=Path("."))
parser.add_argument("--zip", type=Path, required=True)
args = parser.parse_args()
root = args.repo.resolve()
sys.path.insert(0, str(root))
from tests.test_v2_phase2d_runner_rehearsal import (
    _physical_row,
    _station,
    e1,
    pa,
    pq,
    runner,
)

batch = "workflow/03_diagnosis/batch_012_phase2d_tier1a_gate_closure/"
with ZipFile(args.zip) as z:
    names = z.namelist()
    assert len(names) == len(set(names)) == 8
    assert all(n.startswith(batch) and ".." not in Path(n).parts for n in names)
    archived = {n: z.read(n) for n in names}
    for name, data in archived.items():
        if (root / name).is_file():
            assert (root / name).read_bytes().replace(b"\r\n", b"\n") == data, name


def receipt(filename):
    return json.loads(archived[batch + "results/" + filename])


pin = runner.pins
assert pin.check_e1_spec() == receipt("check_e1_spec_receipt.json")
assert pin.check_e1_spec()["access"] == "sealed"
assert runner.registry.check_registry(
    pin.REGISTRY, expected_registry_sha256=pin.REGISTRY_SHA256
) == receipt("check_registry_receipt.json")
iso = receipt("posix_strict_isolation_and_grant_receipt_r12.json")
proof = iso["physical_isolation"]
assert runner.sc.canonical_sha256(proof) == iso["physical_isolation_receipt_sha256"]
assert (
    iso["tier1a_grant_denied_eval_before_journal"]
    and iso["writable_train_dir_denied_under_strict_posix"]
)
assert (
    proof["euid"] == 1000
    and proof["os_permission_denied_verified"]
    and proof["train_dir_readonly_verified"]
)
assert {x["status"] for x in proof["inaccessible_path_probes"]} == {
    "absent",
    "permission_denied",
}
assert any(x.get("errno") == 13 for x in proof["inaccessible_path_probes"])
job = receipt("t49976_scheduleurm_summary.json")
assert (
    job["git_head_verified"]
    == iso["git_head"]
    == "22cea1e60c60847fdbf8e40b478050bca3a67b71"
)
assert (
    job["node"] == "gpu2" and job["exit_code"] == 0 and job["data_access"] == "sealed"
)
assert (
    job["pytest_passed"] == 564
    and b"564 passed in 651.66s"
    in archived[batch + "results/linux_py310_full_pytest_r12.txt"]
)
parity = receipt("stage3b_primary_adapter_parity_receipt_r12.json")
assert (
    parity["freeze_sha256"]
    == iso["stage3b_freeze_sha256"]
    == runner.STAGE3B_FREEZE_SHA256
)
assert parity["n_model_target_pairs"] == 1800 and parity["is_production_primary_freeze"]
assert parity["npz_files_opened"] == parity["max_abs_error"] == 0
assert len(parity["max_abs_error_by_field"]) == 5 and not any(
    parity["max_abs_error_by_field"].values()
)
print("Receipt checks passed. Production suite was not rerun.")
print("PyArrow", pa.__version__)
with TemporaryDirectory() as directory:
    folder = Path(directory)
    train = folder / "train"
    train.mkdir()
    station = "AS000000001"
    path = train / f"GHCNh_{station}_2018.parquet"
    catalog = [_station(station_id=station)]
    row = _physical_row()
    types = [pa.float64(), pa.binary(), pa.dictionary(pa.int32(), pa.binary())]
    if hasattr(pa, "binary_view"):
        types.append(pa.binary_view())
    for dtype in types:
        fields = {k: pa.array([v]) for k, v in row.items() if k != "LONGITUDE"}
        fields["Longitude"] = pa.array(
            [132.0 if dtype == pa.float64() else b"132"], type=dtype
        )
        pq.write_table(pa.table(fields), path)
        read_type = pq.ParquetFile(path).schema_arrow.field("Longitude").type
        time = "2018-01-01T00:00:00Z"
        entry = {
            "filename": path.name,
            "source_sha256": sha256(path.read_bytes()).hexdigest(),
            "min_ts": time,
            "max_ts": time,
        }
        try:
            rows = list(
                runner._reports(
                    train,
                    (station, 2018),
                    entry,
                    "train",
                    1,
                    *e1._station_index(catalog),
                )
            )
            values = next(iter(e1.align_reports(catalog, rows).values()))[0].tolist()
        except ValueError as error:
            print(read_type, "rejected", str(error))
            assert dtype != pa.float64()
        else:
            print(read_type, "accepted", values)
            assert dtype != pa.binary() and values == [1000.0, 5.0, 3.0]
    if os.name == "posix" and os.geteuid() != 0:
        sentinel = folder / "inert_sentinel"
        sentinel.mkdir()
        try:
            path.chmod(0o600)
            train.chmod(0o555)
            sentinel.chmod(0)
            checks = runner._verify_train_physical_isolation(
                train,
                (sentinel, folder / "absent"),
                require_strict_posix_isolation=True,
            )
            print(
                "Directory read-only flag",
                checks["train_dir_readonly_verified"],
                "child writable",
                os.access(path, os.W_OK),
            )
            path.chmod(0o400)
            assert not os.access(path, os.W_OK)
        finally:
            sentinel.chmod(0o700)
            train.chmod(0o700)
print("Offline probes complete. No production authorization issued by this script.")
