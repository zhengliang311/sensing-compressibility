"""Unique scalar-only L5 convergence after all33 original exits and coordinates."""
import argparse
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_l5_missing_three_scales_once_20261020_r2 as dispatch
import readback_stage1_l5_missing_three_scales_once_20261020_r2 as readback

OUTPUT = dispatch.LOCAL / "logs/stage1_l5_missing_three_scales_scalar_merge_20261020_r2.json"


def _near(a, b):
    return math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-12)


def converge(config, targets, records, baseline_by_case):
    if len(records) != 33 or len(targets) != 33 or [record.get("target") for record in records] != targets:
        raise ValueError("one exact original record for every distinct frozen L5 coordinate required")
    by_case = {case: [] for case in config["cases"]}
    source_energy = {}
    for record, target in zip(records, targets):
        case = target["case"]; item = config["cases"][case]; count = len(target["subset"].split("+"))
        if (record.get("schema") != dispatch.NAME or record.get("state") != "STATIC_L5_NATURAL_SHARD_CANDIDATE_PUBLISHED"
                or record.get("source_cache") != item["cache"] or record.get("N") != item["N"] or record.get("T") != item["T"]
                or record.get("n_modes_max") != item["n_modes_max"] or record.get("subset_size") != count
                or record.get("baseline_reference") != str(dispatch.worker.SNAPSHOT / item["snapshot_baseline"])
                or record.get("baseline_rows_reused_without_recomputation") != baseline_by_case[case]
                or record.get("spectral_contract") != config["spectral_contract"] or record.get("decomposition_count") != 1
                or record.get("epsilon_decompositions_shared") is not True
                or any(record.get(key) is not False for key in ("static_baseline_recomputed", "new_hashes_computed", "arrays_published", "stage1b_or_stage2_science", "scientific_acceptance", "global_count_promotion"))):
            raise ValueError("new L5 original source, baseline, dimension or scientific scope differs")
        quality = record["quality"]
        residual, gram = quality["maximum_relative_residual"], quality["gram_max_abs_error"]
        valid = (quality.get("finite") is True and quality.get("ascending") is True
            and isinstance(residual, (int, float)) and math.isfinite(residual) and 0 <= residual <= 1e-7
            and isinstance(gram, (int, float)) and math.isfinite(gram) and 0 <= gram <= 1e-7)
        if quality.get("numerical_candidate") is not valid:
            raise ValueError("reported L5 numerical-quality disposition differs from actual scalar diagnostics")
        modes = record["modes_returned"]
        if type(modes) is not int or not 1 <= modes <= min(item["n_modes_max"], item["N"] * count):
            raise ValueError("new L5 returned spectral extent differs")
        total = float(record["total_full_lifted_energy"])
        if not math.isfinite(total) or total <= 0:
            raise ValueError("full lifted Parseval denominator is missing")
        per_node_energy = total / count
        if case in source_energy and not math.isclose(source_energy[case], per_node_energy, rel_tol=1e-10, abs_tol=1e-8):
            raise ValueError("L5 configurations do not share the same full node-signal denominator")
        source_energy[case] = per_node_energy
        points = record["results"]
        if [point["epsilon"] for point in points] != config["epsilons"]:
            raise ValueError("L5 epsilon coordinate set/order differs")
        previous_rank = modes + 1
        for point in points:
            rank = point["r_super"]
            if (type(rank) is not int or not 1 <= rank <= modes or rank > previous_rank
                    or type(point["resolved"]) is not bool or point.get("cap_hit") is not (not point["resolved"])
                    or not _near(point["k_star"], rank / count) or not _near(point["rho"], 1 - rank / (item["N"] * count))):
                raise ValueError("new L5 rank/Parseval dimension/resolution scalars differ")
            previous_rank = rank
        by_case[case].append((record, valid))
    summaries = []
    for case, pairs in by_case.items():
        item = config["cases"][case]
        if len(pairs) != item["expected_natural_shards"]:
            raise ValueError("case lacks original L5 natural coordinates")
        for index, eps in enumerate(config["epsilons"]):
            baseline = next(row for row in baseline_by_case[case] if float(row["epsilon"]) == eps)
            resolved = [(record, record["results"][index]) for record, valid in pairs if valid and record["results"][index]["resolved"]]
            unresolved = [(record, record["results"][index]) for record, valid in pairs if valid and not record["results"][index]["resolved"]]
            failed = [record["target"]["key"] for record, valid in pairs if not valid]
            best = max(resolved, key=lambda pair: (pair[1]["rho"], -pair[0]["subset_size"])) if resolved else None
            baseline_rho = float(baseline["best_rho"])
            upper = max((point["rho"] for _, point in unresolved), default=None)
            best_l5 = None if best is None else dict(key=best[0]["target"]["key"], subset=best[0]["target"]["subset"],
                omega=best[0]["target"]["omega"], **best[1])
            best_union_rho = max(baseline_rho, best_l5["rho"] if best_l5 else -math.inf)
            certified = not failed and (upper is None or best_union_rho >= upper - 1e-12)
            summaries.append(dict(case=case, scale_id=item["scale_id"], epsilon=eps, natural_coordinates=len(pairs),
                quality_pass_coordinates=sum(valid for _, valid in pairs), resolved_quality_pass_coordinates=len(resolved),
                unresolved_quality_pass_keys=[record["target"]["key"] for record, _ in unresolved], failed_quality_keys=failed,
                best_resolved_L5=best_l5, accepted_static_baseline=baseline,
                L5_delta_rho_vs_accepted_static=None if best_l5 is None else best_l5["rho"] - baseline_rho,
                maximum_valid_unresolved_rho_upper_bound=upper, best_including_accepted_static_rho=best_union_rho,
                best_including_accepted_static_certified_by_original_upper_bound_rule=certified,
                all_L5_coordinates_numerically_resolved=not failed and not unresolved,
                scope="static_full_window_projector_ablation_not_sensor_quantity_or_held_mechanism",
                global_count_promotion=False))
    return dict(schema=dispatch.NAME + "_scalar_merge", state="THIRTY_THREE_COORDINATES_CONVERGED_FOR_INDEPENDENT_L5_ASSESSMENT_ONLY",
        coordinates=33, summaries=summaries, node_signal_full_energy_by_case=source_energy,
        numerical_quality_failed_keys=[record["target"]["key"] for record in records if not record["quality"]["numerical_candidate"]],
        actual_old_baseline_recomputation=False, new_spectrum_projection_or_hash=False,
        arrays_read=False, scientific_acceptance=False, global_count_promotion=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--execute", action="store_true"); args = parser.parse_args(argv)
    if not args.execute or Path.cwd().resolve() != dispatch.LOCAL.resolve():
        raise ValueError("canonical cwd and explicit unique scalar merge required")
    config, targets = dispatch.definition()
    copied = json.loads(Path(str(readback.BASE) + ".disposition.json").read_text(encoding="utf-8"))
    receipts = json.loads(Path(str(dispatch.BASE) + ".receipts.json").read_text(encoding="utf-8"))
    if (copied.get("state") != "THIRTY_THREE_L5_FIRST_SMALL_ORIGINALS_COPIED_PENDING_ACCEPTANCE"
            or len(copied.get("originals", [])) != 33 or len(receipts) != 33
            or [row["key"] for row in copied["originals"]] != [target["key"] for target in targets]):
        raise ValueError("all33 original exit-checked first copies are required before convergence")
    records = []
    for target, original, receipt in zip(targets, copied["originals"], receipts):
        capture = json.loads(Path(str(readback.BASE) + "." + target["key"] + "_result.json").read_text(encoding="utf-8"))
        observed = json.loads(capture["stdout"])
        expected_path = readback.DESTINATION / target["key"] / "complete.json"
        if (capture.get("returncode") != 0 or capture.get("stderr") or observed.get("original_exit_code") != 0
                or observed.get("original_exit_identity_matches") is not True or observed.get("task_id") != receipt["task_id"]
                or original.get("first_copy_bytes_compared") is not True or original["task_id"] != receipt["task_id"]
                or dispatch.LOCAL / original["local_path"] != expected_path or receipt.get("target") != target):
            raise ValueError("one original exit/token and byte-verified copy must bind each sole L5 task")
        record = json.loads(expected_path.read_text(encoding="utf-8"))
        if record.get("scheduler_task_id") != receipt["task_id"] or record.get("node") != original["node"]:
            raise ValueError("new L5 original publication belongs to another actual task/node")
        records.append(record)
    baselines = {case: dispatch.worker.baseline_rows(dispatch.LOCAL / item["accepted_baseline"], item) for case, item in config["cases"].items()}
    report = converge(config, targets, records, baselines)
    with OUTPUT.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, allow_nan=False); stream.write("\n")
    print(json.dumps(dict(state=report["state"], coordinates=33, output=str(OUTPUT), scientific_acceptance=False)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
