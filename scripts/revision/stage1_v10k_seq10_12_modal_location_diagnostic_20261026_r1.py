"""New scalar-location diagnostics for two retained modal-comparison holds."""
import argparse
import importlib.util
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1_v10k_seq10_12_modal_location_diagnostic_20261026_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
SNAPSHOT = ROOT / "code_snapshots" / NAME
BINDING = SNAPSHOT / (NAME + ".json")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
ORIGINAL = ROOT / "code_snapshots/stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1/stage1_v10k_postpilot_parent_comparison_20261007.py"
TREE = ROOT / "code_snapshots/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3.py"
NODES, MEMORY_BYTES = ("node002", "node003", "node006"), 1024**3
TARGETS = {
    10: dict(left_sequence=9, left_id="19347", left_prefix="all4_w10_10125000_10187500_recert_r2", parent_prefix="all4_w10_10125_10250",
        interval=[1.0125, 1.01875], parent_interval=[1.0125, 1.025], count=202, comparison_task="t19720", recorded_modal_max=1.4509664816308998e-6),
    12: dict(left_sequence=11, left_id="19372", left_prefix="all4_w10_10250000_10312500_recert_r2", parent_prefix="all4_w10_10250_10375",
        interval=[1.025, 1.03125], parent_interval=[1.025, 1.0375], count=246, comparison_task="t19721", recorded_modal_max=1.1865298037427863e-6),
}


def output(sequence):
    return ROOT / "logs" / (NAME + "__seq" + str(sequence))


def load_source(name, path):
    spec = importlib.util.spec_from_file_location(name, Path(path))
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def validate_binding(binding, original):
    original.same(binding, dict(schema=NAME, root=str(ROOT)), "new two-diagnostic binding")
    original.same(binding["common_identity"], dict(original.IDENTITY, tol=1e-9), "frozen original operator/settings")
    original.require(binding["rules"] == dict(modal_atol=1e-6, spectral_atol_unchanged=1e-8, boundary_exclusion_unchanged=1e-8,
        residual_gate_unchanged_not_recomputed=1e-7), "frozen rules differ")
    original.require(binding["runtime"] == dict(python_executable=str(PYTHON), python_version="3.10.14", numpy_version="2.1.3"), "current recorded runtime differs")
    original.require(binding["helpers"] == dict(comparator=str(ORIGINAL), tree=str(TREE), tree_recorded_bytes=18217), "existing pure helpers differ")
    original.require(set(binding["cases"]) == {"10", "12"}, "only two actual adverse coordinates allowed")
    base = ROOT / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714"
    for sequence, frozen in TARGETS.items():
        row = binding["cases"][str(sequence)]
        original.same(row["accepted_left"], dict(sequence=frozen["left_sequence"], original_id=frozen["left_id"], prefix=frozen["left_prefix"],
            interval=frozen["interval"], n_eigenpairs=frozen["count"], state="SCIENTIFICALLY_ACCEPTED_CHILD_ONLY"), "existing accepted-left identity")
        original.same(row["original_comparison"], dict(task_id=frozen["comparison_task"], comparison_passed=False,
            main_disposition="ADVERSE_MODAL_COMPARISON_HOLD_RIGHT", independent_disposition="ADVERSE_MODAL_DISAGREEMENT_HOLD",
            recorded_modal_max=frozen["recorded_modal_max"]), "retained actual adverse comparison")
        original.require(row["parent_interval"] == frozen["parent_interval"] and set(row["files"]) == {"left_json", "left_npz", "parent_json", "parent_npz"}, "fixed four scalar paths required")
        for role, prefix in (("left", base / "v10k_slepc_slices_r2" / frozen["left_prefix"]), ("parent", base / "v10k_slepc_slices" / frozen["parent_prefix"])):
            for kind in ("json", "npz"):
                record = row["files"][role + "_" + kind]
                original.same(record, dict(path=str(prefix) + "." + kind, max_bytes=65536 if kind == "json" else 262144), "exact scalar path/bound")


def read_sources(binding, row, *, original, tree, read=None):
    read = tree.read_small if read is None else read
    arrays, summaries = {}, {}
    for role, interval, count in (("left", row["accepted_left"]["interval"], row["accepted_left"]["n_eigenpairs"]), ("parent", row["parent_interval"], None)):
        summary = json.loads(read(row["files"][role + "_json"]))
        original.same(summary, dict(binding["common_identity"], interval=interval), "original scalar identity")
        original.close(original.scalar(summary, "parseval_total_energy"), original.PARSEVAL_TOTAL, "original Parseval total", 1e-9)
        scalar = tree.scalar_arrays(read(row["files"][role + "_npz"]), value_key="eigenvalues", energy_key="modal_energy", np=original.np)
        arrays[role] = tree.check_arrays(*scalar, summary, interval, original=original, count=count)
        summaries[role] = summary
    return arrays, summaries


def diagnose(row, arrays, summaries, *, np):
    """Locate signed scalar differences; never group modes or infer a cause."""
    lv, le = arrays["left"]; pv, pe = arrays["parent"]
    start, cut = row["accepted_left"]["interval"]
    positions = np.flatnonzero((pv > start) & (pv < cut)); values, energy = pv[positions], pe[positions]
    if len(lv) != len(values) or not len(lv):
        raise RuntimeError("new diagnostic cannot pair unequal original scalar counts")
    signed = le - energy
    exceeding = np.flatnonzero(np.abs(signed) > 1e-6)
    top = sorted(exceeding.tolist(), key=lambda index: (-abs(float(signed[index])), index))[:3]
    neighbor_indices = list(range(max(0, top[0] - 1), min(len(lv), top[0] + 2))) if top else []
    def gap(array, index, step):
        other = index + step
        return None if not 0 <= other < len(array) else float(abs(array[other] - array[index]))
    def sample(index):
        parent_index = int(positions[index])
        return dict(index0=index, parent_full_index0=parent_index, left_eigenvalue=float(lv[index]), parent_eigenvalue=float(values[index]),
            signed_eigenvalue_difference=float(lv[index] - values[index]), left_modal_energy=float(le[index]), parent_modal_energy=float(energy[index]),
            signed_modal_difference=float(signed[index]), left_previous_gap=gap(lv, index, -1), left_next_gap=gap(lv, index, 1),
            parent_previous_gap=gap(pv, parent_index, -1), parent_next_gap=gap(pv, parent_index, 1))
    left_sum, parent_sum = math.fsum(map(float, le)), math.fsum(map(float, energy))
    return dict(index_convention="zero-based ascending-eigenvalue order within the accepted-left interval", signed_difference="accepted-left minus historical-parent left subset",
        compared_modes=len(lv), modal_atol_unchanged=1e-6, exceed_count=len(exceeding), exceed_indices0=exceeding.tolist(),
        exceed_signed_modal_differences=[float(signed[index]) for index in exceeding],
        largest_exceed_samples=[sample(index) for index in top], largest_exceed_neighbor_samples=[sample(index) for index in neighbor_indices],
        neighbor_selection="Three largest absolute exceeding differences; index ties ascending. Neighbors only +/-1 around the largest; no fitted groups.",
        left_interval_modal_energy_sum=left_sum, parent_left_subset_modal_energy_sum=parent_sum,
        interval_modal_energy_sum_difference=left_sum - parent_sum, sum_signed_modal_differences=math.fsum(map(float, signed)),
        sum_absolute_modal_differences=math.fsum(abs(float(value)) for value in signed),
        recorded_residual_summary_only=dict(accepted_left_max=summaries["left"].get("relative_residual_max"), historical_parent_max=summaries["parent"].get("relative_residual_max")),
        residual_arrays_read=False, eigenvectors_available_or_read=False, near_degeneracy_or_subspace_consistency_established=False,
        local_or_broad_bias_cause_inferred=False, grouping_or_modal_rule_changed=False,
        original_comparison_hold_unchanged=True, accepted_left_acceptance_changed=False, right_dispatch_authorized=False)


def write_new(path, value):
    body = (json.dumps(value, sort_keys=True, allow_nan=False) + "\n").encode()
    if len(body) > 16384:
        raise RuntimeError("new modal location summary exceeds16KiB")
    with path.open("xb") as stream: stream.write(body)


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--sequence", choices=tuple(TARGETS), type=int, required=True)
    parser.add_argument("--write", action="store_true"); args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="MODAL_LOCATION_DIAGNOSTIC_PREPARED_ONLY", sequence=args.sequence, output=str(output(args.sequence))))); return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed new Scheduleurm scalar diagnostic context required")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if available < 1048576 or affinity < 1: raise RuntimeError("one CPU and1GiB required")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    original, tree = load_source("original_scalar_comparator", ORIGINAL), load_source("original_scalar_helpers", TREE)
    if (sys.version.split()[0], original.np.__version__) != ("3.10.14", "2.1.3"): raise RuntimeError("current recorded diagnostic runtime differs")
    binding = json.loads(tree.read_small(dict(path=str(BINDING), max_bytes=65536))); validate_binding(binding, original)
    row = binding["cases"][str(args.sequence)]; target = Path(output(args.sequence)); target.mkdir()
    identity = dict(schema=NAME, sequence=args.sequence, scheduler_task_id=task, launch_token=os.environ["SCHEDULEURM_LAUNCH_TOKEN"], node=node, uid=1004, gid=1008,
        accepted_left=row["accepted_left"], original_comparison=row["original_comparison"], original_scalar_files=row["files"],
        runtime=dict(python=sys.version.split()[0], numpy=original.np.__version__),
        resources=dict(cpu=1, affinity_cpu_count=affinity, mem_available_kib=available, virtual_limit_bytes=MEMORY_BYTES))
    write_new(target / "intent.json", dict(identity, state="CONSUMED_BEFORE_NEW_SIGNED_LOCATION_DIAGNOSTIC"))
    arrays, summaries = read_sources(binding, row, original=original, tree=tree)
    report = dict(identity, state="NEW_MODAL_DIFFERENCE_LOCATION_DIAGNOSTIC_ONLY", diagnostic=diagnose(row, arrays, summaries, np=original.np),
        scalar_fields_read=["eigenvalues", "modal_energy"], original_complete_or_comparison_helper_reexecuted=False,
        arrays_returned_to_local=False, eigensolve_residual_validator_or_new_hash=False,
        accepted_left_or_historical_parent_reaccepted=False, right_released=False, scientific_acceptance=False)
    write_new(target / "complete.json", report); print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == "__main__": raise SystemExit(run())
