"""First synthetic-only checks; actual scientific results are analyzed on GPU2."""

from __future__ import annotations

import copy

import pytest

from scripts.revision import (
    analyze_stage2_roll_forward_mechanism_results_gateway_20261015 as analysis,
)


def synthetic_payload():
    payload = {}
    for name, (scale, node, fit, held) in analysis.SYSTEMS.items():
        binding = dict(
            schema="stage2_roll_forward_mechanism_input_binding_v1",
            scale_id=scale,
            fit_rows=fit,
            held_rows=held,
            epsilon=0.05,
            training_manifest_identity_kind=(
                "payload_sha256" if name == "pems" else "manifest_sha256"
            ),
            training_manifest_identity_sha256="a" * 64,
        )
        binding["graph_identity_prefix" if name == "pems" else "graph_identity_sha256"] = (
            "b" * 16 if name == "pems" else "b" * 64
        )
        fraction = 0.96 if name == "pems" else 0.94
        result = dict(
            schema=analysis.SCHEMA,
            node_count=2,
            epsilon=0.05,
            fit_K_op=1,
            fit_K_resolved=True,
            fit_observation_count=fit[1] - fit[0],
            held_training_observation_count=held[1] - held[0],
            spectrum_complete=True,
            validation_observations_read=False,
            future_observations_read=False,
            analysis_scope="centered_training_block_energy_not_mean_shift_or_service_performance",
            centering="each_training_block_per_node_mean_removed_for_energy_only",
            maximum_eigenpair_residual=1e-12,
            basis_orthogonality_error=1e-13,
            fit_energy_total=10,
            held_energy_total=20,
            certified_block_ends=[1, 2],
            held_captured_fraction_at_fit_K=fraction,
            held_lower_fraction_at_fit_K=fraction,
            held_meets_energy_target_at_fit_K=fraction >= 0.95,
        )
        for block, first in (("fit", 0.96), ("held", fraction)):
            result[f"{block}_captured_energy_fraction"] = [first, 1.0]
            result[f"{block}_tail_energy_fraction"] = [1 - first, 0.0]
            result[f"{block}_captured_energy_fraction_lower"] = [first, 1.0]
            result[f"{block}_captured_energy_fraction_upper"] = [first, 1.0]
        result["provenance"] = {
            key: binding[key]
            for key in (
                "scale_id",
                "fit_rows",
                "held_rows",
                "training_manifest_identity_kind",
                "training_manifest_identity_sha256",
            )
        }
        result["provenance"]["graph_identity_sha256"] = "b" * 64
        payload[name] = dict(
            result=result,
            binding=binding,
            expected_binding=copy.deepcopy(binding),
            scheduler_task_id="t0001",
            node=node,
        )
    return payload


def test_separate_synthetic_systems_retain_negative_result_without_pooling():
    result = analysis.analyze(synthetic_payload())
    assert result["systems"]["pems"]["held_meets_energy_target_at_fit_K"] is True
    assert result["systems"]["simbench"]["held_meets_energy_target_at_fit_K"] is False
    assert result["aggregation"] == "separate_systems_no_pooled_samples"
    assert result["service_or_deployment_claim"] is False


def test_wrong_system_node_is_rejected():
    payload = synthetic_payload()
    payload["pems"]["node"] = "node006"
    with pytest.raises(ValueError, match="system/node/task"):
        analysis.analyze(payload)


def test_missing_original_curve_is_rejected():
    payload = synthetic_payload()
    payload["simbench"]["result"].pop("held_captured_energy_fraction_lower")
    with pytest.raises(ValueError, match="complete curve"):
        analysis.analyze(payload)
