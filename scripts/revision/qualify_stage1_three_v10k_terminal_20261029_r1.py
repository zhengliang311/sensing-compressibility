"""Focused local main disposition of the first three V10k terminal originals."""
import argparse
import json
import math
from pathlib import Path
import re
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readback_stage1_three_v10k_terminal_once_20261029_r1 as readback
from readback_stage1_v10k_seq18_lower1_t18549_once_20261023_r1 import terminal_summary

LOCAL = readback.LOCAL
BASE = LOCAL / "logs/stage1_three_v10k_terminal_main_disposition_20261029_r1"


def require(value, expected, label):
    if any(type(value.get(key)) is not type(wanted) or value[key] != wanted for key, wanted in expected.items()):
        raise ValueError(label + " differs")


def finite_number(value, key):
    number = value.get(key)
    if type(number) not in (int, float) or not math.isfinite(number):
        raise ValueError("original scalar is not finite: " + key)
    return number


def worker_identity(item, manifest, worker):
    wanted = readback.binding.expected_metadata(item, manifest)
    require(worker, wanted, "original worker scientific identity/settings")
    require(worker, dict(dependency_sha256=manifest["scientific_dependencies"], cleanup_error=None), "original dependency binding/cleanup")
    return wanted


def solver_record(item, files, state):
    value = terminal_summary(files["solver.stdout.log"].decode("utf-8"))
    target = readback.dispatch.TARGETS[item["key"]]
    require(value, dict(status=state, scale_id="tamu_voltage_N10000", subset="L1+L2+L3+L4", system="power", layer_count=4,
        spectral_contract="parseval_full_lifted_projector_v2", backend="slepc-3.14.2-krylovschur-spectrum-slicing",
        matrix_sha256="ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1",
        cache_path="data/path_b_cache_fullscale/tamu_voltage_full2016_N10000.pkl", matrix_shape=[40000, 40000], matrix_nnz=67942238,
        omega=10.0, tol=1e-9, max_relative_residual_allowed=1e-7, interval=target["interval"],
        validation=dict(performed=False, reason="not requested")), "original terminal solver contract")
    if type(value.get("n_eigenpairs")) is not int or value["n_eigenpairs"] <= 0:
        raise ValueError("original observed positive pair count required; no expected count is inferred")
    for key in ("eps_converged_reason", "eps_iteration_count"):
        if type(value.get(key)) is not int or value[key] <= 0: raise ValueError("original solver did not report normal convergence")
    minimum, maximum, residual = [finite_number(value, key) for key in ("eigenvalue_min", "eigenvalue_max", "relative_residual_max")]
    gaps = [minimum - target["interval"][0], target["interval"][1] - maximum]
    if minimum > maximum or residual < 0: raise ValueError("original spectral endpoints/residual malformed")
    fraction, total, modal = [finite_number(value, key) for key in ("captured_energy_fraction", "parseval_total_energy", "modal_energy_sum")]
    if (not 0 <= fraction <= 1 or total <= 0 or modal < 0 or not math.isclose(total, 15915.344416774478, rel_tol=1e-12, abs_tol=1e-9)
            or not math.isclose(fraction, modal / total, rel_tol=1e-12, abs_tol=1e-15)):
        raise ValueError("original scalar Parseval relation differs")
    return value, gaps


def qualify_success(item, manifest, files):
    if list(files) != list(readback.SUCCESS_NAMES): raise ValueError("exact seven first-copied originals required")
    worker, published, claim, canonical = [json.loads(files[name]) for name in readback.SUCCESS_NAMES[:4]]
    wanted = worker_identity(item, manifest, worker)
    for record in (published, claim):
        require(record, wanted, "original publication/claim identity")
        require(record, dict(dependency_sha256=manifest["scientific_dependencies"]), "published scientific source/input binding")
    if published != claim: raise ValueError("original publication and claim are not identical")
    require(worker, dict(exit_code=0, solver_returncode=0, status="complete", reason="scientific_result_published"), "original successful worker exit")
    require(published, dict(state="COMPLETED", json_published_last=True), "original completed atomic publication")
    source_paths = readback.paths(item, 0); canonical_json = source_paths["canonical.json"]
    require(published, dict(canonical=dict(json=canonical_json, npz=canonical_json[:-5] + ".npz", time=source_paths["canonical.time.txt"])), "original canonical publication paths")
    solver, gaps = solver_record(item, files, "complete")
    if canonical != solver: raise ValueError("original canonical/final stdout differ")
    if solver["relative_residual_max"] > 1e-7 or min(gaps) <= 1e-8:
        raise ValueError("original child residual gate or boundary exclusion failed")
    require(published, dict(validation={key: solver[key] for key in (
        "n_eigenpairs", "eigenvalue_min", "eigenvalue_max", "relative_residual_max", "captured_energy_fraction")}),
        "original compute-node all-record validation summary")
    time_text = files["canonical.time.txt"].decode("utf-8")
    timed = [line.strip() for line in time_text.splitlines() if line.strip().startswith("Command being timed: ")]
    if len(timed) != 1 or re.search(r"(?m)^\s*Exit status: 0\s*$", time_text) is None or files["solver.stderr.log"]:
        raise ValueError("original GNU time/successful exit/empty stderr disagree")
    command = shlex.split(timed[0].split(": ", 1)[1][1:-1])
    solver_path = readback.dispatch.ROOT + "/code_snapshots/stage1_v10k_seq17_half1_direct_20261015/scripts/revision/stage1_slepc_spectrum_slice.py"
    def option(name):
        for index, value in enumerate(command):
            if value == name: return command[index + 1]
            if value.startswith(name + "="): return value.split("=", 1)[1]
        raise ValueError("original GNU time solver option absent: " + name)
    if (command[:3] != [readback.dispatch.PYTHON, "-u", solver_path]
            or option("--registry") != "configs/fullscale_systems_registry.csv" or option("--scale-id") != solver["scale_id"]
            or option("--subset") != solver["subset"] or float(option("--omega")) != 10.0
            or [float(option("--lower")), float(option("--upper"))] != manifest["interval"]
            or float(option("--tol")) != 1e-9 or float(option("--max-relative-residual")) != 1e-7
            or option("--out-prefix") != ".scheduleurm_runs/stage1_v10k/" + item["run"] + "/staging/" + manifest["prefix"]):
        raise ValueError("original GNU time fixed solver/interval/output contract differs")
    return dict(state="MAIN_PASS_CHILD_ONLY_PENDING_INDEPENDENT_ACCEPTANCE", main="PASS", observed_count=solver["n_eigenpairs"],
        n_eigenpairs=solver["n_eigenpairs"], expected_count=None, max_relative_residual=solver["relative_residual_max"],
        eigenvalue_min=solver["eigenvalue_min"], eigenvalue_max=solver["eigenvalue_max"], boundary_distances=gaps,
        captured_energy_fraction=solver["captured_energy_fraction"], modal_energy_sum=solver["modal_energy_sum"],
        original_outer_all_record_validation_relied_on=True, canonical_stdout_publication_claim_worker_time_agree=True,
        scientific_child_acceptance_pending_independent=True, scientific_acceptance=False)


def qualify_failure(item, manifest, files):
    if list(files) != list(readback.FAILURE_NAMES): raise ValueError("exact three newly copied failure originals required")
    worker = json.loads(files["run_exit.json"]); worker_identity(item, manifest, worker)
    require(worker, dict(exit_code=1, solver_returncode=1, status="solver_failed", reason="solver_returncode_1"), "original numerical-failure worker exit")
    solver, gaps = solver_record(item, files, "quality_gate_failed"); residual = solver["relative_residual_max"]
    if residual <= 1e-7: raise ValueError("failed solver summary does not exceed unchanged residual gate")
    stderr = files["solver.stderr.log"].decode("utf-8")
    expected_error = f"RuntimeError: relative residual quality gate failed: {residual:.6e} > {1e-7:.6e}"
    if stderr.splitlines()[-1] != expected_error: raise ValueError("original complete residual RuntimeError does not match solver summary")
    return dict(state="CONFIRMED_TERMINAL_NUMERICAL_RESIDUAL_FAILURE_NOT_ACCEPTED", main="PASS_FAILURE_CLASSIFICATION_ONLY",
        observed_diagnostic_count=solver["n_eigenpairs"], expected_count=None, failed_count_is_completeness_evidence=False,
        max_relative_residual=residual, eps_converged_reason=solver["eps_converged_reason"], eps_iteration_count=solver["eps_iteration_count"],
        solver_status=solver["status"], worker_status=worker["status"], reason=worker["reason"],
        runtime_error_matches=True, transport_auth_dependency_or_watchdog_failure=False, scientific_acceptance=False)


def qualify_all():
    if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError("canonical project cwd required")
    copied = json.loads(Path(str(readback.BASE) + ".disposition.json").read_text(encoding="utf-8"))
    require(copied, dict(state="FIXED_THREE_TERMINAL_SMALL_ORIGINALS_FIRST_COLLECTED_NOT_SCIENTIFIC_ACCEPTANCE",
        tasks=[row["task"] for row in readback.TARGETS], remote_requests=3, scientific_acceptance=False), "first complete fixed-three readback")
    captures = copied.get("captures", [])
    if [row.get("task_id") for row in captures] != copied["tasks"]: raise ValueError("exact ordered three first-copy dispositions required")
    reports = []
    for item, capture in zip(readback.TARGETS, captures):
        c = readback.dispatch.context(item["key"]); manifest = readback.dispatch.load(c, "manifest")
        code = 0 if item["task"] == "t21122" else 1
        names = readback.SUCCESS_NAMES if code == 0 else readback.FAILURE_NAMES
        require(capture, dict(state="TERMINAL_SMALL_ORIGINALS_FIRST_COPIED_PENDING_FOCUSED_DISPOSITION", task_id=item["task"],
            target_key=item["key"], node=item["node"], run_id=item["run"], prefix=manifest["prefix"], interval=manifest["interval"],
            original_exit_code=code, original_exit_token_matches=True, arrays_read=False, new_hashes=False,
            initial_chain_read=False, scientific_acceptance=False), "original first-copy target disposition")
        if [row.get("name") for row in capture.get("files", [])] != list(names) or any(row.get("first_copy_bytes_compared") is not True for row in capture["files"]):
            raise ValueError("complete first-copy records required; settled copy comparison is not repeated")
        destination = readback.DESTINATION / item["task"]
        if capture.get("destination") != str(destination.relative_to(LOCAL)).replace("\\", "/"):
            raise ValueError("fixed original destination differs")
        files = {name: (destination / name).read_bytes() for name in names}
        report = qualify_success(item, manifest, files) if code == 0 else qualify_failure(item, manifest, files)
        report.update(task_id=item["task"], target_key=item["key"], node=item["node"], run_id=item["run"], prefix=manifest["prefix"],
            interval=manifest["interval"], original_exit_code=code, original_exit_token_matches=True, tol=1e-9, residual_gate=1e-7,
            boundary_exclusion=1e-8, original_directory=str(destination.relative_to(LOCAL)).replace("\\", "/"),
            new_arrays_validator_or_hashes=False, parent_full_stage1_or_energy_promoted=False, new_execution_authorized=False)
        reports.append(report)
    return dict(state="THREE_TERMINAL_MAIN_DISPOSITIONS_COMPLETE_PENDING_INDEPENDENT", tasks=copied["tasks"], results=reports,
        new_remote_requests=0, new_scientific_computations=0, global_count_promotion=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--execute", action="store_true"); args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="FIXED_THREE_LOCAL_MAIN_QUALIFICATION_PREPARED_ONLY", remote_requests=0))); return 0
    code = 2
    try: report = qualify_all(); code = 0
    except Exception as exc: report = dict(state="HOLD_FIXED_THREE_LOCAL_MAIN_QUALIFICATION", error_type=type(exc).__name__, error=str(exc))
    with Path(str(BASE) + ".json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, allow_nan=False); stream.write("\n")
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
