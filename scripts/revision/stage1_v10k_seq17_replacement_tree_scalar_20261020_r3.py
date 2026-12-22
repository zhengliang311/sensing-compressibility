"""Seq17 accepted-leaf replacement tree and new scalar-only parent comparison."""
import argparse
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1_v10k_seq17_replacement_tree_scalar_20261020_r3"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
SNAPSHOT = ROOT / "code_snapshots" / NAME
BINDING = SNAPSHOT / (NAME + ".json")
OUTPUT = ROOT / "logs" / NAME
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
OLD_COMPARISON = ROOT / "code_snapshots/stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1/stage1_v10k_postpilot_parent_comparison_20261007.py"
MEMORY_BYTES = 1024**3
LEAF_TASKS = {"first": "t0264", "inner_lower": "t8405", "inner_upper": "t10575"}
FILE_ROLES = {"first_json", "first_npz", "inner_lower_json", "inner_lower_npz", "inner_upper_json",
              "inner_upper_npz", "reference_json", "reference_npz", "parent_json", "parent_npz"}


def input_paths(binding):
    return [str(PYTHON), str(OLD_COMPARISON)] + [record["path"] for record in binding["files"].values()]


def read_small(record):
    path = Path(record["path"])
    with path.open("rb") as stream:
        body = stream.read(record["max_bytes"] + 1)
    if (not 0 < len(body) <= record["max_bytes"]
            or ("existing_observed_size" in record and len(body) != record["existing_observed_size"])):
        raise RuntimeError("fixed original scalar file bound/known size differs: " + path.name)
    return body


def validate_binding(binding, original):
    original.require(binding.get("schema") == NAME and binding.get("root") == str(ROOT)
        and binding.get("sequence") == 17 and set(binding.get("files", {})) == FILE_ROLES,
        "fixed seq17 replacement-tree binding differs")
    original.same(binding["common_identity"], dict(original.IDENTITY, tol=1e-9), "original scientific identity")
    original.same(binding["runtime"], dict(python_executable=str(PYTHON), python_version="3.10.14", numpy_version="2.1.3"),
        "accepted runtime")
    original.require(set(binding["leaves"]) == set(LEAF_TASKS)
        and all(binding["leaves"][role]["task_id"] == task for role, task in LEAF_TASKS.items()),
        "only the three real accepted leaf identities are supported")
    original.require(binding["historical_parent"]["prefix"] == "all4_w10_0950_0975"
        and binding["historical_parent"]["right_count"] is None
        and binding["diagnostic_reference"]["task_id"] == "t7322", "diagnostic role or observed split policy differs")
    inner, lower = binding["settled_comparisons"]["inner"], binding["settled_comparisons"]["outer_lower"]
    original.same(inner, dict(task_id="t10388", lower_task="t8405", source_reference_task="t7322", boundary=.959375,
        accepted_lower_count=55, diagnostic_reference_count=114, boundary_review_passed=True), "settled inner lower comparison")
    original.same(lower, dict(task_id="t4112", sequence=17, parent_prefix="all4_w10_0950_0975", boundary=.95625,
        accepted_count=105, accepted_leaf_prefixes=[binding["leaves"]["first"]["prefix"]], boundary_review_passed=True),
        "settled outer lower comparison")
    for review in (inner, lower):
        original.require(0 <= original.scalar(review, "spectral_match_max_abs") <= original.SPECTRAL_ATOL
            and 0 <= original.scalar(review, "modal_match_max_abs") <= original.MODAL_ATOL,
            "settled comparison does not meet its original rules")
    base = ROOT / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714"
    for role, leaf in binding["leaves"].items():
        prefix = base / "v10k_slepc_slices_r2" / leaf["prefix"]
        for kind in ("json", "npz"):
            original.require(binding["files"][leaf["summary_role"] if kind == "json" else leaf["npz_role"]]["path"]
                == str(prefix) + "." + kind, "accepted leaf scalar file role differs")
    reference = ROOT / ".scheduleurm_runs/stage1_v10k_reference/t4124_reference_postsolve_20261017_20261017T064059Z/staging/t4124_reference_postsolve_20261017_r2"
    parent = base / "v10k_slepc_slices/all4_w10_0950_0975"
    for label, prefix in (("reference", reference), ("parent", parent)):
        for kind in ("json", "npz"):
            record = binding["files"][label + "_" + kind]
            original.require(record["path"] == str(prefix) + "." + kind
                and record["max_bytes"] == (65536 if kind == "json" else 262144), "exact diagnostic scalar file differs")
    original.close(float(binding["parseval_total_energy"]), original.PARSEVAL_TOTAL, "Parseval total", 1e-9)


def scalar_arrays(npz_body, *, value_key, energy_key, np):
    with np.load(io.BytesIO(npz_body), allow_pickle=False) as payload:
        return payload[value_key].copy(), payload[energy_key].copy()


def check_arrays(values, energy, summary, interval, *, original, count=None, reference=False):
    np = original.np
    values, energy = np.asarray(values, dtype=np.float64), np.asarray(energy, dtype=np.float64)
    actual_count = len(values) if values.ndim == 1 else 0
    original.require(values.ndim == 1 and actual_count > 0 and energy.shape == values.shape
        and (count is None or actual_count == count) and np.isfinite(values).all() and np.isfinite(energy).all()
        and np.all(np.diff(values) > 0) and np.all(energy >= 0), "scalar mode count/finite/order/energy differs")
    original.require(values[0] > interval[0] + original.BOUNDARY_ATOL
        and values[-1] < interval[1] - original.BOUNDARY_ATOL, "original scalar endpoint intersects its declared interval")
    if reference:
        original.close(float(summary["diagnostics"]["raw_modal_energy_sum"]), float(np.sum(energy)), "reference raw energy", 1e-9)
    else:
        original.require(summary["n_eigenpairs"] == actual_count, "original scalar summary count differs")
        original.close(original.scalar(summary, "eigenvalue_min"), float(values[0]), "scalar minimum")
        original.close(original.scalar(summary, "eigenvalue_max"), float(values[-1]), "scalar maximum")
        original.close(original.scalar(summary, "modal_energy_sum"), float(np.sum(energy)), "scalar energy", 1e-9)
    return values, energy


def read_sources(binding, original, read=read_small):
    summaries, arrays = {}, {}
    for role, leaf in binding["leaves"].items():
        summary = json.loads(read(binding["files"][leaf["summary_role"]]))
        original.same(summary, dict(binding["common_identity"], status="complete", interval=leaf["interval"],
            n_eigenpairs=leaf["count"], max_relative_residual_allowed=1e-7), "accepted original leaf summary")
        original.close(original.scalar(summary, "parseval_total_energy"), original.PARSEVAL_TOTAL, "Parseval total", 1e-9)
        data = scalar_arrays(read(binding["files"][leaf["npz_role"]]), value_key="eigenvalues", energy_key="modal_energy", np=original.np)
        arrays[role] = check_arrays(*data, summary, leaf["interval"], original=original, count=leaf["count"])
        summaries[role] = summary
    reference = binding["diagnostic_reference"]
    summary = json.loads(read(binding["files"][reference["summary_role"]]))
    original.same(summary, dict(binding["common_identity"], status="reference_residual_failed", reference_only=True,
        interval=reference["interval"]), "failed reference diagnostic-only identity")
    data = scalar_arrays(read(binding["files"][reference["npz_role"]]), value_key=reference["value_key"], energy_key=reference["energy_key"], np=original.np)
    arrays["reference"] = check_arrays(*data, summary, reference["interval"], original=original,
        count=binding["settled_comparisons"]["inner"]["diagnostic_reference_count"], reference=True)
    summaries["reference"] = summary
    parent = binding["historical_parent"]
    summary = json.loads(read(binding["files"][parent["summary_role"]]))
    original.same(summary, dict(binding["common_identity"], interval=parent["interval"]), "historical parent diagnostic identity")
    original.close(original.scalar(summary, "parseval_total_energy"), original.PARSEVAL_TOTAL, "Parseval total", 1e-9)
    data = scalar_arrays(read(binding["files"][parent["npz_role"]]), value_key="eigenvalues", energy_key="modal_energy", np=original.np)
    arrays["parent"] = check_arrays(*data, summary, parent["interval"], original=original)
    summaries["parent"] = summary
    return arrays, summaries


def mode_match(accepted_values, accepted_energy, diagnostic_values, diagnostic_energy, *, original):
    np = original.np
    counts_match = len(accepted_values) == len(diagnostic_values)
    spectral = float(np.max(np.abs(accepted_values - diagnostic_values))) if counts_match and len(accepted_values) else None
    modal = float(np.max(np.abs(accepted_energy - diagnostic_energy))) if counts_match and len(accepted_energy) else None
    passed = counts_match and spectral is not None and spectral <= original.SPECTRAL_ATOL and modal <= original.MODAL_ATOL
    return dict(accepted_count=len(accepted_values), diagnostic_count=len(diagnostic_values), counts_match=counts_match,
        count_difference=len(accepted_values) - len(diagnostic_values), spectral_match_max_abs=spectral,
        modal_match_max_abs=modal, comparison_passed=bool(passed))


def compare_tree(binding, arrays, summaries, original):
    """Two genuinely new matches; the t10388/t4112 comparisons are not rerun."""
    np = original.np
    av, ae = arrays["first"]
    lv, le = arrays["inner_lower"]
    uv, ue = arrays["inner_upper"]
    rv, re = arrays["reference"]
    pv, pe = arrays["parent"]
    cut1, cut2, end = .95625, .959375, .9625
    inner_review = binding["settled_comparisons"]["inner"]
    lower_review = binding["settled_comparisons"]["outer_lower"]
    inner_v, inner_e = np.concatenate((lv, uv)), np.concatenate((le, ue))
    outer_v, outer_e = np.concatenate((av, inner_v)), np.concatenate((ae, inner_e))
    reference_right = rv > cut2
    new_upper_match = mode_match(uv, ue, rv[reference_right], re[reference_right], original=original)
    middle = (pv > cut1) & (pv < end)
    new_middle_match = mode_match(inner_v, inner_e, pv[middle], pe[middle], original=original)
    parent_left, parent_right = pv < end, pv > end
    def separated(values, cut):
        return bool(np.all(np.abs(values - cut) > original.BOUNDARY_ATOL))
    inner_boundary = bool(lv[-1] < cut2 - original.BOUNDARY_ATOL and uv[0] > cut2 + original.BOUNDARY_ATOL
        and separated(rv, cut2) and np.all(np.diff(inner_v) > 0))
    outer_join = bool(av[-1] < cut1 - original.BOUNDARY_ATOL and inner_v[0] > cut1 + original.BOUNDARY_ATOL
        and separated(pv, cut1) and np.all(np.diff(outer_v) > 0))
    parent_boundary = bool(np.any(parent_left) and np.any(parent_right) and separated(pv, end)
        and outer_v[-1] < end - original.BOUNDARY_ATOL
        and (not np.any(parent_right) or pv[parent_right][0] > end + original.BOUNDARY_ATOL))
    parent_lower_count_matches = int(np.count_nonzero(parent_left)) == len(outer_v)
    settled_counts_match = (int(np.count_nonzero(rv < cut2)) == inner_review["accepted_lower_count"]
        and len(rv) == inner_review["diagnostic_reference_count"]
        and int(np.count_nonzero(pv < cut1)) == lower_review["accepted_count"]
        and len(pv) == lower_review["parent_diagnostic_count"])
    passed = bool(new_upper_match["comparison_passed"] and new_middle_match["comparison_passed"]
        and inner_boundary and outer_join and parent_boundary and parent_lower_count_matches and settled_counts_match)
    return dict(comparison_passed=passed,
        disposition="SCALAR_CONSISTENCY_PASS_PENDING_INDEPENDENT_ACCEPTANCE" if passed else "SCALAR_DISAGREEMENT_HOLD",
        inner_tree=dict(interval=[cut1, end], accepted_leaf_tasks=["t8405", "t10575"], accepted_count=len(inner_v),
            modal_energy_sum=float(np.sum(inner_e)), lower_match_reused_from="t10388", lower_match_recomputed=False,
            new_upper_to_failed_reference_diagnostic=new_upper_match, boundary=cut2, boundary_geometry_passed=inner_boundary,
            actual_left_max=float(lv[-1]), actual_right_min=float(uv[0]), actual_gap=float(uv[0] - lv[-1])),
        replacement_tree=dict(interval=[.95, end], accepted_leaf_tasks=["t0264", "t8405", "t10575"], accepted_count=len(outer_v),
            modal_energy_sum=float(np.sum(outer_e)), lower_match_reused_from="t4112", lower_match_recomputed=False,
            new_inner_to_historical_parent_middle=new_middle_match, original_join=cut1, original_join_geometry_passed=outer_join,
            actual_left_max=float(av[-1]), actual_right_min=float(inner_v[0]), actual_gap=float(inner_v[0] - av[-1])),
        historical_parent_boundary=dict(parent_prefix="all4_w10_0950_0975", interval=[.95, .975], boundary=end,
            actual_parent_count=len(pv), actual_lower_count=int(np.count_nonzero(parent_left)),
            actual_right_count=int(np.count_nonzero(parent_right)), accepted_replacement_count=len(outer_v),
            lower_count_matches_accepted_replacement=parent_lower_count_matches, boundary_geometry_passed=parent_boundary,
            accepted_lower_max=float(outer_v[-1]), parent_lower_max=float(pv[parent_left][-1]) if np.any(parent_left) else None,
            parent_right_min=float(pv[parent_right][0]) if np.any(parent_right) else None,
            actual_shared_gap=float(pv[parent_right][0] - outer_v[-1]) if np.any(parent_right) else None,
            historical_residual_max=summaries["parent"].get("relative_residual_max"),
            original_lower_spectral_match_reused=lower_review["spectral_match_max_abs"],
            original_lower_modal_match_reused=lower_review["modal_match_max_abs"]),
        settled_comparison_counts_still_bound=bool(settled_counts_match),
        new_per_mode_comparisons=2, failed_reference_or_historical_parent_accepted=False,
        accepted_leaves_revalidated=False, independent_spectral_completeness_witness=False,
        full_stage1_or_energy_promoted=False, sequence18_submitted_or_authorized=False,
        downstream_dependency_hold=True)


def write_new(path, value):
    body = (json.dumps(value, sort_keys=True, allow_nan=False) + "\n").encode()
    if len(body) > 65536:
        raise RuntimeError("small seq17 comparison output required")
    with path.open("xb") as stream:
        stream.write(body)


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="SEQ17_REPLACEMENT_TREE_NOT_EXECUTED", output=str(OUTPUT), cpu=1, memory_mib=1024)))
        return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r"t\d+", task) is None or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path.cwd().resolve() != Path(ROOT).resolve() or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("actual Scheduleurm CPU node/original runtime/fixed new source context required")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if available < MEMORY_BYTES // 1024 or affinity < 1:
        raise RuntimeError("one affinity CPU and1GiB available required")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    spec = importlib.util.spec_from_file_location("original_seq17_scalar_comparison_math", Path(OLD_COMPARISON))
    original = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(original)
    if (sys.version.split()[0], original.np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("accepted Python/NumPy runtime differs")
    binding = json.loads(Path(BINDING).read_text(encoding="utf-8"))
    validate_binding(binding, original)
    Path(OUTPUT).mkdir()
    identity = dict(schema=NAME, sequence=17, scheduler_task_id=task, node=node, uid=1004, gid=1008,
        accepted_leaf_task_ids=list(LEAF_TASKS.values()), reused_comparison_task_ids=["t10388", "t4112"],
        failed_reference_task_id="t7322", original_pure_comparator=str(OLD_COMPARISON),
        runtime=dict(python=sys.version.split()[0], numpy=original.np.__version__),
        start_resources=dict(allocated_cpu_count=1, affinity_cpu_count=affinity, mem_available_kib=available,
            virtual_limit_bytes=MEMORY_BYTES))
    write_new(Path(OUTPUT / "intent.json"), dict(identity, state="CONSUMED_BEFORE_NEW_SCALAR_ARRAY_COMPARISON"))
    arrays, summaries = read_sources(binding, original)
    comparison = compare_tree(binding, arrays, summaries, original)
    report = dict(identity, state="SEQ17_REPLACEMENT_TREE_SCALAR_COMPARISON_FINISHED", comparison=comparison,
        comparison_passed=comparison["comparison_passed"],
        original_scalar_files={role: record["path"] for role, record in binding["files"].items()},
        scalar_fields_read=["eigenvalues", "modal_energy", "raw_eigenvalues", "raw_modal_energy"],
        old_comparator_targets_modified=False, new_hashes_computed=False, eigenvectors_or_matrix_read=False,
        residual_validator_or_eigensolver_run=False, failed_reference_or_historical_parent_accepted=False,
        accepted_leaves_revalidated=False, scientific_acceptance=False, full_stage1_or_energy_promoted=False,
        sequence18_submitted_or_authorized=False, arrays_returned_to_local=False,
        exit_zero_means_comparison_executed_not_scientific_agreement=True)
    write_new(Path(OUTPUT / "complete.json"), report)
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
