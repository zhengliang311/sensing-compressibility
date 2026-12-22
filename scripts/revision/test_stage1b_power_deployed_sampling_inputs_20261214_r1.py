"""Synthetic power input contracts. No original files are opened; no SVD is run."""
from contextlib import ExitStack, nullcontext
from unittest import TestCase
from unittest.mock import patch
import numpy as np

import stage1b_four_saved_sampling_stability_20261103_r1 as sampling
import stage1b_power_deployed_sampling_inputs_20261214_r1 as inputs
import stage2_three_mature_retained_service_20261112_r1 as texas
import stage2_simbench_l0_retained_service_20261114_r1 as germany


def fixture(case, service):
    src = inputs.source_inputs(case,sampling,service)
    spec = service.specification(case)
    n,k,m = (spec[key] for key in ("N","K_op","sentinel_count"))
    grid = spec["budgets"]
    ids = np.arange(n,dtype=np.int64)+1001
    rows = np.arange(m,dtype=np.int64)
    original = np.arange(n,dtype=np.int64)
    arrays = dict(sentinel_rows=rows,sentinel_ids=ids[rows],deployed=np.roll(original,-m),service_ids=ids.copy())
    p = dict(case=case,N=n,K_op=k,candidate_capacity=n-m,fixed_sentinel_row_positions=rows.tolist(),
             fixed_sentinel_physical_ids=ids[rows].tolist(),baseline_extra_mandatory_physical_ids=[],
             candidate_relative_order_preserved=True)
    fixed,curve = inputs.TASKS[case]
    report = dict(schema=service.NAME,state=service.STATE,case=case,scheduler_task_id=curve,
                  partition_task=fixed,expected_budgets=grid,validation_rows=spec["rows"],
                  same_information_reference=True,training_or_ID_redraw=False,raw_valid_truth_only=True,future_read=False,
                  results=[dict(budget=b) for b in grid])
    for key in ("N","unit","placement","method","time_basis","candidate_capacity","sentinel_count","fit_task","output"):
        report[key] = spec[key]
    partition = dict(schema=service.IDS_NAME,scheduler_task_id=fixed)
    docs = dict(sentinel_complete=partition,service_complete=report)
    seed = dict(minimum_singular_value_at_K_op=0.02,maximum_singular_value_at_K_op=1.)
    if case == inputs.TEXAS:
        p.update(original_budgets=grid,original_above_capacity_requests=5,fixed_sentinel_count=m,
                 ranking_task="t11470",artifacts={})
        partition.update(state="ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY",
                         case="three_cases",results=[p],future_read=False)
        report.update(validation_interval=[spec["start"],spec["stop"]],original_above_capacity_requests=5)
        docs.update(input_complete=dict(schema=spec["input_name"],scheduler_task_id="t28706",case=case,
                      state=spec["input_state"],raw_observed_count=n*2208,future_numeric_values_read=False,artifacts={}),
                    graph_complete=dict(schema=inputs.GRAPH,scheduler_task_id="t10578",view="full_training",
                      scale_id="tamu_load_N1125",state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",
                      summary=dict(physical_node_count=n,K_op=k,complete_spectrum=True,resolved=True),
                      validation_or_future_read=False,artifacts={}),
                    ranking_complete=dict(schema=sampling.RANK_NAME,scheduler_task_id="t11470",
                      state="FULL_TRAINING_COMPLETE_ROW_RANKING_PUBLISHED_ONLY",case="tamu_load",view="full_training",
                      original_graph_task="t10578",original_graph_complete=src["graph_complete"]["path"],
                      inputs=dict(accepted_full_basis=src["basis"]["path"],original_node_axis=src["physical_ids"]["path"],
                                  basis_columns=[0,k]),held_or_future_read=False,artifacts={},
                      summary=dict(seed,N=n,K_op=k,full_column_rank_at_K_op=True,complete_permutation=True,
                                   mandatory_nodes=[],reserved_nodes=[])))
        arrays.update(physical_ids=ids,basis=np.broadcast_to(0.,(n,n)),ranking=original,ranked_ids=ids.copy())
    else:
        p.update(budgets=grid,sentinel_count=m)
        partition.update(state="ADOPTED_SIMBENCH_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY",case=case,
                         summary=p,validation_or_future_read=False,artifacts={})
        report.update(validation_first_timestamp_us=spec["first_timestamp_us"],
                      validation_last_timestamp_us=spec["last_timestamp_us"],sampling_seconds=900,
                      all_finite_mask_from_original_boundary_semantics=True,raw_missingness_file_invented=False)
        docs.update(training_manifest=dict(schema=service.BOUNDARY_NAME+"_training_graph_input",
                                          manifest_sha256=service.TRAINING_ID,artifacts={}),
                    static_complete=dict(schema=sampling.NAME,scheduler_task_id="t28572",
                      state="SAVED_TRAINING_PREFIX_SAMPLING_DIAGNOSTICS_PUBLISHED_ONLY",
                      original_sources=sampling.source_inputs(case),target=sampling.specification(case),
                      available_integer_budgets=grid,reused_original_K_prefix_scalars=seed,
                      sampling_points=[dict(sensor_count=b,K=k) for b in grid]))
    return docs,arrays,(np.broadcast_to(0.,(n,k)),original,seed)


def loaded(case,service,docs,arrays,study):
    with ExitStack() as stack:
        use = stack.enter_context
        use(patch.object(inputs.socket,"gethostname",return_value="node002"))
        use(patch.object(inputs.os,"getuid",create=True,return_value=1004))
        use(patch.object(inputs.os,"getgid",create=True,return_value=1008))
        use(patch.object(service,"_json",side_effect=lambda src,role:docs[role]))
        use(patch.object(service,"_array",side_effect=lambda src,role,decl:arrays[role]))
        use(patch.object(service,"_path"))
        use(patch.object(sampling,"read_inputs",return_value=study))
        use(patch.object(np,"load",return_value=nullcontext(dict(bus_ids=arrays["service_ids"].copy()))))
        return inputs.load_case(case,sampling,service,np=np)


class PowerInputs(TestCase):
    def test_original_service_grid_and_static_point_coverage(self):
        for case,service,roles in ((inputs.TEXAS,texas,13),(inputs.GERMANY,germany,11)):
            with self.subTest(case=case):
                src = inputs.source_inputs(case,sampling,service)
                self.assertEqual(len(src),roles)
                self.assertFalse(set(src)&{"model","mask","truth","timestamps","covariance","prediction","center","scale"})
                self.assertTrue(src["deployed"]["path"].endswith("/constrained_ranking_rows.npy"))
                self.assertTrue(src["ranking"]["path"].endswith("/ranking.npy"))
                docs,arrays,study = fixture(case,service)
                result = loaded(case,service,docs,arrays,study)
                self.assertEqual(result["basis"].shape,study[0].shape)
                self.assertIs(result["service"],docs["service_complete"])
                self.assertEqual(list(result["points"]),[951] if case==inputs.TEXAS else germany.BUDGETS)
                self.assertTrue(np.array_equal(result["ids"],result["service_ids"]))
                self.assertTrue(np.array_equal(result["deployed"],arrays["deployed"]))
                if case == inputs.TEXAS:
                    self.assertEqual(result["points"][951]["sigma_min_column_rank"],0.02)

    def test_reject_wrong_training_identity_or_incomplete_observations(self):
        for case,service,role,key,value in (
                (inputs.TEXAS,texas,"input_complete","raw_observed_count",2483999),
                (inputs.TEXAS,texas,"ranking_complete","original_graph_task","other"),
                (inputs.GERMANY,germany,"static_complete","scheduler_task_id","other"),
                (inputs.GERMANY,germany,"service_complete","all_finite_mask_from_original_boundary_semantics",False),
                (inputs.GERMANY,germany,"static_complete","sampling_points",[])):
            docs,arrays,study = fixture(case,service)
            docs[role][key] = value
            with self.subTest(case=case,field=key),self.assertRaises(ValueError):
                loaded(case,service,docs,arrays,study)

    def test_wrong_sentinel_axis_or_partition(self):
        for case,service in ((inputs.TEXAS,texas),(inputs.GERMANY,germany)):
            docs,arrays,study = fixture(case,service)
            arrays["sentinel_ids"][0] += 1
            with self.assertRaises(ValueError):
                loaded(case,service,docs,arrays,study)
            docs["sentinel_complete"]["scheduler_task_id"] = "wrong"
            with self.assertRaisesRegex(ValueError,"partition"):
                loaded(case,service,docs,arrays,study)
