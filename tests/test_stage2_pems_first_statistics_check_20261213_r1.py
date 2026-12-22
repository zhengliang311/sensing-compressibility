"""Stored-statistics contracts using artificial metadata only; no payloads or worker runs."""
import copy
import unittest

import numpy as np

from scripts.revision import stage2_pems_first_statistics_check_20261213_r1 as check


core = check.core


def fixture():
    n, t = 935, 290
    axis = core.make_validation_time_axis_structure(list(range(t)), nominal_step=1)
    block = dict(schema=core.BLOCK_DEFINITION_SCHEMA, definition_source_partition='training',
                 resampling_unit='spatiotemporal_blocks', scheme='paired_spatiotemporal_block_bootstrap',
                 spatial_base_draw_count=2, spatial_cluster_expansion_order=core.SPATIAL_EXPANSION_ORDER,
                 spatial_repeated_node_weighting=core.SPATIAL_REPEATED_NODE_WEIGHTING,
                 time_block_construction=core.TIME_BLOCK_CONSTRUCTION,
                 training_partition_identity_sha256='1'*64, valid_time_block_starts_source=core.VALID_TIME_STARTS_SOURCE,
                 n_nodes=n, time_block_length=288, spatial_cluster_labels=[i%2 for i in range(n)],
                 validation_observation_count=t, validation_time_axis_structure=axis,
                 validation_time_axis_sha256=axis['identity_sha256'], valid_time_block_starts=[0,1,2],
                 valid_time_block_starts_sha256=core.index_sha256([0,1,2],
                    domain='stage2_validation_valid_time_block_starts_v1'))
    plan = core.seal_resample_plan(dict(block_definition=block, block_definition_sha256=core.canonical_sha256(block),
        generator=core.GENERATOR, paired_across_all_budgets=True, paired_across_bundles=True,
        partition='validation', replicate_count=639, root_seed=20260912, schema=core.RESAMPLE_PLAN_SCHEMA))
    design = dict(ranking=list(range(n)), K_op=145, deployable_capacity=800)
    points = core.formal_budget_grid(**design)
    contract = dict(design, requirements=[dict(metric='r2_mean')], resample_plan=plan, model_seeds=[0],
        decoder_stochasticity=core.DETERMINISTIC_DECODER,
        expected_artifact_receipt_manifest_sha256='synthetic-receipt',
        expected_evaluation_identity_collection_sha256='synthetic-scope',
        expected_validation_time_axis_sha256=axis['identity_sha256'],
        **{'expected_'+key:plan[key] for key in ('block_definition_sha256', 'resample_plan_sha256',
                                                 'cross_bundle_scope_sha256')})
    header = dict(scale_id='synthetic', placement_id='fixed', decoder_id=check.DECODER,
                  observation_count=t, common_payload_records={})
    first = dict(scheduler_task_id='t12345', decoder_id=check.DECODER, start=0, stop=54)
    usage = dict(first, node='node003', elapsed_seconds=100., maximum_rss_bytes=12345, read_bytes=0,
                 write_bytes=2345, read_characters=3456)
    observed = dict(capture_complete=True, arrays_read=False, resource_observation=usage.copy(),
                    original_exit=dict(node=usage['node'], uid=1004, gid=1008, task_id=first['scheduler_task_id'],
                                       original_exit_code=0, original_exit_identity_matches=True))
    draws = []
    for index in range(54):
        base, times, clusters = core._base_draw(plan, block, replicate_index=index)
        time_id = core.index_sha256(times, domain='stage2_validation_projected_time_draw_v1')
        counts = np.full(n, t-1, dtype='<i8')
        projections = [core._project_draw(ranking=tuple(design['ranking']), point=point, block=block,
                       base_draw_sha256=base['base_draw_sha256'], projected_time_sha256=time_id,
                       spatial_draws=clusters, observed_per_node=counts)[1] for point in points]
        identity = core.canonical_sha256(dict(domain='paired_validation_bootstrap_replicate_v1',
            base_draw_sha256=base['base_draw_sha256'], base_draw_schedule_sha256=plan['base_draw_schedule_sha256'],
            replicate_index=index))
        draws.append(dict(base_draw=base, base_draw_sha256=base['base_draw_sha256'], replicate_id=identity,
                          ordered_budget_projections=projections))
    values = np.broadcast_to([-1., .1, -.4, .2, 2., 1., 3., 2.], (16,1,8))
    shard = check.validation.shards.ReplicateShard(0,54,639,'synthetic-scope',plan['resample_plan_sha256'],
        tuple(design['ranking']), tuple(p['k'] for p in points), (0,), ('r2_mean',), core.DETERMINISTIC_DECODER,
        tuple(r['replicate_id'] for r in draws), tuple(draws), values, np.broadcast_to(values,(54,16,1,8)))
    record = check.validation.shard_record(shard, header.copy(), contract, task_id='t12345', node='node003')
    return dict(record=record, resource=usage, first_receipt=first, first_observation=observed,
                expected_header=header, contract=contract)


class FirstStatistics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = fixture()

    def setUp(self):
        self.args = copy.deepcopy(self.original)
        self.shard = self.args['record']['shard']

    def test_full_metadata_and_negative_skill_not_a_decision(self):
        small = check.check_first_statistics(**self.args)
        self.assertEqual((small['point_shape'], small['bootstrap_shape']), ([16,1,8], [54,16,1,8]))
        self.assertEqual(small['projection_count'], 864)
        self.assertFalse(small['scientific_acceptance'] or small['remaining_59_released'])

    def test_resource_or_header_cannot_be_taken_from_another_job(self):
        self.args['resource']['read_bytes'] += 1
        with self.assertRaisesRegex(ValueError, 'resource'):
            check.check_first_statistics(**self.args)
        self.args['resource']['read_bytes'] -= 1
        self.args['expected_header']['placement_id'] = 'wrong'
        with self.assertRaises(check.validation.UserValidationError):
            check.check_first_statistics(**self.args)

    def test_bootstrap_and_point_constraints(self):
        self.shard['bootstrap_seed_metrics'][53][15][0][2] = float('nan')
        with self.assertRaisesRegex(ValueError, 'non-finite'):
            check.check_first_statistics(**self.args)
        self.shard['bootstrap_seed_metrics'][53][15][0][2] = -.4
        self.shard['point_seed_metrics'][0][0][3] = 1.1
        with self.assertRaisesRegex(ValueError, 'domains'):
            check.check_first_statistics(**self.args)
        self.shard['point_seed_metrics'].pop()
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            check.check_first_statistics(**self.args)

    def test_duplicate_id_wrong_prefix_and_inconsistent_retained_count(self):
        ids = self.shard['replicate_ids']
        old = ids[0]
        ids[0] = ids[1]
        with self.assertRaisesRegex(ValueError, 'repeated'):
            check.check_first_statistics(**self.args)
        ids[0] = old
        projections = self.shard['projection_records'][0]['ordered_budget_projections']
        projections[1]['retained_prefix_sha256'] = projections[0]['retained_prefix_sha256']
        with self.assertRaisesRegex(ValueError, 'projection differs'):
            check.check_first_statistics(**self.args)
        projections[1]['effective_observed_retained_substitution_count'] = 0
        with self.assertRaisesRegex(ValueError, 'nested'):
            check.check_first_statistics(**self.args)
