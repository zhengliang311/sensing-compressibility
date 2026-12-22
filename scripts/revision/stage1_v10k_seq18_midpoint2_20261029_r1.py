"""One new accepted-lower2/failed-parent scalar comparison at 0.971875."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1_v10k_seq18_midpoint2_20261029_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
SNAPSHOT = ROOT / "code_snapshots" / NAME
BINDING = SNAPSHOT / (NAME + ".json")
OUTPUT = ROOT / "logs" / NAME
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
ORIGINAL = ROOT / "code_snapshots/stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1/stage1_v10k_postpilot_parent_comparison_20261007.py"
TREE = ROOT / "code_snapshots/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3.py"
LOWER_RUN = "seq18_lower2_verifiedfirst_09687500_09718750_r2_scheduleurm_20261026T032314Z"
LOWER_PREFIX = "all4_w10_09687500_09718750_recert_r2"
LOWER_INTERVAL = [0.96875, 0.971875]
PARENT_RUN = "seq18_upper1_verifiedfirst_09687500_09750000_r2_scheduleurm_20261025T073814Z"
PARENT_PREFIX = "all4_w10_09687500_09750000_recert_r2"
PARENT_INTERVAL = [0.96875, 0.975]
MEMORY_BYTES = 1024**3


def load_source(name, path):
    spec = importlib.util.spec_from_file_location(name, Path(path)); module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module); return module


def validate_binding(binding, original):
    original.same(binding, dict(schema=NAME, root=str(ROOT), sequence=18, split=0.971875), "new midpoint2 target")
    original.same(binding["common_identity"], dict(original.IDENTITY, tol=1e-9), "original operator/settings")
    original.same(binding["runtime"], dict(python_executable=str(PYTHON), python_version="3.10.14", numpy_version="2.1.3"), "original scalar-comparator runtime contract")
    original.same(binding["accepted_lower"], dict(task_id="t21122", run_id=LOWER_RUN, prefix=LOWER_PREFIX,
        interval=LOWER_INTERVAL, observed_eigenpairs=62, expected_count=None,
        eigenvalue_min=0.9687598662660625, eigenvalue_max=0.9718305147260997,
        maximum_relative_residual=1.1013422844820273e-8), "accepted lower2 identity")
    original.same(binding["failed_parent"], dict(task_id="t19717", run_id=PARENT_RUN, prefix=PARENT_PREFIX,
        interval=PARENT_INTERVAL, observed_diagnostic_eigenpairs=124, maximum_relative_residual=3.486538022683295e-7,
        status="quality_gate_failed", scientific_acceptance=False), "failed diagnostic parent identity")
    original.require(set(binding["files"]) == {"lower_json", "lower_npz", "parent_json", "parent_npz"}, "only four exact scalar sources allowed")
    lower = ROOT / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2" / LOWER_PREFIX
    parent = ROOT / ".scheduleurm_runs/stage1_v10k" / PARENT_RUN / "staging" / PARENT_PREFIX
    for role, prefix in (("lower", lower), ("parent", parent)):
        for kind in ("json", "npz"):
            original.same(binding["files"][role + "_" + kind], dict(path=str(prefix) + "." + kind,
                max_bytes=65536 if kind == "json" else 262144), "fixed midpoint2 scalar file")
    original.require(binding["files"]["lower_json"]["existing_observed_size"] == 1258,
        "already observed lower canonical size differs")
    original.require(binding["numerical_rules"] == dict(boundary_exclusion=1e-8, spectral_atol=1e-8,
        modal_atol=1e-6, residual_gate_unchanged_not_recomputed=1e-7), "original numerical rules differ")
    original.require(binding["original_sources"] == dict(comparator=str(ORIGINAL), tree=str(TREE),
        tree_existing_observed_bytes=18217), "unchanged installed pure helpers differ")
    original.close(float(binding["parseval_total_energy"]), original.PARSEVAL_TOTAL, "Parseval total", 1e-9)


def read_scalar_sources(binding, original, tree, read=None):
    """Compute-node-only scalar fields; no vectors or residual arrays loaded."""
    read = tree.read_small if read is None else read; arrays, summaries = {}, {}
    for role, interval in (("lower", LOWER_INTERVAL), ("parent", PARENT_INTERVAL)):
        summary = json.loads(read(binding["files"][role + "_json"]))
        original.same(summary, dict(binding["common_identity"], interval=interval, max_relative_residual_allowed=1e-7), role + " scientific metadata")
        expected = binding["accepted_lower"] if role == "lower" else binding["failed_parent"]
        original.same(summary, dict(status="complete" if role == "lower" else "quality_gate_failed",
            n_eigenpairs=expected["observed_eigenpairs" if role == "lower" else "observed_diagnostic_eigenpairs"],
            relative_residual_max=expected["maximum_relative_residual"]), role + " retained scalar identity")
        if role == "lower":
            original.same(summary, dict(eigenvalue_min=expected["eigenvalue_min"], eigenvalue_max=expected["eigenvalue_max"]), "accepted lower scalar endpoints")
        original.close(original.scalar(summary, "parseval_total_energy"), original.PARSEVAL_TOTAL, "Parseval total", 1e-9)
        data = tree.scalar_arrays(read(binding["files"][role + "_npz"]), value_key="eigenvalues", energy_key="modal_energy", np=original.np)
        arrays[role] = tree.check_arrays(*data, summary, interval, original=original, count=None)
        summaries[role] = summary
    return arrays, summaries


def compare_midpoint(arrays, summaries, *, original, tree):
    np = original.np; lv, le = arrays["lower"]; pv, pe = arrays["parent"]
    start, cut, end = 0.96875, 0.971875, 0.975
    left_mask, right_mask = pv < cut, pv > cut
    match = tree.mode_match(lv, le, pv[left_mask], pe[left_mask], original=original)
    left = float(pv[left_mask][-1]) if np.any(left_mask) else None
    right = float(pv[right_mask][0]) if np.any(right_mask) else None
    near_start = int(np.count_nonzero(np.abs(pv - start) <= original.BOUNDARY_ATOL))
    near_cut = int(np.count_nonzero(np.abs(pv - cut) <= original.BOUNDARY_ATOL))
    geometry = bool(left is not None and right is not None and near_start == near_cut == 0
        and lv[0] > start + original.BOUNDARY_ATOL and lv[-1] < cut - original.BOUNDARY_ATOL
        and left < cut - original.BOUNDARY_ATOL and right > cut + original.BOUNDARY_ATOL
        and pv[-1] < end - original.BOUNDARY_ATOL)
    passed = bool(match["comparison_passed"] and geometry)
    return dict(comparison_passed=passed,
        disposition="NEW_MIDPOINT2_SCALAR_AND_BOUNDARY_PASS_PENDING_INDEPENDENT_ACCEPTANCE" if passed else "SCALAR_OR_BOUNDARY_DISAGREEMENT_HOLD",
        lower_to_failed_parent_subset=match,
        diagnostic_partition=dict(parent_interval=PARENT_INTERVAL, observed_parent_count=len(pv),
            lower_subset_count=int(np.count_nonzero(left_mask)), upper_subset_count=int(np.count_nonzero(right_mask)),
            failed_parent_residual_max=summaries["parent"]["relative_residual_max"], independent_completeness_witness=False),
        midpoint=dict(boundary=cut, boundary_exclusion=original.BOUNDARY_ATOL, accepted_lower_max=float(lv[-1]),
            failed_parent_left_neighbor=left, failed_parent_right_neighbor=right, accepted_left_gap=float(cut - lv[-1]),
            failed_parent_left_gap=None if left is None else float(cut - left),
            failed_parent_right_gap=None if right is None else float(right - cut),
            actual_shared_gap=None if right is None else float(right - lv[-1]), near_start_count=near_start,
            near_midpoint_count=near_cut, geometry_passed=geometry),
        accepted_lower_observed_count=len(lv), new_per_mode_comparisons=1, upper_expected_count=None,
        diagnostic_counts_are_completeness_witnesses=False, upper_boundary_numerically_eligible=passed,
        upper_ready_or_submitted=False, failed_parent_accepted=False, full_stage1_or_energy_promoted=False)


def write_new(path, value):
    body = (json.dumps(value, sort_keys=True, allow_nan=False) + "\n").encode()
    if len(body) > 16384: raise RuntimeError("midpoint2 scalar JSON exceeds16KiB")
    with path.open("xb") as stream: stream.write(body)


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--write", action="store_true")
    if not parser.parse_args(argv).write:
        print(json.dumps(dict(state="MIDPOINT2_NOT_EXECUTED", output=str(OUTPUT)))); return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in ("node002", "node003", "node006") or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r"t\d+", task) is None or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path.cwd().resolve() != Path(ROOT).resolve() or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("actual midpoint2 Scheduleurm node/account/source/executable required")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if available < 1048576 or affinity < 1: raise RuntimeError("one affinity CPU and1GiB available required")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    original = load_source("unchanged_scalar_contract", ORIGINAL); tree = load_source("unchanged_scalar_helpers", TREE)
    binding = json.loads(Path(BINDING).read_text(encoding="utf-8")); validate_binding(binding, original)
    if (sys.version.split()[0], original.np.__version__) != (binding["runtime"]["python_version"], binding["runtime"]["numpy_version"]):
        raise RuntimeError("original scalar-comparator runtime contract differs")
    Path(OUTPUT).mkdir()
    identity = dict(schema=NAME, sequence=18, split=0.971875, scheduler_task_id=task, node=node, uid=1004, gid=1008,
        accepted_lower_task="t21122", accepted_lower_run_id=LOWER_RUN, failed_parent_task="t19717", failed_parent_run_id=PARENT_RUN,
        original_sources=binding["original_sources"], local_child_acceptance=binding["child_acceptance"],
        runtime=dict(python=sys.version.split()[0], numpy=original.np.__version__),
        start_resources=dict(cpu=1, affinity_cpu_count=affinity, mem_available_kib=available, virtual_limit_bytes=MEMORY_BYTES))
    write_new(Path(OUTPUT / "intent.json"), dict(identity, state="CONSUMED_BEFORE_NEW_MIDPOINT2_COMPARISON"))
    arrays, summaries = read_scalar_sources(binding, original, tree)
    comparison = compare_midpoint(arrays, summaries, original=original, tree=tree)
    report = dict(identity, state="NEW_SEQ18_MIDPOINT2_SCALAR_COMPARISON_FINISHED", comparison=comparison,
        comparison_passed=comparison["comparison_passed"], original_scalar_files=binding["files"],
        scalar_fields_read=["eigenvalues", "modal_energy"], arrays_returned_to_local=False,
        residual_validator_eigensolver_or_accepted_leaf_revalidation=False, new_hashes_computed=False,
        other_accepted_or_failed_arrays_read=False, independent_completeness_witness=False, scientific_acceptance=False,
        exit_zero_means_comparison_executed_not_scientific_agreement=True)
    write_new(Path(OUTPUT / "complete.json"), report)
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == "__main__": raise SystemExit(run())
