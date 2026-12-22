"""New seq17 scalar comparison with the actual failed-reference summary schema."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1_v10k_seq17_replacement_tree_scalar_20261020_r4"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
SNAPSHOT = ROOT / "code_snapshots" / NAME
BINDING = SNAPSHOT / (NAME + ".json")
OUTPUT = ROOT / "logs" / NAME
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
OLD_COMPARISON = ROOT / "code_snapshots/stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1/stage1_v10k_postpilot_parent_comparison_20261007.py"
TREE_MATH = ROOT / "code_snapshots/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3.py"
REFERENCE_SOLVER = str(ROOT / "code_snapshots/stage1_v10k_seq17_half1_direct_20261015/scripts/revision/stage1_slepc_spectrum_slice.py")
MEMORY_BYTES = 1024**3
LEAF_TASKS = {"first": "t0264", "inner_lower": "t8405", "inner_upper": "t10575"}


def load_source(name, path):
    spec = importlib.util.spec_from_file_location(name, Path(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reference_identity(binding):
    """These fields occur in the retained6748B summary; it has no matrix digest."""
    return dict(scale_id="tamu_voltage_N10000", subset="L1+L2+L3+L4", omega=10.0,
        spectral_contract="parseval_full_lifted_projector_v2", tol=1e-9, interval=[.95625, .9625],
        status="reference_residual_failed", reference_only=True, system="power",
        cache_path="data/path_b_cache_fullscale/tamu_voltage_full2016_N10000.pkl",
        matrix_shape=[40000, 40000], matrix_nnz=67942238, source_solver=REFERENCE_SOLVER,
        max_relative_residual_allowed=1e-7, n_eigenpairs=114,
        reference_scalar_archive=binding["files"]["reference_npz"]["path"],
        reference_scalar_archive_reference_only=True,
        runtime=dict(python="3.10.14", numpy="2.1.3", petsc="3.14.0", slepc="3.14.2"))


def validate_binding(binding, original, tree):
    original.require(binding.get("schema") == NAME and binding.get("root") == str(ROOT)
        and binding.get("sequence") == 17 and set(binding.get("files", {})) == tree.FILE_ROLES,
        "fixed new seq17 replacement-tree binding differs")
    original.same(binding["common_identity"], dict(original.IDENTITY, tol=1e-9), "original scientific identity")
    original.same(binding["runtime"], dict(python_executable=str(PYTHON), python_version="3.10.14", numpy_version="2.1.3"), "accepted runtime")
    original.require(binding["original_tree_math"] == dict(path=str(TREE_MATH), existing_observed_size=18217),
        "unchanged installed tree-comparison math differs")
    original.require(set(binding["leaves"]) == set(LEAF_TASKS)
        and all(binding["leaves"][role]["task_id"] == task for role, task in LEAF_TASKS.items()),
        "only the three real accepted leaf identities are supported")
    original.require(binding["historical_parent"]["prefix"] == "all4_w10_0950_0975"
        and binding["historical_parent"]["right_count"] is None
        and binding["diagnostic_reference"]["task_id"] == "t7322", "diagnostic role or observed split policy differs")
    inner, lower = binding["settled_comparisons"]["inner"], binding["settled_comparisons"]["outer_lower"]
    original.same(inner, dict(task_id="t10388", lower_task="t8405", source_reference_task="t7322", boundary=.959375,
        accepted_lower_count=55, diagnostic_reference_count=114, boundary_review_passed=True), "settled inner comparison")
    original.same(lower, dict(task_id="t4112", sequence=17, parent_prefix="all4_w10_0950_0975", boundary=.95625,
        accepted_count=105, accepted_leaf_prefixes=[binding["leaves"]["first"]["prefix"]], boundary_review_passed=True),
        "settled outer lower comparison")
    for review in (inner, lower):
        original.require(0 <= original.scalar(review, "spectral_match_max_abs") <= original.SPECTRAL_ATOL
            and 0 <= original.scalar(review, "modal_match_max_abs") <= original.MODAL_ATOL,
            "settled comparison does not meet its original rules")
    base = ROOT / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714"
    for leaf in binding["leaves"].values():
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
    original.require(binding["diagnostic_reference"]["summary_identity"] == reference_identity(binding),
        "real source/axes/settings reference binding differs")
    original.close(float(binding["parseval_total_energy"]), original.PARSEVAL_TOTAL, "Parseval total", 1e-9)


def validate_reference_summary(summary, binding, original):
    original.same(summary, reference_identity(binding), "failed reference actual source/axes/settings")
    original.require("raw_eigenvalues" in summary["reference_scalar_archive_fields"]
        and "raw_modal_energy" in summary["reference_scalar_archive_fields"]
        and summary["raw_baseline_residual_requirement_satisfied"] is False
        and original.scalar(summary, "raw_true_relative_residual_max") > 1e-7,
        "failed reference raw scalar role differs")
    original.same(summary["diagnostics"], dict(n_eigenpairs=114, reference_only=True, diagnostics_complete=True),
        "failed reference diagnostic metadata")
    original.close(original.scalar(summary["diagnostics"], "parseval_total_energy"), original.PARSEVAL_TOTAL,
        "reference Parseval total", 1e-9)
    return dict(method="ORIGINAL_SOURCE_AXES_AND_SETTINGS", matrix_digest_from_reference_summary_claimed=False,
        matrix_digest_present_in_summary="matrix_sha256" in summary, source_solver=summary["source_solver"],
        cache_path=summary["cache_path"], matrix_shape=summary["matrix_shape"], matrix_nnz=summary["matrix_nnz"],
        failed_reference_diagnostic_only=True, independent_completeness_witness=False)


def read_sources(binding, original, tree):
    summaries, arrays = {}, {}
    for role, leaf in binding["leaves"].items():
        summary = json.loads(tree.read_small(binding["files"][leaf["summary_role"]]))
        original.same(summary, dict(binding["common_identity"], status="complete", interval=leaf["interval"],
            n_eigenpairs=leaf["count"], max_relative_residual_allowed=1e-7), "accepted original leaf summary")
        original.close(original.scalar(summary, "parseval_total_energy"), original.PARSEVAL_TOTAL, "Parseval total", 1e-9)
        data = tree.scalar_arrays(tree.read_small(binding["files"][leaf["npz_role"]]), value_key="eigenvalues", energy_key="modal_energy", np=original.np)
        arrays[role] = tree.check_arrays(*data, summary, leaf["interval"], original=original, count=leaf["count"])
        summaries[role] = summary
    reference = binding["diagnostic_reference"]
    summary = json.loads(tree.read_small(binding["files"][reference["summary_role"]]))
    reference_binding = validate_reference_summary(summary, binding, original)
    data = tree.scalar_arrays(tree.read_small(binding["files"][reference["npz_role"]]), value_key=reference["value_key"],
        energy_key=reference["energy_key"], np=original.np)
    arrays["reference"] = tree.check_arrays(*data, summary, reference["interval"], original=original,
        count=binding["settled_comparisons"]["inner"]["diagnostic_reference_count"], reference=True)
    summaries["reference"] = summary
    parent = binding["historical_parent"]
    summary = json.loads(tree.read_small(binding["files"][parent["summary_role"]]))
    original.same(summary, dict(binding["common_identity"], interval=parent["interval"]), "historical parent diagnostic identity")
    original.close(original.scalar(summary, "parseval_total_energy"), original.PARSEVAL_TOTAL, "Parseval total", 1e-9)
    data = tree.scalar_arrays(tree.read_small(binding["files"][parent["npz_role"]]), value_key="eigenvalues", energy_key="modal_energy", np=original.np)
    arrays["parent"] = tree.check_arrays(*data, summary, parent["interval"], original=original)
    summaries["parent"] = summary
    return arrays, summaries, reference_binding


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--write", action="store_true")
    if not parser.parse_args(argv).write:
        print(json.dumps(dict(state="SEQ17_R4_NOT_EXECUTED", output=str(OUTPUT))))
        return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r"t\d+", task) is None or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path.cwd().resolve() != Path(ROOT).resolve() or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("actual Scheduleurm CPU node/original runtime/fixed r4 source required")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if available < MEMORY_BYTES // 1024 or affinity < 1:
        raise RuntimeError("one affinity CPU and1GiB available required")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    original = load_source("original_parent_math", OLD_COMPARISON)
    tree = load_source("unchanged_seq17_tree_math", TREE_MATH)
    if (sys.version.split()[0], original.np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("accepted Python/NumPy runtime differs")
    binding = json.loads(Path(BINDING).read_text(encoding="utf-8"))
    validate_binding(binding, original, tree)
    Path(OUTPUT).mkdir()
    identity = dict(schema=NAME, sequence=17, scheduler_task_id=task, node=node, uid=1004, gid=1008,
        accepted_leaf_task_ids=list(LEAF_TASKS.values()), reused_comparison_task_ids=["t10388", "t4112"],
        failed_reference_task_id="t7322", original_pure_comparator=str(OLD_COMPARISON), original_tree_math=str(TREE_MATH),
        runtime=dict(python=sys.version.split()[0], numpy=original.np.__version__),
        start_resources=dict(allocated_cpu_count=1, affinity_cpu_count=affinity, mem_available_kib=available, virtual_limit_bytes=MEMORY_BYTES))
    tree.write_new(Path(OUTPUT / "intent.json"), dict(identity, state="CONSUMED_BEFORE_NEW_SCALAR_ARRAY_COMPARISON"))
    arrays, summaries, reference_binding = read_sources(binding, original, tree)
    comparison = tree.compare_tree(binding, arrays, summaries, original)
    report = dict(identity, state="SEQ17_REPLACEMENT_TREE_SCALAR_COMPARISON_FINISHED", comparison=comparison,
        comparison_passed=comparison["comparison_passed"], diagnostic_reference_binding=reference_binding,
        original_scalar_files={role: record["path"] for role, record in binding["files"].items()},
        scalar_fields_read=["eigenvalues", "modal_energy", "raw_eigenvalues", "raw_modal_energy"],
        old_comparator_targets_modified=False, new_hashes_computed=False, eigenvectors_or_matrix_read=False,
        residual_validator_or_eigensolver_run=False, failed_reference_or_historical_parent_accepted=False,
        accepted_leaves_revalidated=False, scientific_acceptance=False, full_stage1_or_energy_promoted=False,
        sequence18_submitted_or_authorized=False, arrays_returned_to_local=False,
        exit_zero_means_comparison_executed_not_scientific_agreement=True)
    tree.write_new(Path(OUTPUT / "complete.json"), report)
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
