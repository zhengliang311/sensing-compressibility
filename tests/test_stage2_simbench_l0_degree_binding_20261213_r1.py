"""Synthetic metadata and IDs only. No published results, solver or scoring."""
from types import SimpleNamespace
import unittest

import numpy as np

from scripts.revision import stage2_simbench_l0_degree_binding_20261213_r1 as d
from scripts.revision import stage2_simbench_l0_retained_service_20261114_r1 as service
from scripts.revision import stage2_simbench_l0_placement_worker_20261213_r1 as placement


def example():
    ids = np.arange(d.N, dtype=np.int64)*5 + 11
    held = np.arange(1, d.TEST+1)
    candidates = np.setdiff1d(np.arange(d.N), held)[::-1]
    ranking = np.concatenate((candidates, held[::-1]))
    binding = SimpleNamespace(case=d.CASE, spec=service.specification(), physical_ids=ids,
                              sentinel_rows=held, complete_ranking=ranking, fit=object())
    loaded = SimpleNamespace(binding=binding, mask=np.broadcast_to(True, (d.ROWS,d.N)))
    qr = dict(fixed_K=81, state="HOLD_K_CUTS_COMPLETE_EIGENSPACE", complete_block_ends=[204,d.N])
    complete = dict(placement.expected("t46059","node001"), order_names=[d.PRIMARY,d.DEGREE],
                    physical_only_QR=qr, physical_qr_available=False, held={"physical_only_QR":qr["state"]})
    degree = candidates.tolist()
    degree[:39] = reversed(degree[:39])
    degree[40], degree[-1] = degree[-1], degree[40]
    record = {key: complete[key] for key in ("schema","case","scheduler_task_id","node","partition_task",
              "budgets","primary_order_recomputed","validation_or_future_read","physical_only_QR","held")}
    record.update(physical_node_ids=ids.tolist(), candidate_rows=candidates.tolist(), fixed_sentinel_rows=held.tolist(),
                  orders={d.PRIMARY:candidates.tolist(), d.DEGREE:degree})
    return loaded, complete, record


def primary():
    spec = service.specification()
    report = {key:spec[key] for key in ("case","fit_task","partition_task","method","placement",
              "candidate_capacity","sentinel_count","N","unit","sampling_seconds","time_basis","output")}
    report.update(schema=service.NAME, state=service.STATE, scheduler_task_id="t30954", node="node002",
                  expected_budgets=spec["budgets"], validation_rows=spec["rows"],
                  validation_first_timestamp_us=spec["first_timestamp_us"],
                  validation_last_timestamp_us=spec["last_timestamp_us"],
                  raw_valid_truth_only=True, all_finite_mask_from_original_boundary_semantics=True,
                  same_information_reference=True, training_or_ID_redraw=False, future_read=False, results=[])
    for k in spec["budgets"]:
        widths = dict(all_network=1942, fixed_sentinel=195, dynamic_unretained=1942-k)
        views = {name:dict(target_observation_count=n*3514, prediction_coverage_given_observed_truth=1.,
                           zero_observation_node_count=0, sum_squared_error=0.,
                           matched_reference_sum_squared_error=1.) for name,n in widths.items()}
        report["results"].append(dict(budget=k, views=views))
    return report


class DegreeBinding(unittest.TestCase):
    def test_original_sources_plus_orders_and_pooled_points_only(self):
        files = d.source_inputs(service)
        self.assertEqual(set(files)-set(service.source_inputs()),
                         {"simbench_source","placement_complete","placement_orders","primary_complete"})
        self.assertEqual(files["primary_complete"]["path"], service.specification()["complete"])
        self.assertEqual(files["placement_orders"]["path"], str(placement.OUTPUT/d.CASE/"placement_orders.json"))
        self.assertEqual(files["placement_orders"]["read_phase"], "accepted_fixed_partition")
        self.assertEqual([files[k]["read_phase"] for k in ("simbench_source", "placement_complete", "primary_complete")],
                         ["source","metadata","metadata"])
        self.assertEqual(files["truth"]["read_phase"], "downstream_scoring_after_prediction")

    def test_new_context_keeps_original_and_preserves_tail(self):
        original, complete, record = example()
        before = original.binding.complete_ranking.copy()
        control, ledger = d.bind_degree(original, complete, record)
        self.assertEqual([r["budget"] for r in ledger], service.BUDGETS)
        self.assertEqual([r["budget"] for r in ledger if r["owner"]==d.PRIMARY], [39])
        self.assertEqual(ledger[1]["selected_physical_ids"], control.binding.physical_ids[
            control.binding.complete_ranking[:41]].tolist())
        self.assertEqual(control.binding.complete_ranking[:1747].tolist(), record["orders"][d.DEGREE])
        np.testing.assert_array_equal(control.binding.complete_ranking[1747:],before[1747:])
        np.testing.assert_array_equal(original.binding.complete_ranking,before)
        self.assertIs(control.binding.fit,original.binding.fit)
        self.assertIs(control.mask,original.mask)
        self.assertNotIn("output",control.binding.spec)
        self.assertIn("output",original.binding.spec)
        with self.assertRaisesRegex(ValueError, "degree prediction"):
            d.check_degree_score(control, ledger[0], None, None)

    def test_reject_sentinel_swap_and_relabelled_qr(self):
        loaded, complete, record = example()
        with self.assertRaisesRegex(ValueError,"placement identity"):
            d.bind_degree(loaded,dict(complete,K=204),record)
        record["orders"][d.DEGREE][0] = 1
        with self.assertRaisesRegex(ValueError,"population"):
            d.bind_degree(loaded,complete,record)
        complete["physical_qr_available"] = True
        with self.assertRaisesRegex(ValueError,"held physical QR"):
            d.bind_degree(loaded,complete,record)

    def test_original_coverage_and_no_silent_budget_drop(self):
        report = primary()
        points = d.bind_primary(report)
        control, ledger = d.bind_degree(*example())
        b = control.binding
        selected = b.physical_ids[b.complete_ranking[:81]]
        score = dict(case=d.CASE, budget=81, unit="voltage_pu", selected_physical_ids=selected.tolist(),
                     fixed_sentinel_physical_ids=b.physical_ids[b.sentinel_rows].tolist(), views=points[81],
                     sites=[dict(physical_id=i,observed_count=3514) for i in b.physical_ids.tolist()])
        d.check_degree_score(control,ledger[3],selected,score)
        with self.assertRaisesRegex(ValueError,"degree prediction"):
            d.check_degree_score(control,ledger[3],selected[::-1],score)
        with self.assertRaisesRegex(ValueError,"sentinel IDs"):
            d.check_degree_score(control,ledger[3],selected,dict(score,fixed_sentinel_physical_ids=[]))
        score["sites"][0]["observed_count"] -= 1
        with self.assertRaisesRegex(ValueError,"per-bus"):
            d.check_degree_score(control,ledger[3],selected,score)
        self.assertEqual(points[81]["all_network"]["target_observation_count"],6824188)
        self.assertEqual(points[1359]["fixed_sentinel"]["target_observation_count"],685230)
        report["results"][2]["views"]["dynamic_unretained"]["target_observation_count"] -= 1
        with self.assertRaisesRegex(ValueError,"dynamic_unretained"):
            d.bind_primary(report)
        report["results"].pop(2)
        with self.assertRaisesRegex(ValueError,"t30954"):
            d.bind_primary(report)
