"""Five independent accepted-left versus adverse-parent scalar comparisons."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1_v10k_five_parent_scalar_comparisons_20261025_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
SNAPSHOT = ROOT / "code_snapshots" / NAME
BINDING = SNAPSHOT / (NAME + ".json")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
ORIGINAL = ROOT / "code_snapshots/stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1/stage1_v10k_postpilot_parent_comparison_20261007.py"
TREE = ROOT / "code_snapshots/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3.py"
NODES, MEMORY_BYTES = ("node002", "node003", "node006"), 1024**3
TARGETS = {
    10: (9, "19347", "all4_w10_10125000_10187500_recert_r2", "all4_w10_10125_10250", 1.0125, 1.01875, 1.025, 202),
    12: (11, "19372", "all4_w10_10250000_10312500_recert_r2", "all4_w10_10250_10375", 1.025, 1.03125, 1.0375, 246),
    14: (13, "19376", "all4_w10_09000000_09125000_recert_r2", "all4_w10_0900_0925", .9, .9125, .925, 157),
    16: (15, "19391", "all4_w10_08000000_08125000_recert_r2", "all4_w10_080_0825", .8, .8125, .825, 93),
    20: (19, "t18093", "all4_w10_10000000_10062500_recert_r2", "all4_w10_10000_10125", 1., 1.00625, 1.0125, 191),
}


def output(sequence):
    return ROOT / "logs" / (NAME + "__seq" + str(sequence))


def load_source(name, path):
    spec = importlib.util.spec_from_file_location(name, Path(path))
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def validate_binding(binding, original):
    original.same(binding, dict(schema=NAME, root=str(ROOT)), "new five-comparison source")
    original.same(binding["common_identity"], dict(original.IDENTITY, tol=1e-9), "original operator/settings")
    original.require(binding["runtime"] == dict(python_executable=str(PYTHON), python_version="3.10.14", numpy_version="2.1.3"), "comparison runtime differs")
    original.require(binding["rules"] == dict(boundary_exclusion=1e-8, spectral_atol=1e-8, modal_atol=1e-6,
        residual_gate_unchanged_not_recomputed=1e-7), "original scalar tolerances differ")
    original.require(binding["helpers"] == dict(comparator=str(ORIGINAL), tree=str(TREE), tree_recorded_bytes=18217), "installed pure helper identity differs")
    original.require(set(binding["cases"]) == {str(n) for n in TARGETS}, "five fixed comparison coordinates required")
    base = ROOT / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714"
    for sequence, target in TARGETS.items():
        left_sequence, identity, left_prefix, parent_prefix, start, cut, end, count = target
        row = binding["cases"][str(sequence)]; left = row["accepted_left"]
        original.same(row, dict(right_sequence=sequence, split=cut, right_interval=[cut, end],
            parent_interval=[start, end], right_expected_count=None), "new fixed parent/cut")
        original.same(left, dict(sequence=left_sequence, original_id=identity, prefix=left_prefix,
            interval=[start, cut], n_eigenpairs=count), "original accepted left identity")
        original.require(left["state"] == "SCIENTIFICALLY_ACCEPTED_CHILD_ONLY" and left["acceptance_record"], "accepted-left record binding missing")
        original.require(set(row["files"]) == {"left_json", "left_npz", "parent_json", "parent_npz"}, "only four scalar files per pair")
        for role, prefix in (("left", base / "v10k_slepc_slices_r2" / left_prefix), ("parent", base / "v10k_slepc_slices" / parent_prefix)):
            for kind in ("json", "npz"):
                record = row["files"][role + "_" + kind]
                original.same(record, dict(path=str(prefix) + "." + kind, max_bytes=65536 if kind == "json" else 262144), "fixed scalar path/bound")
                if role == "parent":
                    original.require(type(record.get("existing_observed_size")) is int and 0 < record["existing_observed_size"] <= record["max_bytes"], "actual parent stat size missing")
        original.require(row["parent_role"] == "HISTORICAL_ADVERSE_RESIDUAL_DIAGNOSTIC_ONLY"
            and row["historical_producer_runtime_required"] is False and row["historical_npz_whole_file_pin_required"] is False,
            "historical parent role or optional unknowns changed")


def read_sources(binding, row, *, original, tree, read=None):
    read = tree.read_small if read is None else read
    arrays, summaries = {}, {}
    for role, interval, count in (("left", row["accepted_left"]["interval"], row["accepted_left"]["n_eigenpairs"]),
                                  ("parent", row["parent_interval"], None)):
        summary = json.loads(read(row["files"][role + "_json"]))
        original.same(summary, dict(binding["common_identity"], interval=interval), role + " scalar identity")
        if role == "left":
            original.same(summary, dict(status="complete", n_eigenpairs=count, max_relative_residual_allowed=1e-7,
                eigenvalue_min=row["accepted_left"]["eigenvalue_min"], eigenvalue_max=row["accepted_left"]["eigenvalue_max"]), "accepted left scalar binding")
        original.close(original.scalar(summary, "parseval_total_energy"), original.PARSEVAL_TOTAL, "original total energy", 1e-9)
        scalar = tree.scalar_arrays(read(row["files"][role + "_npz"]), value_key="eigenvalues", energy_key="modal_energy", np=original.np)
        arrays[role] = tree.check_arrays(*scalar, summary, interval, original=original, count=count)
        summaries[role] = summary
    return arrays, summaries


def compare(row, arrays, summaries, *, original, tree):
    """Same accepted mode_match and midpoint geometry as the prior single-pair route."""
    np = original.np
    lv, le = arrays["left"]; pv, pe = arrays["parent"]
    start, end = row["parent_interval"]; cut = row["split"]
    subset, right = (pv > start) & (pv < cut), pv > cut
    match = tree.mode_match(lv, le, pv[subset], pe[subset], original=original)
    left_neighbors = pv[pv < cut]
    left = float(left_neighbors[-1]) if len(left_neighbors) else None
    right_value = float(pv[right][0]) if np.any(right) else None
    near_start = int(np.count_nonzero(np.abs(pv - start) <= original.BOUNDARY_ATOL))
    near_cut = int(np.count_nonzero(np.abs(pv - cut) <= original.BOUNDARY_ATOL))
    geometry = bool(left is not None and right_value is not None and near_start == near_cut == 0
        and lv[0] > start + original.BOUNDARY_ATOL and lv[-1] < cut - original.BOUNDARY_ATOL
        and left < cut - original.BOUNDARY_ATOL and right_value > cut + original.BOUNDARY_ATOL
        and pv[-1] < end - original.BOUNDARY_ATOL)
    passed = bool(match["comparison_passed"] and geometry)
    return dict(comparison_passed=passed, disposition="SCALAR_PREDECESSOR_PASS_PENDING_INDEPENDENT_ACCEPTANCE" if passed else "SCALAR_OR_BOUNDARY_DISAGREEMENT_HOLD",
        left_to_historical_parent_subset=match,
        diagnostic_parent_partition=dict(interval=row["parent_interval"], parent_count=len(pv), left_subset_count=int(np.count_nonzero(subset)),
            upper_subset_count=int(np.count_nonzero(right)), historical_parent_residual_max=summaries["parent"].get("relative_residual_max")),
        midpoint=dict(boundary=cut, boundary_exclusion=original.BOUNDARY_ATOL, accepted_left_max=float(lv[-1]),
            historical_left_neighbor=left, historical_right_neighbor=right_value,
            accepted_left_gap=float(cut - lv[-1]), historical_left_gap=None if left is None else float(cut - left),
            historical_right_gap=None if right_value is None else float(right_value - cut),
            actual_shared_gap=None if right_value is None else float(right_value - lv[-1]),
            near_start_count=near_start, near_midpoint_count=near_cut, geometry_passed=geometry),
        accepted_left_count=len(lv), new_per_mode_comparisons=1, diagnostic_upper_count_is_completeness_witness=False,
        right_expected_count=None, right_boundary_numerically_eligible=passed, right_ready_or_submitted=False,
        historical_parent_accepted=False, full_stage1_or_energy_promoted=False)


def write_new(path, value):
    body = (json.dumps(value, sort_keys=True, allow_nan=False) + "\n").encode()
    if len(body) > 16384:
        raise RuntimeError("new pair scalar summary exceeds16KiB")
    with path.open("xb") as stream: stream.write(body)


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sequence", type=int, choices=tuple(TARGETS), required=True); parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="FIVE_PAIR_SCALAR_PREPARED_ONLY", sequence=args.sequence, output=str(output(args.sequence))))); return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("actual fixed Scheduleurm scalar comparison context required")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if available < 1048576 or affinity < 1: raise RuntimeError("one CPU and1GiB required")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    original, tree = load_source("original_scalar_comparator", ORIGINAL), load_source("original_scalar_helpers", TREE)
    if (sys.version.split()[0], original.np.__version__) != ("3.10.14", "2.1.3"): raise RuntimeError("recorded current comparison runtime differs")
    binding = json.loads(tree.read_small(dict(path=str(BINDING), max_bytes=65536))); validate_binding(binding, original)
    row = binding["cases"][str(args.sequence)]; target = Path(output(args.sequence)); target.mkdir()
    identity = dict(schema=NAME, sequence=args.sequence, scheduler_task_id=task, launch_token=os.environ["SCHEDULEURM_LAUNCH_TOKEN"],
        node=node, uid=1004, gid=1008, accepted_left=row["accepted_left"], split=row["split"], parent_interval=row["parent_interval"],
        original_scalar_files=row["files"], original_sources=binding["helpers"],
        runtime=dict(python=sys.version.split()[0], numpy=original.np.__version__),
        start_resources=dict(cpu=1, affinity_cpu_count=affinity, mem_available_kib=available, virtual_limit_bytes=MEMORY_BYTES))
    write_new(target / "intent.json", dict(identity, state="CONSUMED_BEFORE_ONE_NEW_PAIR_COMPARISON"))
    arrays, summaries = read_sources(binding, row, original=original, tree=tree)
    comparison = compare(row, arrays, summaries, original=original, tree=tree)
    report = dict(identity, state="NEW_PARENT_LEFT_AND_CUT_SCALAR_COMPARISON_FINISHED", comparison=comparison,
        comparison_passed=comparison["comparison_passed"], scalar_fields_read=["eigenvalues", "modal_energy"],
        arrays_returned_to_local=False, residual_validator_eigensolver_or_accepted_leaf_revalidation=False,
        new_hashes_computed=False, other_pair_arrays_read=False, independent_completeness_witness=False,
        scientific_acceptance=False, exit_zero_means_comparison_executed_not_scientific_agreement=True)
    write_new(target / "complete.json", report); print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == "__main__": raise SystemExit(run())
