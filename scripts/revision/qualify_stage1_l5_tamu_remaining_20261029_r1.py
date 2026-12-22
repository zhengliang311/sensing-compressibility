"""Local scalar qualification and exact TAMU L5 joins; no numerical computation."""
import argparse
import csv
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage1_l5_tamu_neutral_remaining_20261028_r1 as frozen

LOCAL = Path(__file__).resolve().parents[2]
NAME = "stage1_l5_tamu_remaining_qualification_20261029_r1"
READBACK = "logs/stage1_l5_tamu_neutral_remaining_readback_20261028_r1"
ORIGINALS = "logs/stage1_l5_tamu_neutral_remaining_originals_20261028_r1"
EPSILONS = [0.05, 0.1, 0.2, 0.5]
CONTRACT = "parseval_full_lifted_projector_v2"
RUNTIME = dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1", pandas="2.2.3")


def near(a, b):
    return math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-12)


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def qualify_coordinate(record, target, item, baseline, expected):
    """Interpret new saved diagnostics, retaining numerical failures and cap hits."""
    count = len(target["subset"].split("+"))
    required = dict(expected, target=target, N=item["N"], T=item["T"], subset_size=count,
        n_modes_max=item["n_modes_max"], spectral_contract=CONTRACT, runtime=RUNTIME,
        baseline_rows_reused_without_recomputation=baseline, decomposition_count=1,
        epsilon_decompositions_shared=True)
    if any(type(record.get(key)) is not type(value) or record[key] != value for key, value in required.items()):
        raise ValueError("new original identity, baseline, runtime or one-decomposition scope differs")
    quality = record["quality"]
    residual, gram = quality["maximum_relative_residual"], quality["gram_max_abs_error"]
    valid = (quality.get("finite") is True and quality.get("ascending") is True
        and number(residual) and 0 <= residual <= 1e-7 and number(gram) and 0 <= gram <= 1e-7)
    if quality.get("numerical_candidate") is not valid:
        raise ValueError("reported numerical disposition contradicts saved scalar diagnostics")
    dimension, modes = item["N"] * count, record["modes_returned"]
    complete = dimension <= 2500 and item["n_modes_max"] >= dimension
    if (type(modes) is not int or modes != (dimension if complete else min(item["n_modes_max"], dimension - 2))
            or record.get("spectrum_complete") is not complete
            or record.get("solver_call") != ("original_super_eigendecompose_dense" if complete else
                "original_super_eigendecompose_eigsh_SM_ARPACK_default_tol_0")):
        raise ValueError("original decomposition branch or returned spectral extent differs")
    total, captured = record["total_full_lifted_energy"], record["captured_energy_fraction"]
    if not number(total) or total <= 0 or not number(captured) or captured < 0:
        raise ValueError("full lifted denominator or captured fraction is missing/nonfinite")
    points = record["results"]
    if [point["epsilon"] for point in points] != EPSILONS:
        raise ValueError("four epsilon identities/order differ")
    previous = modes + 1
    interpreted = []
    for point in points:
        rank = point["r_super"]
        if (type(rank) is not int or not 1 <= rank <= min(previous, modes)
                or type(point["resolved"]) is not bool or point.get("cap_hit") is not (not point["resolved"])
                or not number(point["k_star"]) or not near(point["k_star"], rank / count)
                or not number(point["rho"]) or not near(point["rho"], 1 - rank / dimension)):
            raise ValueError("saved rank, layer-normalized bandwidth or resolution scalars differ")
        previous = rank
        interpreted.append(dict(point, accepted_resolved_scientific_point=valid and point["resolved"]))
    all_resolved = all(point["resolved"] for point in points)
    state = ("NUMERICAL_QUALITY_FAILED_RETAINED_NOT_ACCEPTED" if not valid else
        "SCIENTIFICALLY_ACCEPTED_STATIC_L5_COORDINATE_ONLY" if all_resolved else
        "NUMERICALLY_VALID_TRUNCATED_STATIC_L5_COORDINATE_PARTIAL_RESOLUTION")
    return dict(state=state, target=target, task_id=record["scheduler_task_id"], node=record["node"],
        numerical_quality_pass=valid, quality=quality, modes_returned=modes, spectrum_complete=complete,
        captured_energy_fraction=captured, total_full_lifted_energy=total,
        node_signal_full_energy=total / count, results=interpreted,
        layer5_metrics=record["layer5_metrics"], scientific_acceptance=valid and all_resolved,
        global_count_promotion=False)


def pilot_reference(case, item, main, independent, proof):
    """Use final accepted summaries only; never reopen or revalidate pilot arrays/originals."""
    identity = dict(state=frozen.PILOT_STATE, case=case, N=item["N"], T=item["T"], subset="L5", omega=1,
        task_id=proof["task_id"], scientific_acceptance=True, original=proof["original"])
    if (any(main.get(key) != value or independent.get(key) != value for key, value in identity.items())
            or main.get("main") != "PASS" or independent.get("independent") != "PASS"):
        raise ValueError("final accepted pilot summary references differ")
    if main["epsilon_order"] != EPSILONS or len(main["r_super_order"]) != 4:
        raise ValueError("accepted pilot summary lacks the four saved ranks")
    target = dict(case=case, key=case + "__L5__w1", subset="L5", omega=1, scale_id=item["scale_id"])
    return dict(state="REUSED_FINAL_PILOT_ACCEPTANCE_NOT_REVALIDATED", target=target,
        task_id=main["task_id"], node=main["node"], numerical_quality_pass=True,
        results=[dict(epsilon=eps, r_super=rank, k_star=float(rank), rho=1 - rank / item["N"],
            resolved=True, cap_hit=False, accepted_resolved_scientific_point=True)
            for eps, rank in zip(EPSILONS, main["r_super_order"])],
        main_record=proof["main_record"], independent_record=proof["independent_record"],
        scientific_acceptance=True, global_count_promotion=False)


def join_case(case, item, coordinates, pilot, baseline):
    """Exact key join and the unchanged resolved-incumbent/unresolved-upper rule."""
    targets = frozen.coordinates(case)
    expected = {target["key"]: target for target in targets}
    by_key = {row["target"]["key"]: row for row in coordinates}
    if (len(coordinates) != len(expected) or set(by_key) != set(expected)
            or any(by_key[key]["target"] != target for key, target in expected.items())
            or len({row["task_id"] for row in coordinates} | {pilot["task_id"]}) != len(expected) + 1):
        raise ValueError("every distinct frozen key/task is required once; list positions cannot join results")
    ordered = [by_key[target["key"]] for target in targets]
    energy = ordered[0]["node_signal_full_energy"]
    if any(not math.isclose(row["node_signal_full_energy"], energy, rel_tol=1e-10, abs_tol=1e-8) for row in ordered):
        raise ValueError("case configurations do not share the original full node-signal denominator")
    if len(baseline) != 4 or {float(row["epsilon"]) for row in baseline} != set(EPSILONS):
        raise ValueError("four accepted original baseline coordinates required")
    pairs = [pilot] + ordered
    failed = [row["target"]["key"] for row in ordered if not row["numerical_quality_pass"]]
    summaries = []
    for index, eps in enumerate(EPSILONS):
        static = next(row for row in baseline if float(row["epsilon"]) == eps)
        resolved = [(row, row["results"][index]) for row in pairs
            if row["numerical_quality_pass"] and row["results"][index]["resolved"]]
        unresolved = [(row, row["results"][index]) for row in pairs
            if row["numerical_quality_pass"] and not row["results"][index]["resolved"]]
        best_row, best_point = max(resolved, key=lambda pair: (pair[1]["rho"], -len(pair[0]["target"]["subset"].split("+"))))
        best = dict(key=best_row["target"]["key"], subset=best_row["target"]["subset"], omega=best_row["target"]["omega"], **best_point)
        upper = max((point["rho"] for _, point in unresolved), default=None)
        incumbent = max(float(static["best_rho"]), best["rho"])
        summaries.append(dict(epsilon=eps, natural_coordinates=len(pairs),
            quality_pass_coordinates=len(pairs) - len(failed), resolved_quality_pass_coordinates=len(resolved),
            unresolved_quality_pass_keys=[row["target"]["key"] for row, _ in unresolved], failed_quality_keys=failed,
            best_resolved_L5=best, accepted_static_baseline=static,
            L5_delta_rho_vs_accepted_static=best["rho"] - float(static["best_rho"]),
            maximum_valid_unresolved_rho_upper_bound=upper, best_including_accepted_static_rho=incumbent,
            best_including_accepted_static_certified_by_original_upper_bound_rule=not failed and (upper is None or incumbent >= upper - 1e-12),
            all_L5_coordinates_numerically_resolved=not failed and not unresolved))
    return dict(schema=NAME, state="EXACT_TAMU_CASE_SCALARS_QUALIFIED_FOR_INDEPENDENT_ASSESSMENT",
        case=case, scale_id=item["scale_id"], coordinates=len(pairs), remaining_coordinates=len(ordered),
        reused_accepted_pilot=pilot, coordinate_qualifications=ordered, summaries=summaries,
        numerical_quality_failed_keys=failed, node_signal_full_energy=energy,
        all_coordinates_quality_pass=not failed,
        all_four_union_best_certified=all(row["best_including_accepted_static_certified_by_original_upper_bound_rule"] for row in summaries),
        scope="descriptive_static_full_window_stable_L5_only_not_training_guidance_or_Stage2",
        baseline_or_pilot_recomputed=False, arrays_read=False, new_projection_or_statistics=False,
        scientific_acceptance=False, global_count_promotion=False)


def read_json(relative):
    return json.loads((LOCAL / relative).read_text(encoding="utf-8"))


def qualify_saved_case(case):
    prefix = "logs/" + frozen.NAME + "__" + case + ".dispatch"
    manifest = read_json(prefix + ".manifest.json")
    item = manifest["cases"][case]
    targets = frozen.coordinates(case)
    if manifest.get("case") != case or [row["target"] for row in manifest["targets"]] != targets:
        raise ValueError("actual own-case frozen manifest differs")
    with (LOCAL / item["accepted_baseline"]).open(encoding="utf-8-sig", newline="") as stream:
        baseline = list(csv.DictReader(stream))
    proof = manifest["accepted_pilot"]
    pilot = pilot_reference(case, item, read_json(proof["main_record"]), read_json(proof["independent_record"]), proof)
    qualifications = []
    for row in manifest["targets"]:
        target = row["target"]; key = target["key"]
        receipt = read_json(prefix + ".submission_" + key + "_receipt.json")
        copied = read_json(READBACK + "." + case + "." + key + ".disposition.json")
        original = ORIGINALS + "/" + key + ".complete.json"
        wanted_copy = dict(state="NATURAL_L5_SHARD_ORIGINAL_CAPTURED_PENDING_SCIENTIFIC_ACCEPTANCE",
            case=case, key=key, task_id=receipt["task_id"], original=original, original_exit_code=0,
            original_exit_token_matches=True, first_copy_bytes_compared=True)
        if (receipt.get("row") != row or receipt.get("state") != "NEW_REMAINING_NATURAL_L5_SUBMITTED_NOT_ACCEPTED"
                or any(copied.get(name) != value for name, value in wanted_copy.items())):
            raise ValueError("new original must bind its sole actual task and settled first-copy disposition")
        expected = dict(schema=frozen.NAME, state="STATIC_L5_REMAINING_NATURAL_SHARD_CANDIDATE_PUBLISHED",
            scheduler_task_id=receipt["task_id"], node=copied["node"], uid=1004, gid=1008, scope=manifest["scope"],
            source_cache=item["cache"], source_neutral_directory=item["neutral_directory"],
            accepted_neutral=manifest["accepted_neutral"], accepted_pilot=proof,
            original_failed_task_id=row["original_failed_task_id"], original_failed_output_preserved=row["original_output"],
            original_native_reader_output_preserved=row["native_reader_output"],
            original_scientific_adapter=(frozen.ORIGINAL / "stage1_l5_missing_three_scales_20261020_r2.py").as_posix(),
            baseline_reference=(frozen.ORIGINAL / item["snapshot_baseline"]).as_posix(),
            numerical_package_paths=manifest["original_numerical_paths"][copied["node"]],
            neutral_complete_load=True, original_pickle_read=False, pilot_recomputed=False, graph_refit=False,
            static_baseline_recomputed=False, new_hashes_computed=False, arrays_published=False,
            stage1b_or_stage2_science=False, source_cache_modified=False, neutral_source_modified=False,
            shared_environment_upgrade=False, other_case_released_by_this_entry=False,
            scientific_acceptance=False, global_count_promotion=False)
        qualified = qualify_coordinate(read_json(original), target, item, baseline, expected)
        qualifications.append(dict(qualified, original=original, first_copy_disposition=READBACK + "." + case + "." + key + ".disposition.json"))
    return join_case(case, item, qualifications, pilot, baseline)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, choices=tuple(frozen.GROUPS))
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="LOCAL_SCALAR_QUALIFIER_PREPARED_NOT_EXECUTED", case=args.case)))
        return 0
    if Path.cwd().resolve() != LOCAL.resolve():
        raise ValueError("canonical cwd required")
    output = LOCAL / "logs" / (NAME + "." + args.case + ".json")
    if output.exists():
        raise ValueError("this completed scalar interpretation is retained, not replayed")
    report = qualify_saved_case(args.case)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, allow_nan=False); stream.write("\n")
    print(json.dumps(dict(state=report["state"], case=args.case, coordinates=report["coordinates"],
        numerical_quality_failed_keys=report["numerical_quality_failed_keys"], all_four_union_best_certified=report["all_four_union_best_certified"],
        output=str(output.relative_to(LOCAL)), scientific_acceptance=False, global_count_promotion=False)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
