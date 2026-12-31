#!/usr/bin/env python3
"""Round 15 independent regression exhibits for the pinned protocol.

Run with python Round15_Hydrology_Probes.py --repo /path/to/checkout
on commit 78d1153a3518cdb28f8afa57b56cbc0b92d24c1b with project dependencies.
The probes use synthetic panels, artificial coefficients and public code only.
The workflow test stages only synthetic files in a temporary directory. No real station inventory or observation is read.
These assertions document failures at the old pin. They are not acceptance tests
for a revised implementation. Use a byte-preserving, isolated checkout.
"""
import argparse
import sys
import os
from pathlib import Path
from types import SimpleNamespace
import json

if not __debug__:
    raise SystemExit("This script uses asserts. Please run without -O.")
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--repo", type=Path, default=Path.cwd())
args = parser.parse_args()
for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"
sys.path.insert(0, str(args.repo.resolve()))
sys.dont_write_bytecode = True
import numpy as np
from scipy import sparse
from sensingcompress.v2 import phase2d_tier2_hydrology_runner as run
from sensingcompress.v2 import phase2d_tier2_hydrology_harness as hydro
from sensingcompress.v2 import phase2d_tier2_hydrology_spec as spec
from scripts.v2 import verify_phase2d_tier2_hydrology as verify

US = spec.PRIMARY[0]
assert spec.SPEC["access"] == "sealed"
assert verify.TIER2_SPEC_SHA256 == "33c04af7adff0a4358547f4756ec05a29a236df06372e876fe96fbdf52832c98"


def simple_gate():
    scores = {c: dict.fromkeys(hydro.SERVICES, 1.) for c in spec.SPEC["directed_mechanism"]["comparators"]}
    scores.update(downstream_directed=dict.fromkeys(hydro.SERVICES, .98),
                  symmetrized=dict.fromkeys(hydro.SERVICES, .50))
    passed = hydro.directed_mechanism_passed(scores, .50, [.40]*25)
    assert passed
    return dict(downstream=.98, symmetric=.50, remaining_controls=1., original_gate=bool(passed))


def record(value, revision):
    return dict(station_id="USGS-0001", date="2024-02-29", unit="cfs",
                value=value, parameter="00060", statistic="00003",
                status="Approved", qualifiers=[], revision=revision)


def observation_checks():
    def normalize(pid, rows):
        return spec.normalize_hydrology_observations(pid, rows, ["0001"], site_status={"0001":"ok"},
                                                     snapshot_utc="2025-01-01T00:00:00Z")
    stamps = {}
    for stamp in ("2025-06-01T12:00:00Z", "20250601T120000Z", "2025-W23-7T12:00:00Z"):
        for paired in (False, True):
            rows = ([record(10, "2024-12-31")] if paired else []) + [record(30,stamp)]
            try:
                obs = normalize(US,rows)
                label = float(obs["y"][obs["mask"]][0])
            except ValueError:
                label = "rejected"
            stamps[stamp + (" paired" if paired else " single")] = label
    panels = {pid: normalize(pid, [record(v,"2024-12-31")]) for pid,v in zip(spec.USGS, (10,1000,0))}
    summary = spec.reconcile_usgs_nested_gauge_dates({pid:(["0001"],o["mask"]) for pid,o in panels.items()})
    values = [float(o["y"][o["mask"]][0]) for o in panels.values()]
    assert len(set(values)) == 3 and summary["unique_gauge_dates"] == 1
    return dict(revisions=stamps, conflicting_nested_values_m3s=values, count=summary["unique_gauge_dates"])


def weighted_forest():
    # Reconstruct the public weighted forest fixture. No file-backed panels.
    rng = np.random.default_rng(123)
    x = rng.uniform([40,-92],[41,-91],(64,2))
    coords = np.stack([x,x+rng.uniform(-.05,.05,x.shape)],axis=1).reshape(128,2)
    xyz = hydro.e1._unit_vectors(coords[:,::-1])
    d = 2 * 6371.0088 * np.arcsin(np.linalg.norm(np.diff(xyz,axis=0),axis=1)/2)
    weights = np.exp(-d/50)
    weights[63] = 0.
    w = sparse.diags(weights,1,format="csr").T.tocsr()
    yf = 10 + rng.normal(size=(1461,128))
    innovations = (yf-yf.mean(0))/yf.std(0)
    j = np.arange(128) % 64
    t = np.arange(731)[:,None]
    a = np.exp(-j/32)
    wave = 10+a*np.sin(2*np.pi*(t+j)/192)
    shuffle = np.random.default_rng(79).permutation(len(t))
    cases = ((10-2*a, {"same_flow": np.broadcast_to(10+np.sin(t),(731,128)).copy()}),
             (10, {"synchronous": 10+a*np.sin(t),
                   "iid_common": 10+a*rng.normal(size=(731,1)),
                   "wave": wave, "permuted_wave": wave[shuffle]}))
    results = {}
    for mu, signals in cases:
        y = innovations + mu
        train = SimpleNamespace(y=y, mask=np.isfinite(y), coords=coords,
                                site_ids=np.arange(1000,1128).astype(str), W_phys_directed=w, W_phys=w+w.T,
                                metadata=dict(huc2=["01"]*64+["02"]*64), domain="hydrology",
                                unit="m^3/s", nonnegative=True)
        state = run._freeze_panel(US, train, verify._synthetic_adapter())
        frozen = state["directed"]
        reports = hydro.evaluate_directed_mechanism(frozen, signals)
        for key, row in reports.items():
            q = signals[key]
            cell_loss = []
            for c in frozen["cells"]:
                if c["layout"] != "P2_phys":
                    continue
                pred = q[:,c["sites"]].mean(axis=1, keepdims=True)
                cell_loss.append(np.sqrt(np.mean((pred-q[:,c["held"]])**2))/c["scale"])
            scores = {k:float(v["physical"]) for k,v in row["nrmse"].items()}
            both = [float(row["nrmse"][k][s]) for k in sorted(row["nrmse"]) for s in hydro.SERVICES]
            if key == "wave":
                ordered = np.array(both)
            if key == "permuted_wave":
                delta = np.max(np.abs(ordered - np.array(both)))
                assert delta < 1e-12
                results["permutation_max_error_delta"] = float(delta)
            scores["installed_physical_mean"] = float(np.mean(cell_loss))
            results[key] = dict(passed=bool(row["passed"]), Q1=row["symmetrized_Q1_spatial_nontrivial"],
                                rank=row["Q1_topology_empirical_p"], physical=scores)
            assert row["passed"] and len(row["matched_rewired"]) == 25
    assert results["same_flow"]["physical"]["installed_physical_mean"] < 1e-12
    return results


def common_cause():
    # A hidden source drives three sites at different delays. There is no
    # site-to-site influence in this structural model. Compare t-1 designs.
    rng = np.random.default_rng(1501)
    f = rng.normal(size=5200)
    background = rng.normal(size=len(f))
    up, target, down = f, np.roll(f,1), np.roll(f,2)
    base = np.column_stack([target[2:-1], background[2:-1]])
    y = target[3:]
    rmse = {}
    for k, design in [("base",base), ("up",np.column_stack([base,up[2:-1]])),
                      ("reverse",np.column_stack([base,down[2:-1]]))]:
        beta = np.linalg.lstsq(design[:3000], y[:3000], rcond=None)[0]
        rmse[k] = float(np.sqrt(np.mean((design[3000:]@beta-y[3000:])**2)))
    assert rmse["up"] < 1e-10 and rmse["reverse"] > .9
    return rmse


def publication_probe():
    """Expose the pinned journal cleanup defect only on temporary synthetic files."""
    import tempfile
    import contextlib
    import pytest
    test_path = args.repo.resolve() / "tests"
    sys.path.insert(0, str(test_path))
    import test_v2_phase2d_tier2_hydrology as tests

    with tempfile.TemporaryDirectory(prefix="hydro_synthetic_") as d, \
            contextlib.ExitStack() as stack, pytest.MonkeyPatch.context() as patch:
        request = SimpleNamespace(addfinalizer=stack.callback)
        fixture = tests.artificial_stages.__wrapped__(Path(d), patch, request)
        invoke, job, stage, files, journal = fixture
        original = Path.unlink
        lock = journal.path.with_name(journal.path.name+".lock")
        counts = dict(scores=0, failures=0)

        def synthetic_result(*args):
            counts["scores"] += 1
            return {k: {"passed": False} for k in ("level1","directed_mechanism","g3")}

        def simulate_cleanup_failure(path, *a, **kw):
            if path == lock:
                last = journal.snapshot()["attempts"][-1]
                if last["role"] == "eval" and last["status"] == "completed":
                    counts["failures"] += 1
                    raise OSError("Simulated post-commit lock cleanup error")
            return original(path,*a,**kw)

        patch.setattr(run, "_score", synthetic_result)
        patch.setattr(Path, "unlink", simulate_cleanup_failure)
        try:
            with contextlib.redirect_stdout(open_devnull(stack)):
                invoke(job,stage,**files)
        except (OSError,ValueError) as exc:
            counts["exception"] = type(exc).__name__
        last = journal.snapshot()["attempts"][-1]
        counts.update(status=last["status"], digest_recorded=bool(last.get("evaluation_sha256")),
                      result_exists=(job.out_dir / "evaluation.json").exists(),
                      pending_exists=(job.out_dir / "evaluation.json.tmp").exists())
        assert counts["failures"] and counts["scores"] == 1 and counts["digest_recorded"]
        assert counts["status"] == "completed" and not counts["pending_exists"] and not counts["result_exists"]
        return counts


def open_devnull(stack):
    return stack.enter_context(open(os.devnull,"w"))



def receipt_audit():
    root = args.repo.resolve()
    batch = root / "workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/results"
    def read(name):
        return json.loads((batch/name).read_bytes())
    pins = verify.check_spec()
    assert pins["access"] == "sealed" and pins["dev_receipts_checked"] == 5
    assert spec.audit_lamah_ce_clearance(root) == read("lamah_ce_exposure_clearance_report.json")
    ledger = (root/spec._DEV8/"stage3b_remote_artifact_sha256.txt").read_text()
    assert any(line.split()[0] == pins["stage3b_archive_sha256"]
               for line in ledger.splitlines() if line.endswith("frozen/stage3b_frozen_l2_predictions.json"))
    receipt = read("r15_gpu2_qualification_receipt.json")
    assert receipt["git_head"] == "9ab0e3a85028e15b0580f404cdfbf9682252a4a6"
    assert not receipt["tier2_or_3_data_accessed"] and receipt["val_npz_opened"] == 0
    assert all(a["returncode"] == 0 for a in receipt["cli_checks"].values())
    assert "60 passed" in receipt["cli_checks"]["pytest_tier2_hydrology"]["stdout_tail"]
    synthetic = json.loads(receipt["cli_checks"]["run_synthetic_rehearsal"]["stdout_tail"])
    assert synthetic["synthetic"] and synthetic["g3_action_rows"] == 3780
    assert synthetic["g3_complete_block_queries"] == 90720
    dev = spec.dev_commitments(root)
    geometry = {}
    for pid,row in receipt["dev_geometry_qualification"].items():
        assert row["meta_sha256"] == dev[pid]["meta.npz"]
        if pid == US:
            assert not row["has_huc2"] and not row["has_huc8"]
        if not spec.PANELS[pid]["routed"]:
            assert row["directed_nnz"] == 0
            continue
        m = row["sym_undirected_edges"]
        assert m == row["n_sites"]-row["n_components"]
        old = row["rewiring_25_seeds"]
        assert old["matched_5bin_ge_50pct"] == 0
        geometry[pid] = dict(n=row["n_sites"], edges=m,
                             matched_min_max=[old["matched_5bin_min"],old["matched_5bin_max"]],
                             global_nonspatial_passes=old["nonspatial_ge_80pct"])
    assert len(geometry) == 4
    return dict(pins=pins, synthetic_receipt=synthetic, routed_geometry_receipt=geometry)


if __name__ == "__main__":
    import contextlib
    import io
    evidence = receipt_audit()
    with contextlib.redirect_stdout(io.StringIO()):
        publication = publication_probe()
    print(json.dumps(dict(evidence=evidence, post_commit=publication, symmetric_omission=simple_gate(),
                          vintage=observation_checks(), delayed_common_forcing=common_cause(),
                          weighted_forest=weighted_forest()), indent=2, allow_nan=False))

