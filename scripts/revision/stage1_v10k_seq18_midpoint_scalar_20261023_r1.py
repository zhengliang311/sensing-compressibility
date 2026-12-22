"""New accepted119-mode comparison to the historical adverse parent, scalars only."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1_v10k_seq18_midpoint_scalar_20261023_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
SNAPSHOT = ROOT / "code_snapshots" / NAME
BINDING = SNAPSHOT / (NAME + ".json")
OUTPUT = ROOT / "logs" / NAME
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
ORIGINAL = ROOT / "code_snapshots/stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1/stage1_v10k_postpilot_parent_comparison_20261007.py"
TREE = ROOT / "code_snapshots/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3.py"
LOWER_PREFIX = "all4_w10_09625000_09687500_recert_r2"
LOWER_RUN = "seq18_lower1_verifiedfirst_09625000_09687500_r2_scheduleurm_20261022T022519Z"
LOWER_INTERVAL = [.9625, .96875]
PARENT_INTERVAL = [.95, .975]
MEMORY_BYTES = 1024**3


def load_source(name, path):
    spec = importlib.util.spec_from_file_location(name, Path(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_binding(binding, original):
    original.same(binding, dict(schema=NAME, root=str(ROOT), sequence=18, split=.96875), "new midpoint target")
    original.same(binding["common_identity"], dict(original.IDENTITY, tol=1e-9), "original operator/settings")
    original.same(binding["runtime"], dict(python_executable=str(PYTHON), python_version="3.10.14", numpy_version="2.1.3"), "accepted runtime")
    original.same(binding["accepted_lower"], dict(task_id="t18549", run_id=LOWER_RUN,
        prefix=LOWER_PREFIX, interval=LOWER_INTERVAL, n_eigenpairs=119,
        eigenvalue_min=.9625058426192565, eigenvalue_max=.9686627669865958), "actual accepted lower")
    original.require(set(binding["files"]) == {"lower_json", "lower_npz", "parent_json", "parent_npz"}, "only four scalar sources allowed")
    base = ROOT / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714"
    prefixes = dict(lower=base / "v10k_slepc_slices_r2" / LOWER_PREFIX,
        parent=base / "v10k_slepc_slices/all4_w10_0950_0975")
    for role, prefix in prefixes.items():
        for kind in ("json", "npz"):
            original.same(binding["files"][role + "_" + kind], dict(path=str(prefix) + "." + kind,
                max_bytes=65536 if kind == "json" else 262144), "fixed scalar file")
    original.require(binding["files"]["parent_json"]["existing_observed_size"] == 1023
        and binding["files"]["parent_npz"]["existing_observed_size"] == 11886
        and binding["files"]["lower_json"]["existing_observed_size"] == 1257,
        "original observed scalar metadata size differs")
    original.require(binding["numerical_rules"] == dict(boundary_exclusion=1e-8, spectral_atol=1e-8,
        modal_atol=1e-6, residual_gate_unchanged_not_recomputed=1e-7), "original numerical rules differ")
    original.require(binding["original_sources"] == dict(comparator=str(ORIGINAL), tree=str(TREE),
        tree_existing_observed_bytes=18217), "unchanged installed pure helpers differ")
    original.close(float(binding["parseval_total_energy"]), original.PARSEVAL_TOTAL, "Parseval total", 1e-9)


def read_scalar_sources(binding, original, tree, read=None):
    """Only new lower and historical parent scalar fields; no residual/vector fields."""
    read = tree.read_small if read is None else read
    arrays, summaries = {}, {}
    for role, interval, count in (("lower", LOWER_INTERVAL, 119), ("parent", PARENT_INTERVAL, None)):
        summary = json.loads(read(binding["files"][role + "_json"]))
        original.same(summary, dict(binding["common_identity"], interval=interval), role + " canonical identity")
        if role == "lower":
            original.same(summary, dict(status="complete", n_eigenpairs=119,
                max_relative_residual_allowed=1e-7, eigenvalue_min=binding["accepted_lower"]["eigenvalue_min"],
                eigenvalue_max=binding["accepted_lower"]["eigenvalue_max"]), "accepted lower scalar metadata")
        original.close(original.scalar(summary, "parseval_total_energy"), original.PARSEVAL_TOTAL, "Parseval total", 1e-9)
        data = tree.scalar_arrays(read(binding["files"][role + "_npz"]), value_key="eigenvalues",
            energy_key="modal_energy", np=original.np)
        arrays[role] = tree.check_arrays(*data, summary, interval, original=original, count=count)
        summaries[role] = summary
    return arrays, summaries


def compare_midpoint(arrays, summaries, *, original, tree):
    """One genuinely new per-mode match, no old comparisons or solves."""
    np = original.np
    lv, le = arrays["lower"]
    pv, pe = arrays["parent"]
    start, cut, end = .9625, .96875, .975
    before, middle, right = pv < start, (pv > start) & (pv < cut), pv > cut
    match = tree.mode_match(lv, le, pv[middle], pe[middle], original=original)
    left = pv[pv < cut]
    parent_left = float(left[-1]) if len(left) else None
    parent_right = float(pv[right][0]) if np.any(right) else None
    near_start = int(np.count_nonzero(np.abs(pv - start) <= original.BOUNDARY_ATOL))
    near_mid = int(np.count_nonzero(np.abs(pv - cut) <= original.BOUNDARY_ATOL))
    geometry = bool(parent_left is not None and parent_right is not None and near_start == near_mid == 0
        and lv[0] > start + original.BOUNDARY_ATOL and lv[-1] < cut - original.BOUNDARY_ATOL
        and parent_left < cut - original.BOUNDARY_ATOL and parent_right > cut + original.BOUNDARY_ATOL
        and pv[-1] < end - original.BOUNDARY_ATOL)
    passed = bool(match["comparison_passed"] and geometry)
    return dict(comparison_passed=passed,
        disposition="NEW_LOWER_PARENT_SCALAR_AND_MIDPOINT_PASS_PENDING_INDEPENDENT_ACCEPTANCE" if passed else "SCALAR_OR_BOUNDARY_DISAGREEMENT_HOLD",
        lower_to_historical_parent_subset=match,
        diagnostic_parent_partition=dict(interval=PARENT_INTERVAL, parent_count=len(pv),
            below_0_9625_count=int(np.count_nonzero(before)),
            lower_subset_count=int(np.count_nonzero(middle)), upper_subset_count=int(np.count_nonzero(right)),
            failed_parent_interval_observed_count=int(np.count_nonzero(pv > start)),
            failed_task_t13492_count243_is_expected_count=False,
            count_difference_from243=int(np.count_nonzero(pv > start)) - 243,
            historical_parent_residual_max=summaries["parent"].get("relative_residual_max")),
        midpoint=dict(boundary=cut, boundary_exclusion=original.BOUNDARY_ATOL,
            accepted_lower_max=float(lv[-1]), historical_left_neighbor=parent_left,
            historical_right_neighbor=parent_right,
            accepted_left_gap=float(cut - lv[-1]),
            historical_left_gap=None if parent_left is None else float(cut - parent_left),
            historical_right_gap=None if parent_right is None else float(parent_right - cut),
            actual_shared_gap=None if parent_right is None else float(parent_right - lv[-1]),
            near_start_count=near_start, near_midpoint_count=near_mid, geometry_passed=geometry),
        accepted_lower_count=len(lv), new_per_mode_comparisons=1,
        diagnostic_upper_count_is_completeness_witness=False, upper_expected_count=None,
        upper_boundary_numerically_eligible=passed, upper_ready_or_submitted=False,
        historical_parent_or_failed_t13492_accepted=False, full_stage1_or_energy_promoted=False)


def write_new(path, value):
    body = (json.dumps(value, sort_keys=True, allow_nan=False) + "\n").encode()
    if len(body) > 16384:
        raise RuntimeError("new scalar result must remain below16KiB")
    with path.open("xb") as stream:
        stream.write(body)


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--write", action="store_true")
    if not parser.parse_args(argv).write:
        print(json.dumps(dict(state="MIDPOINT_SCALAR_NOT_EXECUTED", output=str(OUTPUT)))); return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in ("node002", "node003", "node006") or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r"t\d+", task) is None or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path.cwd().resolve() != Path(ROOT).resolve() or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("actual new Scheduleurm node/account/source/runtime context required")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if available < 1048576 or affinity < 1:
        raise RuntimeError("one affinity CPU and1GiB available required")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    original = load_source("original_scalar_contract", ORIGINAL)
    tree = load_source("unchanged_scalar_helpers", TREE)
    if (sys.version.split()[0], original.np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("accepted Python/NumPy runtime differs")
    binding = json.loads(Path(BINDING).read_text(encoding="utf-8")); validate_binding(binding, original)
    Path(OUTPUT).mkdir()
    identity = dict(schema=NAME, sequence=18, scheduler_task_id=task, node=node, uid=1004, gid=1008,
        accepted_lower_task="t18549", accepted_lower_run_id=LOWER_RUN,
        original_sources=binding["original_sources"], local_child_acceptance=binding["child_acceptance"],
        runtime=dict(python=sys.version.split()[0], numpy=original.np.__version__),
        start_resources=dict(cpu=1, affinity_cpu_count=affinity, mem_available_kib=available, virtual_limit_bytes=MEMORY_BYTES))
    write_new(Path(OUTPUT / "intent.json"), dict(identity, state="CONSUMED_BEFORE_NEW_SCALAR_COMPARISON"))
    arrays, summaries = read_scalar_sources(binding, original, tree)
    comparison = compare_midpoint(arrays, summaries, original=original, tree=tree)
    report = dict(identity, state="NEW_SEQ18_MIDPOINT_SCALAR_COMPARISON_FINISHED", comparison=comparison,
        comparison_passed=comparison["comparison_passed"], original_scalar_files=binding["files"],
        scalar_fields_read=["eigenvalues", "modal_energy"], arrays_returned_to_local=False,
        residual_validator_eigensolver_or_accepted_leaf_revalidation=False, new_hashes_computed=False,
        other_accepted_leaves_or_failed_t13492_arrays_read=False,
        independent_completeness_witness=False, scientific_acceptance=False,
        exit_zero_means_comparison_executed_not_scientific_agreement=True)
    write_new(Path(OUTPUT / "complete.json"), report)
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == "__main__":
    raise SystemExit(run())
