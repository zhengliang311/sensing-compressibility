"""Independent Round 11 offline checks for 695cc448b54890debad8c77cb7b01d7326d6a2fd.

Run in a clean pinned checkout with the v2 test dependencies:
    python Round11_TierW_Checks.py --repo . --zip round11_phase2d_closure_receipts.zip
The --zip argument is optional. No source edits, external fetches, data mounts, or
production grants. A successful exit reproduces this review, including the two
remaining release issues. It does not authorize opening data.
"""

import argparse
import csv
import io
import json
import os
import runpy
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

if not __debug__:
    raise RuntimeError("Please enable assertions")
sys.dont_write_bytecode = True
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[k] = "1"
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--repo", type=Path, default=Path("."))
ap.add_argument("--zip", type=Path)
args = ap.parse_args()
root = args.repo.resolve()
sys.path.insert(0, str(root))
batch = "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/"
results = root / batch / "results"
# SHA-256 of the pinned repository files. For checkouts with automatic CRLF
# conversion only the local text copy is normalized before comparison.
ARCHIVE = [
    "configs/phase2d_e1_australia_spec.json",
    "configs/phase2d_exposure_registry.json",
    "docs/phase2d_e1_australia_preregistration_v1.md",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/02_codex_audit.md",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/04_codex_closure_audit.md",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/check_e1_spec_receipt.json",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/check_registry_receipt.json",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/linux_py310_full_pytest_v3.txt",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/posix_physical_isolation_receipt.json",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/stage3b_primary_adapter_parity_receipt_r11_v3.json",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/t49964_scheduleurm_summary.json",
]
PINS = {
    "configs/phase2d_e1_australia_spec.json": "90e2091661a7e849d38a4876304850aeed25ed050ce11283c7837c5a24942bcc",
    "configs/phase2d_exposure_registry.json": "084651dfe74b885916fc72d2d78048c8fe2ff05eecc13cc1cad088cf9c10e37c",
    "docs/phase2d_e1_australia_preregistration_v1.md": "0c878b555dce9751e6a77c4a80c51698ba6d69f8e8b5e8b0505b6e69d23d1903",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/02_codex_audit.md": "71e236421a581c1774005bc8e0dcb893751ce7c4ecca2b454be6ebce5f22d056",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/04_codex_closure_audit.md": "1b1014d8f0babab63f80c7093ecbad66778b7dd00b9f306b937b554d5cadd738",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/check_e1_spec_receipt.json": "97fb0c56bac92ae8a58a9070cfa627089def0f26d8270e5fba1e48f7a8bcf06e",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/check_registry_receipt.json": "dae5621a7d8cd9f6f74c0087a499b792375c5cc39cac4071b0d46a7a3504ec53",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/linux_py310_full_pytest_v3.txt": "7389a24d088920079c2e8c4f262225be1a17fb22b5baf105f294e94d5be1affc",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/posix_physical_isolation_receipt.json": "d67c7e9ea1b2e034bd98d8805ee4eb68b986e003690405539263b62144603bbf",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/stage3b_primary_adapter_parity_receipt_r11_v3.json": "c59c649722953b1884585005bb1b71c179a4a8324e89f393259579bbadfda9ea",
    "workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/t49964_scheduleurm_summary.json": "f4bf896388bf03082089198704330c01c0a78a9d623f80c92bc6050212cb8cd5",
    "sensingcompress/v2/phase2d_runner.py": "a92c83fd4fdca5b2663c7be48b5de0b8dca5b917d4415c22d1a130c6c2c929fb",
    "sensingcompress/v2/phase2d_registry.py": "26f78ddc41a2981912138d6f8ffa543882d8b23f7f9f24d983c732c25a3ffc54",
    "sensingcompress/v2/phase2d_e1_harness.py": "cbad509cc1f73a73edb58a084cf8005f02f61c76c436f003209d7c26a73dad84",
    "sensingcompress/v2/phase2d_adapter.py": "0f894804faacfe36f8d23ed9e1ef799cb3de0316349ce5c94e000a93d449a023",
    "scripts/v2/run_phase2d_e1_runner.py": "3d2e4471031cd31a2fc777a0b19cc8543986700a4d33546ba69bb750349a6a11",
    "scripts/v2/verify_phase2d_preregistration.py": "f026ddf578fa27f549cbecfe277f68fd48a3dee43e76992c728210b4beabe4bd",
    "tests/test_v2_phase2d_protocol.py": "89957607b4c98a094d7270a8fb7f51b10f5144c0aaaa3b2c40291ebce4845895",
    "tests/test_v2_phase2d_runner_rehearsal.py": "79de626161bac2813bd5cc15db4c30eecff355151a874fb00532154c82733500",
    "tests/test_v2_phase2d_registry.py": "510faf81b03bde4f5e178cd809b641373797057788f23736e3c42348ee958843",
}

for name, digest in PINS.items():
    data = (root / name).read_bytes().replace(b"\r\n", b"\n")
    assert sha256(data).hexdigest() == digest, name
if args.zip:
    with ZipFile(args.zip) as z:
        assert sorted(z.namelist()) == ARCHIVE
        for name in ARCHIVE:
            assert sha256(z.read(name)).hexdigest() == PINS[name], name
    print("Exact R11 ZIP files", len(ARCHIVE))
print("Pinned files matched", len(PINS))

import networkx as nx
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from scripts.v2 import verify_phase2d_preregistration as cli
from sensingcompress.v2 import phase2d_adapter as adapter
from sensingcompress.v2 import phase2d_e1_harness as e1
from sensingcompress.v2 import phase2d_runner as runner
from sensingcompress.v2 import scaling_protocol as sc


def read(name):
    return json.loads((results / name).read_text(encoding="utf-8"))


def reject(call, *args, **kwargs):
    try:
        call(*args, **kwargs)
    except ValueError as exc:
        return str(exc)
    raise AssertionError("Expected ValueError")


archived_spec = read("check_e1_spec_receipt.json")
assert cli.check_e1_spec() == archived_spec and archived_spec["access"] == "sealed"
assert runner.registry.check_registry(
    cli.REGISTRY, expected_registry_sha256=cli.REGISTRY_SHA256
) == read("check_registry_receipt.json")
parity = read("stage3b_primary_adapter_parity_receipt_r11_v3.json")
os_proof = read("posix_physical_isolation_receipt.json")
iso = os_proof["physical_isolation"]
assert sc.canonical_sha256(iso) == os_proof["physical_isolation_receipt_sha256"]
assert os_proof["negative_readable_eval_rejected"] and not iso["can_read_outcomes"]
assert iso["uid"] == iso["euid"] == iso["gid"] == 1000
assert {r["status"] for r in iso["inaccessible_path_probes"]} == {
    "absent",
    "permission_denied",
}
assert any(
    r.get("errno") == 13 and r.get("mode_octal") == "0o0"
    for r in iso["inaccessible_path_probes"]
)
sched = read("t49964_scheduleurm_summary.json")
assert (
    sched["git_head_verified"]
    == os_proof["git_head"]
    == "765c27cceb02ee813fa0f387e933b71a85b3748d"
)
assert sched["pytest_passed"] == 472 and sched["exit_code"] == 0
assert "472 passed" in (results / "linux_py310_full_pytest_v3.txt").read_text()
assert (
    parity["freeze_sha256"]
    == os_proof["stage3b_freeze_sha256"]
    == adapter.STAGE3B_FREEZE_SHA256
)
assert parity["is_production_primary_freeze"] and parity["npz_files_opened"] == 0
assert parity["n_model_target_pairs"] == 1800 and parity["max_abs_error"] == 0
assert len(parity["max_abs_error_by_field"]) == 5 and not any(
    parity["max_abs_error_by_field"].values()
)
print(
    "Receipt evidence, not a production replay",
    sched["task_id"],
    sc.canonical_sha256(iso),
)

# Recreate the original two decision reversals from the R11 fixtures.
t = runpy.run_path(str(root / "tests/test_v2_phase2d_protocol.py"))
f, obs = t["_transfer"]()
for p in f["predictions"]:
    if (p["metric"], p["placement"], p["rotation"]) == ("physical", "P2_phys", 0):
        grid = p["effective_budgets"]
        low = 1e-6
        log = np.log(np.maximum(np.r_[low, np.zeros(len(grid) - 1), 1 - low], 1e-300))
        p["models"]["path_a"] = {
            "achievability": low,
            "log_probabilities": log.tolist(),
            "central_90_interval": adapter.discrete_central_interval(log, grid),
        }
f = t["_reseal"](f)
before = t["_score_l1"](f, obs)
assert (
    not before["passed"]
    and sum(r["scored"] for r in before["variables"].values()) == 108
)
for var in e1.VARIABLES:
    obs[var, "physical", "P2_phys", 0]["errors"][0] = 0.1
failure = reject(t["_score_l1"], f, obs)
assert "zero-anchor" in failure
print(
    "Level 1 unchanged adverse loss",
    before["macro"]["path_a"][0],
    "malformed anchors rejected",
    failure,
)
f, obs = t["_g3"]()
for capacity in (270, 300):
    grid = sc.canonical_budget_grid(capacity)["effective_budgets"]
    for field in obs.values():
        for block in field.values():
            block.update(
                budgets=grid,
                curves={
                    m: [0.65 if b <= 150 else 0.15 if b <= 189 else 0.10 for b in grid]
                    for m in e1.G3["layouts"]
                },
            )
    if capacity == 270:
        before = t["_score_g3"](f, obs)
        rows = [r["full"][e1.G3["method"]] for r in before["variables"].values()]
        assert sum(r["false_feasible"] for r in rows) == 324
        assert sum(r["declarations"] for r in rows) == 3888 and not before["passed"]
    else:
        assert "budget" in reject(t["_score_g3"], f, obs)
print("G3 baseline failed 324/3888, wrong grid rejected")
f, obs = t["_g3"]()
checks = 0
for var, blocks in obs.items():
    for window, block in blocks.items():
        e1._realized_g3_curves(block, window, f[var])
        for key in block:
            bad = block.copy()
            bad.pop(key)
            reject(e1._realized_g3_curves, bad, window, f[var])
            checks += 1
        for key, value in {
            "rotation": 1,
            "variable": "other",
            "training_scale": 3.0,
            "budgets": grid,
            "installation_prefix_sha256": {},
        }.items():
            reject(e1._realized_g3_curves, {**block, key: value}, window, f[var])
            checks += 1
assert checks == 1710
print("Independent G3 missing and mutated metadata rejections", checks)

# Only the pure Dispatch.verify decision is probed. Use a hypothetical verifier
# return for a future, correctly re-pinned administrative access value. We
# never create an authorization, enter either stage or supply a real input.
head = subprocess.check_output(
    ["git", "rev-parse", "HEAD"], cwd=root, text=True
).strip()
with TemporaryDirectory() as name:
    tmp = Path(name)
    table = {}
    for access in ("sealed", "tier1a_train_only", "unknown"):
        for role in ("train", "eval"):
            job = runner.Dispatch(
                role,
                runner.UNIT,
                "fixture",
                "x",
                head,
                runner.environment(),
                tmp / "j",
                None,
                tmp / "i",
                "a" * 64,
                tmp / "o",
            )
            with patch.object(
                cli, "check_e1_spec", return_value={**archived_spec, "access": access}
            ):
                try:
                    job.verify(role)
                    table[access, role] = "admitted at dispatch"
                except ValueError as exc:
                    assert "SEALED" in str(exc)
                    table[access, role] = "denied"
    print("Observed dispatch-only truth table", table)
    assert all(table["sealed", r] == "denied" for r in ("train", "eval"))
    assert all(
        table[a, r] == "admitted at dispatch"
        for a in ("tier1a_train_only", "unknown")
        for r in ("train", "eval")
    )
    assert not list(tmp.iterdir())
    absent_proof = runner._verify_train_physical_isolation(tmp, ())
    assert (
        absent_proof["all_probed_paths_inaccessible"]
        and not absent_proof["os_permission_denied_verified"]
    )
    print("Empty isolation list returns all_probed_paths_inaccessible=True")
    if os.name == "posix" and os.geteuid() != 0:
        train = tmp / "empty_train"
        train.mkdir()
        sentinel = tmp / "inert_sentinel"
        sentinel.mkdir()
        assert "read access" in reject(
            runner._verify_train_physical_isolation, train, [sentinel]
        )
        try:
            sentinel.chmod(0)
            posix = runner._verify_train_physical_isolation(
                train, [sentinel, tmp / "absent"]
            )
            assert (
                posix["os_permission_denied_verified"]
                and posix["inaccessible_path_probes"][0]["errno"] == 13
            )
            print(
                "Local inert sentinel and absent path",
                [p["status"] for p in posix["inaccessible_path_probes"]],
            )
        finally:
            sentinel.chmod(0o700)

# Exercise the byte-to-row reader, not only the post-dictionary validator.
raw = {
    "Station_ID": "AS000000001",
    "Longitude": 132,
    "Latitude": -25,
    "DATE": "2018-01-01T00:00:00Z",
    "temperature": 5,
    "sea_level_pressure": 1000,
    "wind_speed": 3,
}
for col in ("temperature", "sea_level_pressure", "wind_speed"):
    for attr, default in zip(
        (
            "Report_Type",
            "Quality_Code",
            "Source_Station_ID",
            "Source_Code",
            "Measurement_Code",
        ),
        ("FM12", "0", "synthetic", "1", ""),
    ):
        raw[col + "_" + attr] = default
catalog = [
    {
        "station_id": raw["Station_ID"],
        "physical_site_id": "site",
        "country": "AU",
        "mobile": False,
        "offshore": False,
        "platform": "land",
        "latitude": -25,
        "longitude": 132,
    }
]


def align(rows):
    norm = [e1.normalize_ghcnh_v110_row(x) for x in rows]
    return e1.align_reports(catalog, norm)["site"][0]


assert np.array_equal(align([raw]), [1000, 5, 3])
reject(align, [dict(raw, LONGITUDE=145)])
reject(align, [{k: v for k, v in raw.items() if k != "wind_speed_Measurement_Code"}])
reject(align, [raw, dict(raw, temperature_Source_Station_ID="other")])
reject(
    align,
    [
        dict(raw, temperature_Quality_Code="3"),
        dict(raw, temperature=-5, temperature_Quality_Code="3"),
    ],
)
print("Four prior raw input counterexamples correctly rejected")


def decode(kind, columns, values):
    if kind == "psv":
        stream = io.StringIO()
        csv.writer(stream, delimiter="|").writerows([columns, values])
        payload = stream.getvalue().encode()
    else:
        stream = io.BytesIO()
        pq.write_table(
            pa.Table.from_arrays([pa.array([v]) for v in values], names=columns), stream
        )
        payload = stream.getvalue()
    # Rehash the exact malformed bytes and pass them through the actual
    # station, timestamp, coordinate and extent checks in _reports as well.
    filename = "GHCNh_AS000000001_2018." + kind
    entry = {
        "filename": filename,
        "source_sha256": sha256(payload).hexdigest(),
        "min_ts": raw["DATE"],
        "max_ts": raw["DATE"],
    }
    key = (raw["Station_ID"], 2018)
    assert runner._STATION_YEAR.fullmatch(filename)
    with TemporaryDirectory() as name:
        (Path(name) / filename).write_bytes(payload)
        reports = runner._reports(
            Path(name), key, entry, "train", 1, *e1._station_index(catalog)
        )
        result = e1.align_reports(catalog, list(reports))["site"][0]
    assert np.array_equal(result, align(runner._records(payload, filename)))
    return result


columns, values = list(raw), list(raw.values())
for kind in ("psv", "parquet"):
    assert decode(kind, columns, values)[1] == 5
    changed = decode(kind, columns + ["temperature"], values + [40])
    assert changed[1] == 40
    assert decode(kind, ["Station_ID"] + columns, ["AA000000001"] + values)[1] == 5
    print(
        kind,
        "duplicate temperature 5 and 40 collapsed to",
        changed[1],
        "duplicate station accepted",
    )
assert decode("psv", columns, values[:-1])[1] == 5
print("PSV one field short accepted")

# Synthetic geometry from the full rehearsal. Count a conservative upper bound
# before any degree or connectivity constraint. Check all registered new draws.
names = {
    f"p{i:04d}": (
        121 + 1.25 * ((i - 1) % 20) + 0.025 * np.sin(i),
        -30 + 0.5 * ((i - 1) // 20) + 0.025 * np.cos(i),
    )
    for i in range(1, 301)
}
order = e1._spatial_order(names)
coords = [names[s] for s in order]
d = e1.haversine_km_matrix(coords)
w = e1.build_8nn_geodesic_graph(order, coords)
degree = (w > 0).sum(1)


def cc(w):
    return {frozenset(c) for c in nx.connected_components(nx.from_numpy_array(w))}


change = []
deltas = []
strengths = []
for seed in e1.SPEC["spatial_graph"]["seeds"]:
    x = e1.component_degree_nonspatial_rewire(w, d, seed)
    r = x["adjacency"]
    assert r is not None
    assert np.array_equal((r > 0).sum(1), degree)
    assert cc(r) == cc(w)
    assert np.array_equal(np.sort(r[r > 0]), np.sort(w[w > 0]))
    change.append(1 - np.count_nonzero(r[w > 0]) / np.count_nonzero(w))
    deltas.append([np.median(d[r > 0]), np.max(d[r > 0])])
    strengths.append(np.abs(r.sum(1) - w.sum(1)).max())
print(
    "n, m",
    len(w),
    np.count_nonzero(w) // 2,
    "degree",
    degree.min(),
    degree.max(),
    "change",
    min(change),
    np.mean(change),
    max(change),
    "median,max distances before",
    np.median(d[w > 0]),
    np.max(d[w > 0]),
    "after",
    np.mean(deltas, axis=0),
    "strength delta mean max",
    np.mean(strengths),
)
assert len(change) == 25 and min(change) >= 0.8
edges = np.sort(d[np.triu(w > 0, 1)])
nonedges = d[np.triu(w == 0, 1)]
bins = np.array_split(edges, 5)
counts = [int(np.count_nonzero((nonedges >= b[0]) & (nonedges <= b[-1]))) for b in bins]
bound = sum(min(len(b), n) for b, n in zip(bins, counts, strict=True))
print(
    "Eligible original nonedges by distance bin",
    counts,
    "upper bound",
    bound,
    "/",
    len(edges),
)
assert bound == 291 and len(edges) == 1340
# Edge support under a deliberately extreme, uneven synthetic density.
coords = [(130 + 0.006 * (i % 20), -25 + 0.005 * (i // 20)) for i in range(299)] + [
    (131.0, -25.0)
]
w = e1.build_8nn_geodesic_graph(order, coords)
assert np.count_nonzero(w[-1]) == 0
print("Uneven stress geometry: final site has zero numerically positive edges")
print("Reproduction complete. No production access.")
