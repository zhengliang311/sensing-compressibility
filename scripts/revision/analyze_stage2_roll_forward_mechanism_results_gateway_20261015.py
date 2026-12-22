"""Validate two original small mechanism results in gateway memory, separately."""

import math

MAX_BASIS_RELATIVE_RESIDUAL = 1.0e-7  # Existing actionable-node-basis numerical rule.
SCHEMA = "stage2_roll_forward_node_spectral_stability_v1"
SYSTEMS = {
    "pems": ("pems_d4_all_mainline_L1", "node004", [0, 2016], [2016, 4032]),
    "simbench": ("simbench_power_L0", "node006", [0, 10752], [10752, 21082]),
}
CURVES = tuple(
    f"{block}_{kind}"
    for block in ("fit", "held")
    for kind in (
        "captured_energy_fraction",
        "tail_energy_fraction",
        "captured_energy_fraction_lower",
        "captured_energy_fraction_upper",
    )
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def finite(value):
    if isinstance(value, dict):
        for item in value.values():
            finite(item)
    elif isinstance(value, list):
        for item in value:
            finite(item)
    elif type(value) in (int, float):
        require(math.isfinite(value), "non-finite original result or binding value")


def close(left, right):
    return math.isclose(left, right, rel_tol=1e-8, abs_tol=1e-8)


def analyze(payload):
    require(
        isinstance(payload, dict) and set(payload) == set(SYSTEMS),
        "exactly the separate PeMS and SimBench systems are required",
    )
    summaries = {}
    for name, (scale, node, fit_rows, held_rows) in SYSTEMS.items():
        item = payload[name]
        result, binding = item["result"], item["binding"]
        finite(result)
        finite(binding)
        finite(item["expected_binding"])
        require(binding == item["expected_binding"], "original input binding differs")
        require(
            item["node"] == node
            and isinstance(item["scheduler_task_id"], str)
            and item["scheduler_task_id"].startswith("t")
            and item["scheduler_task_id"][1:].isdigit(),
            "system/node/task differs",
        )
        require(
            binding["schema"] == "stage2_roll_forward_mechanism_input_binding_v1"
            and binding["scale_id"] == scale
            and result["schema"] == SCHEMA,
            "original system or result schema differs",
        )
        require(
            binding["fit_rows"] == fit_rows
            and binding["held_rows"] == held_rows
            and result["fit_observation_count"] == fit_rows[1] - fit_rows[0]
            and result["held_training_observation_count"] == held_rows[1] - held_rows[0],
            "frozen chronological blocks or observation counts differ",
        )
        require(
            binding["epsilon"] == result["epsilon"] == 0.05
            and result["spectrum_complete"] is True
            and result["validation_observations_read"] is False
            and result["future_observations_read"] is False,
            "complete training-only fixed-epsilon scope differs",
        )
        require(
            result["analysis_scope"]
            == "centered_training_block_energy_not_mean_shift_or_service_performance"
            and result["centering"] == "each_training_block_per_node_mean_removed_for_energy_only",
            "mechanism energy interpretation differs",
        )
        provenance = result["provenance"]
        for key in (
            "scale_id",
            "fit_rows",
            "held_rows",
            "training_manifest_identity_kind",
            "training_manifest_identity_sha256",
        ):
            require(provenance[key] == binding[key], "original result provenance differs: " + key)
        expected_kind = "payload_sha256" if name == "pems" else "manifest_sha256"
        require(
            binding["training_manifest_identity_kind"] == expected_kind,
            "training input identity meaning differs",
        )
        graph = provenance["graph_identity_sha256"]
        require(
            isinstance(graph, str)
            and len(graph) == 64
            and (
                graph.startswith(binding["graph_identity_prefix"])
                if name == "pems"
                else graph == binding["graph_identity_sha256"]
            ),
            "original mechanism graph differs",
        )
        n, ends = result["node_count"], result["certified_block_ends"]
        require(
            type(n) is int
            and n > 0
            and isinstance(ends, list)
            and bool(ends)
            and all(type(end) is int and end > 0 for end in ends)
            and all(a < b for a, b in zip(ends, ends[1:])),  # noqa: B905 - Python3.6 gateway
            "ordered complete-spectrum block endpoints differ",
        )
        require(
            ends[-1] == n,
            "ordered complete-spectrum block endpoints differ",
        )
        require(
            0 <= result["maximum_eigenpair_residual"] <= MAX_BASIS_RELATIVE_RESIDUAL
            and result["basis_orthogonality_error"] >= 0
            and result["fit_energy_total"] > 0
            and result["held_energy_total"] > 0,
            "original basis or centered-energy numerical check failed",
        )
        require(
            all(
                isinstance(result.get(key), list) and len(result[key]) == len(ends)
                for key in CURVES
            ),
            "required complete curve vectors differ",
        )
        for block in ("fit", "held"):
            captured, tail, lower, upper = (
                result[f"{block}_{kind}"]
                for kind in (
                    "captured_energy_fraction",
                    "tail_energy_fraction",
                    "captured_energy_fraction_lower",
                    "captured_energy_fraction_upper",
                )
            )
            require(
                all(
                    -1e-8 <= lo <= value + 1e-8
                    and value <= hi + 1e-8 <= 1 + 2e-8
                    and close(value + remainder, 1)
                    for value, remainder, lo, hi in zip(captured, tail, lower, upper)  # noqa: B905
                ),
                "captured/tail fractions or uncertainty bounds disagree",
            )
            require(
                close(captured[-1], 1) and close(tail[-1], 0),
                "complete-basis Parseval fractions differ",
            )
        k = result["fit_K_op"]
        require(
            type(k) is int and k in ends and result["fit_K_resolved"] is True,
            "fit-selected K is not an actual certified point",
        )
        position = ends.index(k)
        require(
            result["fit_captured_energy_fraction_lower"][position] >= 0.95
            and all(
                value < 0.95 for value in result["fit_captured_energy_fraction_upper"][:position]
            ),
            "fit-selected minimum K is not certified by the original bounds",
        )
        fraction = result["held_captured_energy_fraction"][position]
        lower = result["held_captured_energy_fraction_lower"][position]
        passed = lower >= 0.95
        require(
            close(fraction, result["held_captured_fraction_at_fit_K"])
            and close(lower, result["held_lower_fraction_at_fit_K"])
            and result["held_meets_energy_target_at_fit_K"] is passed,
            "held summary or 95-percent decision differs from the original curve point",
        )
        summaries[name] = dict(
            scale_id=scale,
            scheduler_task_id=item["scheduler_task_id"],
            node=node,
            node_count=n,
            fit_rows=fit_rows,
            held_training_rows=held_rows,
            fit_K_op=k,
            held_captured_fraction_at_fit_K=fraction,
            held_lower_fraction_at_fit_K=lower,
            held_meets_energy_target_at_fit_K=passed,
            maximum_eigenpair_residual=result["maximum_eigenpair_residual"],
            provenance=provenance,
            interpretation=(
                "held_training_energy_target_retained"
                if passed
                else "held_training_energy_target_not_retained"
            ),
        )
    return dict(
        state="TWO_SEPARATE_TRAINING_BLOCK_RESULTS_VALIDATED",
        systems=summaries,
        aggregation="separate_systems_no_pooled_samples",
        scientific_scope="fixed_early_training_subspace_centered_later_training_energy",
        service_or_deployment_claim=False,
        validation_or_future_confirmation=False,
    )
