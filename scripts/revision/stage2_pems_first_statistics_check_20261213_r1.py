"""Check stored sample-LMMSE statistics only, before any PeMS expansion.

The caller supplies the original accepted design and independently bound header,
the original first receipt, its successful observe-first result and the two
stored JSON objects (shard, resource). No I/O, model data or package merge.
"""
import math
import re

import numpy as np

from scripts.revision import stage2_pems_l1_user_validation_files_20261017 as validation


core = validation.core
DECODER = 'train_only_sample_lmmse'
BUDGETS = (19, 47, 73, 94, 109, 140, 145, 181, 187, 218, 281, 290, 435, 468, 580, 655)
STOP = 54


def _receipt(first, observed, usage):
    """The submitting receipt has no assigned node. That comes from the original exit."""
    original = observed['original_exit']
    task, node = first['scheduler_task_id'], original['node']
    if (not re.fullmatch(r't[0-9]+', task) or not re.fullmatch(r'node00[1-6]', node)
            or observed['capture_complete'] is not True or observed['arrays_read'] is not False
            or original['task_id'] != task or (original['uid'], original['gid']) != (1004,1008)
            or original['original_exit_identity_matches'] is not True or original['original_exit_code'] != 0
            or usage != observed['resource_observation'] or (usage['scheduler_task_id'], usage['node']) != (task, node)
            or any((r['decoder_id'], r['start'], r['stop']) != (DECODER, 0, STOP) for r in (usage, first))):
        raise ValueError('original exit, resource or first-shard identity differs')
    if (not math.isfinite(usage['elapsed_seconds']) or not 0 < usage['elapsed_seconds'] <= 172800
            or type(usage['maximum_rss_bytes']) is not int or not 0 < usage['maximum_rss_bytes'] <= 160*1024**3
            or any(type(usage[k]) is not int or usage[k] < 0
                   for k in ('read_bytes', 'write_bytes', 'read_characters'))):
        raise ValueError('first resource observation outside original bounds')
    return dict(scheduler_task_id=task, node=node)


def _metrics(tensor, leading_shape):
    names = core.SERVICE_METRIC_NAMES
    if tensor.shape != (*leading_shape, len(BUDGETS), 1, len(names)) or not np.isfinite(tensor).all():
        raise ValueError('non-finite or incomplete first statistic tensor')
    metric = dict(zip(names, np.moveaxis(tensor, -1, 0), strict=True))
    fraction = metric['negative_r2_fraction']
    if (any(np.any(metric[m] > 1.) for m in core.AT_LEAST_METRICS)
            or any(np.any(metric[m] < 0.) for m in core.AT_MOST_METRICS)
            or np.any(fraction > 1.)):
        raise ValueError('first statistics violate service metric domains')
    # Negative skill is valid. No success threshold, monotonicity or seed variance is imposed.


def _projections(shard, plan, block, points):
    """Use the producer's existing deterministic draw identities, never the observation mask."""
    if (len(shard.projection_records) != STOP or len(shard.replicate_ids) != STOP
            or len(set(shard.replicate_ids)) != STOP):
        raise ValueError('missing or repeated global replicate')
    labels = block['spatial_cluster_labels']
    clusters = [[] for _ in range(block['spatial_base_draw_count'])]
    for node, label in enumerate(labels):
        clusters[label].append(node)
    for index, (replicate_id, row) in enumerate(zip(shard.replicate_ids, shard.projection_records, strict=True)):
        base, times, draws = core._base_draw(plan, block, replicate_index=index)
        expected_id = core.canonical_sha256(dict(domain='paired_validation_bootstrap_replicate_v1',
            base_draw_sha256=base['base_draw_sha256'], base_draw_schedule_sha256=plan['base_draw_schedule_sha256'],
            replicate_index=index))
        projections = row['ordered_budget_projections']
        if (row['base_draw'] != base or row['base_draw_sha256'] != base['base_draw_sha256']
                or row['replicate_id'] != replicate_id or replicate_id != expected_id
                or len(projections) != len(points)):
            raise ValueError('global paired draw, ID or projection count differs')
        nodes = np.asarray([n for cluster in draws for n in clusters[cluster]], dtype='<i8')
        multiplicity = np.bincount(nodes, minlength=len(labels))
        prefix_counts = np.cumsum(multiplicity[list(shard.ranking)])
        observed = projections[0]['effective_observed_target_count']
        if type(observed) is not int or not 0 < observed <= len(times)*len(nodes):
            raise ValueError('impossible projected observation count')
        common = dict(base_draw_sha256=base['base_draw_sha256'], evaluation_domain=core.PRIMARY_SERVICE_DOMAIN,
            effective_observed_target_count=observed, effective_target_node_draw_count=len(nodes),
            selected_spatial_cluster_draw_count=len(draws),
            projected_time_draw_sha256=core.index_sha256(times, domain='stage2_validation_projected_time_draw_v1'),
            projected_target_node_draw_sha256=core.index_sha256(nodes, domain='stage2_validation_projected_target_node_draw_v1'),
            projected_spatial_cluster_draw_sha256=core.canonical_sha256(dict(
                domain='stage2_validation_projected_spatial_cluster_draw_v1', selected_clusters=list(draws))))
        previous = capacity = 0
        for point, item in zip(points, projections, strict=True):
            count = item['effective_observed_retained_substitution_count']
            upper = int(prefix_counts[point['k']-1])*len(times)
            if (type(count) is not int or not 0 <= count-previous <= upper-capacity
                    or not 0 <= observed-count <= len(times)*len(nodes)-upper):
                raise ValueError('retained substitutions disagree with the nested projected populations')
            expected = dict(common, k=point['k'], retained_prefix_sha256=point['prefix_sha256'],
                            effective_observed_retained_substitution_count=count)
            expected['projection_identity_sha256'] = core.canonical_sha256(
                dict(domain='stage2_validation_budget_projection_v1', projection=expected))
            if item != expected:
                raise ValueError('stored projection differs from the original paired design')
            previous, capacity = count, upper


def check_first_statistics(record, resource, *, first_receipt, first_observation, contract, expected_header):
    """Check first-only metadata and statistical constraints, not agreement with raw predictions."""
    receipt = _receipt(first_receipt, first_observation, resource)
    shard = validation.validate_shard_binding(record, receipt, decoder=DECODER, start=0, stop=STOP,
                                               contract=contract, expected_header=expected_header)
    if (shard.model_seeds != (0,) or shard.decoder_stochasticity != core.DETERMINISTIC_DECODER
            or shard.budget_ks != BUDGETS or shard.replicate_count != 639):
        raise ValueError('original deterministic run, 16 budgets or 639 paired draws differ')
    plan, block = core._validated_resample_plan(contract['resample_plan'],
        expected_block_definition_sha256=contract['expected_block_definition_sha256'],
        expected_resample_plan_sha256=contract['expected_resample_plan_sha256'],
        expected_cross_bundle_scope_sha256=contract['expected_cross_bundle_scope_sha256'],
        expected_validation_time_axis_sha256=contract['expected_validation_time_axis_sha256'],
        observation_count=expected_header['observation_count'], n_nodes=len(shard.ranking),
        minimum_replicate_count=639)
    if (plan['replicate_count'], plan['root_seed'], block['time_block_length'], block['scheme']) != (
            639, 20260912, 288, 'paired_spatiotemporal_block_bootstrap'):
        raise ValueError('not the fixed PeMS resampling design')
    points = core.formal_budget_grid(shard.ranking, K_op=contract['K_op'],
                                    deployable_capacity=contract['deployable_capacity'])
    _metrics(shard.point_seed_metrics, ())
    _metrics(shard.bootstrap_seed_metrics, (STOP,))
    _projections(shard, plan, block, points)
    return dict(state='FIRST_PEMS_STATISTICS_STRUCTURE_CHECKED_PENDING_REVIEW', **receipt,
                decoder_id=DECODER, start=0, stop=STOP, original_replicate_count=639,
                budgets=list(BUDGETS), model_seeds=[0], metric_names=list(core.SERVICE_METRIC_NAMES),
                point_shape=list(shard.point_seed_metrics.shape), bootstrap_shape=list(shard.bootstrap_seed_metrics.shape),
                projection_count=STOP*len(BUDGETS), resource_observation=resource,
                observation_counts_recomputed_from_mask=False, losses_recomputed=False,
                scientific_acceptance=False, remaining_59_released=False, future_read=False)
