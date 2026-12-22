"""Converge only the11 first-copied original scalar layer comparisons."""
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readback_stage1b_all_single_layer_samek_once_20261020_r2 as readback

OUTPUT = readback.dispatch.LOCAL / "logs/stage1b_all_single_layer_samek_scalar_merge_20261020_r3.json"


def near(actual, expected):
    return math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-12)


def converge(records, config):
    if len(records) != 11 or [r.get("case") for r in records] != list(config["cases"]):
        raise ValueError("exact original11 folds in prescribed order required")
    rows, coordinates, new_count, reused_count = [], 0, 0, 0
    max_residual, max_gram = 0.0, 0.0
    for record in records:
        case = record["case"]
        item = readback.dispatch.worker().case_definition(config, case)
        main, denominator = record["accepted_main_fraction"], record["accepted_full_held_denominator"]
        if (not math.isfinite(main) or not 0 <= main <= 1 or not math.isfinite(denominator) or denominator <= 0
                or not near(record["new_computed_full_held_energy"], denominator)
                or set(record["single_layers"]) != set(item["layers"])):
            raise ValueError("complete primary layers and unchanged full held denominator required")
        layers = []
        for layer in item["layers"]:
            entry = record["single_layers"][layer]
            result = entry["result"]
            reused = layer == item["reused_layer"]
            if entry["recomputed"] is not (not reused):
                raise ValueError("original reused versus newly computed layer differs")
            rank, low, high = result["fixed_K"], result["lower_complete_block_rank"], result["upper_complete_block_rank"]
            ends = result["certified_complete_block_ends"]
            lower, upper = result["captured_fraction_lower"], result["captured_fraction_upper"]
            residual, gram = result["maximum_relative_residual"], result["basis_orthogonality_error"]
            if (rank != item["K"] or not 0 <= low <= rank <= high <= item["N"]
                    or ends != sorted(set(ends)) or ends[-1] != item["N"]
                    or (low != 0 and low not in ends) or high not in ends
                    or not all(math.isfinite(v) for v in (lower, upper, residual, gram))
                    or not -1e-8 <= lower <= upper <= 1 + 1e-8
                    or not 0 <= residual <= config["numerics"]["relative_residual_limit"]
                    or not 0 <= gram <= config["numerics"]["Gram_tolerance"]
                    or result["complete_spectrum"] is not True):
                raise ValueError("original layer rank, complete blocks or numerical scalar diagnostics differ")
            bounds = result["delta_multilayer_minus_single_bounds"]
            if len(bounds) != 2 or not near(bounds[0], main - upper) or not near(bounds[1], main - lower):
                raise ValueError("paired differences must use the same original main fraction")
            identified = result["exact_rank_K_status"] == "identified"
            if identified:
                if (low != rank or high != rank or not near(lower, upper)
                        or not near(result["captured_fraction_at_fixed_K"], lower)
                        or not near(result["delta_multilayer_minus_single_at_fixed_K"], main - lower)):
                    raise ValueError("identified single-layer comparison has inconsistent exact rank or scalars")
            elif (result["exact_rank_K_status"] != "not_identified" or not low < rank < high
                    or result["captured_fraction_at_fixed_K"] is not None
                    or result["delta_multilayer_minus_single_at_fixed_K"] is not None):
                raise ValueError("cut spectral block must retain its original unidentified interval")
            layers.append(dict(layer=layer, reused=reused, identified=identified, fixed_K=rank,
                fraction=result["captured_fraction_at_fixed_K"], fraction_bounds=[lower, upper],
                delta=result["delta_multilayer_minus_single_at_fixed_K"], delta_bounds=bounds))
            coordinates += 1; new_count += int(not reused); reused_count += int(reused)
            max_residual, max_gram = max(max_residual, residual), max(max_gram, gram)
        rows.append(dict(case=case, panel=item["panel"], task_id=record["scheduler_task_id"],
            family=item["family"], view=item["view"], N=item["N"], K=item["K"],
            main_fraction=main, full_held_denominator=denominator, layers=layers,
            main_exceeds_every_single_layer_upper_bound=all(entry["delta_bounds"][0] > 0 for entry in layers),
            at_least_one_single_layer_lower_bound_exceeds_main=any(entry["delta_bounds"][1] < 0 for entry in layers)))
    if (coordinates, new_count, reused_count) != (54, 45, 9):
        raise ValueError("all54 prescribed layer coordinates,45 new and9 reused, required")
    return dict(state="ELEVEN_FOLDS_54_SINGLE_LAYER_SCALAR_COMPARISONS_CONVERGED_PENDING_INDEPENDENT_ACCEPTANCE",
        folds=rows, fold_count=11, layer_coordinates=54, new_eigensolves=45, reused_physical_results=9,
        maximum_reported_residual=max_residual, maximum_reported_gram_error=max_gram,
        fold_descriptive_counts=dict(main_exceeds_all=sum(row["main_exceeds_every_single_layer_upper_bound"] for row in rows),
            at_least_one_single_exceeds_main=sum(row["at_least_one_single_layer_lower_bound_exceeds_main"] for row in rows)),
        old_eight_and_new_three_panels_pooled=False, held_winner_selection=False,
        averages_p_values_or_confidence_intervals_computed=False, arrays_read=False,
        numerical_science_recomputed=False, complete_Stage1B_or_Stage2_promoted=False, scientific_acceptance=False)


def main():
    if sys.argv[1:] != ["--execute"] or Path.cwd().resolve() != readback.dispatch.LOCAL.resolve():
        raise ValueError("canonical cwd and explicit one-time scalar convergence required")
    copied = json.loads(Path(str(readback.BASE) + ".disposition.json").read_text())
    config = readback.dispatch.definition()
    receipts = json.loads(Path(str(readback.dispatch.BASE) + ".receipts.json").read_text())
    if (copied.get("state") != "ELEVEN_SINGLE_LAYER_FIRST_SMALL_ORIGINALS_COPIED_PENDING_ACCEPTANCE"
            or len(copied.get("originals", [])) != 11 or len(receipts) != 11):
        raise ValueError("all11 original first copies required")
    records = []
    for case, receipt, original in zip(config["cases"], receipts, copied["originals"]):
        capture = json.loads(Path(str(readback.BASE) + "." + case + "_result.json").read_text())
        value = json.loads(capture["stdout"])
        path = readback.DESTINATION / case / "complete.json"
        if (capture.get("returncode") != 0 or capture.get("stderr") or value.get("original_exit_code") != 0
                or value.get("original_exit_identity_matches") is not True
                or value.get("task_id") != receipt["task_id"] or original.get("task_id") != receipt["task_id"]
                or original.get("case") != case or original.get("first_copy_bytes_compared") is not True
                or readback.dispatch.LOCAL / original["local_path"] != path):
            raise ValueError("each new scalar result needs its sole original exit and first-copy binding")
        record = json.loads(path.read_text())
        expected = readback.expected_complete(case, dict(id=receipt["task_id"], node=original["node"]), config)
        if any(type(record.get(k)) is not type(v) or record[k] != v for k, v in expected["top"].items()):
            raise ValueError("new copied original task/source/coordinate binding differs")
        records.append(record)
    report = converge(records, config)
    with OUTPUT.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, allow_nan=False); stream.write("\n")
    print(json.dumps(dict(state=report["state"], coordinates=54, descriptive_counts=report["fold_descriptive_counts"], output=str(OUTPUT))))


if __name__ == "__main__":
    main()
