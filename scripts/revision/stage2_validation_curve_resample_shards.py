"""In-memory replicate shards for the existing paired validation calculation.

This preparation module consumes already verified validation arrays.  It does
not read files, publish packages, or provide a production entry.  The original
full resampling plan stays intact: a shard selects global replicate indices,
and the merger assembles all replicates before constructing selector inputs.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

import numpy as np

from scripts.revision import stage2_validation_curve_resample_bundle as core


class ResampleShardError(ValueError):
    """A shard or its assembly differs from the complete paired calculation."""


@dataclass(frozen=True)
class ReplicateShard:
    start: int
    stop: int
    replicate_count: int
    input_scope_identity: str
    resample_plan_identity: str
    ranking: tuple[int, ...]
    budget_ks: tuple[int, ...]
    model_seeds: tuple[int, ...]
    requirement_metrics: tuple[str, ...]
    decoder_stochasticity: str
    replicate_ids: tuple[str, ...]
    projection_records: tuple[dict[str, Any], ...]
    point_seed_metrics: np.ndarray
    bootstrap_seed_metrics: np.ndarray


def compute_replicate_shard(
    *,
    true_original: np.ndarray,
    observation_mask: np.ndarray,
    training_reference_mean_original: np.ndarray,
    predictions: Iterable[tuple[int, int, np.ndarray]],
    ranking: Sequence[int],
    K_op: int,
    deployable_capacity: int,
    requirements: Sequence[Mapping[str, Any]],
    model_seeds: Sequence[int],
    decoder_stochasticity: str,
    resample_plan: Mapping[str, Any],
    input_scope_identity: str,
    start: int,
    stop: int,
) -> ReplicateShard:
    """Compute ``[start, stop)`` using global indices in the unchanged plan.

    ``predictions`` yields one ``(k, model_seed, prediction)`` at a time in
    budget-major, seed-minor order.  The caller supplies the existing ordered
    evaluation-collection identity as ``input_scope_identity`` after verifying
    artifacts and their common truth, mask, reference, and input contracts.
    Only one prediction coordinate is retained by this function at a time.
    """

    complete = core._normalized_ranking(ranking)
    points = core.formal_budget_grid(
        complete, K_op=K_op, deployable_capacity=deployable_capacity
    )
    seeds = core._validated_model_seeds(
        model_seeds, decoder_stochasticity=decoder_stochasticity
    )
    normalized_requirements = core._validated_requirements(requirements)
    true = np.asarray(true_original)
    mask = np.asarray(observation_mask)
    reference = np.asarray(training_reference_mean_original)
    if (
        true.ndim != 2
        or true.dtype != np.dtype("<f8")
        or true.shape[1] != len(complete)
        or mask.shape != true.shape
        or mask.dtype != np.dtype("bool")
        or reference.shape != (len(complete),)
        or reference.dtype != np.dtype("<f8")
    ):
        raise ResampleShardError("verified truth, mask, or reference dimensions differ")
    if type(input_scope_identity) is not str or not input_scope_identity:
        raise ResampleShardError("the existing input-scope identity is required")
    minimum = math.ceil(
        Fraction(len(points) * len(normalized_requirements), 1) / core.FAMILYWISE_ALPHA
    ) - 1
    plan, block = core._validated_resample_plan(
        resample_plan,
        expected_block_definition_sha256=resample_plan["block_definition_sha256"],
        expected_resample_plan_sha256=resample_plan["resample_plan_sha256"],
        expected_cross_bundle_scope_sha256=resample_plan["cross_bundle_scope_sha256"],
        expected_validation_time_axis_sha256=resample_plan["block_definition"][
            "validation_time_axis_sha256"
        ],
        observation_count=true.shape[0],
        n_nodes=true.shape[1],
        minimum_replicate_count=minimum,
    )
    replicate_count = plan["replicate_count"]
    if (
        type(start) is not int
        or type(stop) is not int
        or not 0 <= start < stop <= replicate_count
    ):
        raise ResampleShardError("shard range must lie inside the complete replicate plan")

    rows = stop - start
    observation_count, node_count = true.shape
    full_nodes = np.arange(node_count, dtype="<i8")
    mask_as_int = np.asarray(mask, dtype="<i8")
    full_observed = np.sum(mask_as_int, axis=0, dtype=np.int64)
    centered_squared = np.where(mask, (true - reference[None, :]) ** 2, 0.0)
    full_ss_tot = np.sum(centered_squared, axis=0)
    multiplicities = np.empty((rows, observation_count), dtype="<i8")
    observed = np.empty((rows, node_count), dtype="<i8")
    projected_nodes: list[list[np.ndarray]] = []
    replicate_ids: list[str] = []
    projection_records: list[dict[str, Any]] = []
    for row, global_index in enumerate(range(start, stop)):
        base, time_indices, spatial_draws = core._base_draw(
            plan, block, replicate_index=global_index
        )
        draw_time = (
            np.arange(observation_count, dtype="<i8")
            if time_indices is None
            else time_indices
        )
        multiplicity = np.bincount(draw_time, minlength=observation_count).astype(
            "<i8", copy=False
        )
        multiplicities[row] = multiplicity
        observed[row] = multiplicity @ mask_as_int
        time_identity = core.index_sha256(
            draw_time, domain="stage2_validation_projected_time_draw_v1"
        )
        node_draws: list[np.ndarray] = []
        budget_records: list[dict[str, Any]] = []
        for point in points:
            node_draw, record = core._project_draw(
                ranking=complete,
                point=point,
                block=block,
                base_draw_sha256=base["base_draw_sha256"],
                projected_time_sha256=time_identity,
                spatial_draws=spatial_draws,
                observed_per_node=observed[row],
            )
            node_draws.append(node_draw)
            budget_records.append(record)
        replicate_id = core.canonical_sha256(
            {
                "base_draw_sha256": base["base_draw_sha256"],
                "base_draw_schedule_sha256": plan["base_draw_schedule_sha256"],
                "domain": "paired_validation_bootstrap_replicate_v1",
                "replicate_index": global_index,
            }
        )
        replicate_ids.append(replicate_id)
        projected_nodes.append(node_draws)
        projection_records.append(
            {
                "base_draw": base,
                "base_draw_sha256": base["base_draw_sha256"],
                "ordered_budget_projections": budget_records,
                "replicate_id": replicate_id,
            }
        )
    ss_tot = multiplicities @ centered_squared
    metric_count = len(core.SERVICE_METRIC_NAMES)
    bootstrap = np.empty((rows, len(points), len(seeds), metric_count), dtype="<f8")
    point_metrics = np.empty((len(points), len(seeds), metric_count), dtype="<f8")
    iterator = iter(predictions)
    for budget_index, point in enumerate(points):
        retained_nodes = np.asarray(complete[: point["k"]], dtype="<i8")
        for seed_index, seed in enumerate(seeds):
            try:
                k, supplied_seed, prediction = next(iterator)
            except StopIteration as exc:
                raise ResampleShardError("prediction coordinate stream is incomplete") from exc
            if (k, supplied_seed) != (point["k"], seed):
                raise ResampleShardError("prediction coordinate order differs")
            if prediction.shape != true.shape or prediction.dtype != np.dtype("<f8"):
                raise ResampleShardError("verified prediction dimensions differ")
            residual = np.where(mask, prediction - true, 0.0)
            residual[:, retained_nodes] = 0.0
            squared = residual**2
            absolute = np.abs(residual)
            metrics = core._metrics_from_sufficient_statistics(
                full_observed,
                full_ss_tot,
                np.sum(squared, axis=0),
                np.sum(absolute, axis=0),
                node_indices=full_nodes,
            )
            point_metrics[budget_index, seed_index] = [
                metrics[name] for name in core.SERVICE_METRIC_NAMES
            ]
            ss_res = multiplicities @ squared
            abs_res = multiplicities @ absolute
            for row in range(rows):
                metrics = core._metrics_from_sufficient_statistics(
                    observed[row],
                    ss_tot[row],
                    ss_res[row],
                    abs_res[row],
                    node_indices=projected_nodes[row][budget_index],
                )
                bootstrap[row, budget_index, seed_index] = [
                    metrics[name] for name in core.SERVICE_METRIC_NAMES
                ]
            del prediction, residual, squared, absolute, ss_res, abs_res
    if next(iterator, None) is not None:
        raise ResampleShardError("prediction coordinate stream contains extra coordinates")
    return ReplicateShard(
        start=start,
        stop=stop,
        replicate_count=replicate_count,
        input_scope_identity=input_scope_identity,
        resample_plan_identity=plan["resample_plan_sha256"],
        ranking=complete,
        budget_ks=tuple(point["k"] for point in points),
        model_seeds=seeds,
        requirement_metrics=tuple(item["metric"] for item in normalized_requirements),
        decoder_stochasticity=decoder_stochasticity,
        replicate_ids=tuple(replicate_ids),
        projection_records=tuple(projection_records),
        point_seed_metrics=point_metrics,
        bootstrap_seed_metrics=bootstrap,
    )


def merge_replicate_shards(shards: Sequence[ReplicateShard]) -> dict[str, Any]:
    """Assemble every global replicate, then form the existing selector tensors.

    No confidence interval or budget is computed per shard.  The returned
    tensors can populate the existing package after production input binding;
    this result is not itself a published or accepted resample package.
    """

    if not shards:
        raise ResampleShardError("at least one replicate shard is required")
    ordered = sorted(shards, key=lambda item: item.start)
    first = ordered[0]
    same_fields = (
        "replicate_count", "input_scope_identity", "resample_plan_identity", "ranking",
        "budget_ks", "model_seeds", "requirement_metrics", "decoder_stochasticity",
    )
    next_index = 0
    for shard in ordered:
        if any(getattr(shard, field) != getattr(first, field) for field in same_fields):
            raise ResampleShardError("replicate shards refer to different inputs or designs")
        rows = shard.stop - shard.start
        expected_shape = (
            rows, len(first.budget_ks), len(first.model_seeds), len(core.SERVICE_METRIC_NAMES)
        )
        if shard.start != next_index or rows <= 0 or shard.stop > first.replicate_count:
            raise ResampleShardError("replicate shards overlap or leave missing global indices")
        if (
            len(shard.replicate_ids) != rows
            or len(shard.projection_records) != rows
            or shard.bootstrap_seed_metrics.shape != expected_shape
            or not np.array_equal(shard.point_seed_metrics, first.point_seed_metrics)
        ):
            raise ResampleShardError("shard statistics or replicate dimensions differ")
        if [record["base_draw"]["replicate_index"] for record in shard.projection_records] != list(
            range(shard.start, shard.stop)
        ):
            raise ResampleShardError("shard projection records do not use their global indices")
        next_index = shard.stop
    if next_index != first.replicate_count:
        raise ResampleShardError("replicate shards leave missing global indices")
    seed_metrics = np.concatenate([item.bootstrap_seed_metrics for item in ordered], axis=0)
    metric_names = list(core.SERVICE_METRIC_NAMES)
    metric_indices = [metric_names.index(name) for name in first.requirement_metrics]
    means: list[list[list[float]]] = []
    dispersions: list[list[list[float]]] = []
    selector: list[list[list[float]]] = []
    for row in seed_metrics:
        mean_row = [
            [core._mean(values[:, metric].tolist()) for metric in range(len(metric_names))]
            for values in row
        ]
        means.append(mean_row)
        dispersions.append([
            [core._population_sd(values[:, metric].tolist()) for metric in range(len(metric_names))]
            for values in row
        ])
        selector.append([[values[index] for index in metric_indices] for values in mean_row])
    point_metrics = []
    point_dispersions = []
    for k, values in zip(first.budget_ks, first.point_seed_metrics, strict=True):
        point_metrics.append({
            name: core._mean(values[:, metric].tolist())
            for metric, name in enumerate(metric_names)
        })
        point_dispersions.append({
            "k": k,
            "metrics": {
                name: core._population_sd(values[:, metric].tolist())
                for metric, name in enumerate(metric_names)
            },
        })

    def tensor(values: list[Any], names: Sequence[str], axes: Sequence[str]) -> dict[str, Any]:
        return {
            "axis_order": list(axes), "metric_names": list(names),
            "shape": [first.replicate_count, len(first.budget_ks), len(names)], "values": values,
        }

    return {
        "replicate_ids": [value for item in ordered for value in item.replicate_ids],
        "resample_projection_records": [value for item in ordered for value in item.projection_records],
        "point_metrics": point_metrics,
        "point_seed_metric_population_sd": point_dispersions,
        "bootstrap_all_service_metric_tensor": tensor(means, metric_names, core.ALL_METRIC_TENSOR_AXIS_ORDER),
        "bootstrap_seed_metric_population_sd_tensor": tensor(dispersions, metric_names, core.ALL_METRIC_TENSOR_AXIS_ORDER),
        "bootstrap_metric_tensor": tensor(selector, first.requirement_metrics, core.TENSOR_AXIS_ORDER),
    }
