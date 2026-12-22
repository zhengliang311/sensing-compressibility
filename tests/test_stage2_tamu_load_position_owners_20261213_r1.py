"""Training axes and metadata only; no data files, numerical fits or service calls."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import stage2_three_mature_retained_service_20261112_r1 as service
import stage2_tamu_load_placement_worker_20261213_r1 as worker
import stage2_tamu_load_position_owners_20261213_r1 as plan
from tests.test_stage2_tamu_load_placement_topology_worker_20261213_r1 import fixture


def inputs(available=True):
    _, _, partition, axes = fixture()
    spec = service.specification(plan.CASE)
    primary = dict(schema=service.NAME, state=service.STATE, case=plan.CASE, node="node001",
                   scheduler_task_id="t30946", fit_task="t30922", partition_task="t30932",
                   method="sample_lmmse", placement=spec["placement"], unit="MW", N=1125,
                   validation_interval=[spec["start"], spec["stop"]], time_basis=spec["time_basis"],
                   validation_rows=2208, expected_budgets=plan.BUDGETS, original_above_capacity_requests=5,
                   candidate_capacity=1012, sentinel_count=113, output=spec["output"], future_read=False,
                   raw_valid_truth_only=True, same_information_reference=True, training_or_ID_redraw=False,
                   results=[dict(budget=k) for k in plan.BUDGETS])
    ids, c = axes["node_ids"].tolist(), axes["candidate_row_positions"].tolist()
    # k23 matches primary in a different order; larger budgets match each other.
    degree = c[:23][::-1]+c[23:][::-1]
    coverage = c[:23]+degree[23:]
    orders = {plan.COVERAGE:coverage, plan.DEGREE:degree, plan.PRIMARY:c}
    status = dict(fixed_K=951, maximum_residual=1e-14, complete_block_ends=[1125], state=worker.placement.CUT)
    held = {plan.QR:status["state"]}
    if available:
        orders[plan.QR] = c[::-1]
        status.update(state="FIXED_K_PHYSICAL_ORDER_CREATED", complete_block_ends=[951,1125],
                      candidate_seed_minimum_singular_value=0.002, candidate_complete_order_length=1012,
                      oversampling="original_fixed_seed_D_optimal")
        held = {}
    names = worker.placement.BASE + ([plan.QR] if available else [])
    complete = dict(worker.expected("t99902", "node001"), order_count=len(orders), order_names=names,
                    order_sizes=dict.fromkeys(names,1012), sentinel_overlap=0, held=held, physical_only_QR=status,
                    physical_qr_available=available, electrical_prefixes=[
                        dict(budget=k, last_row=coverage[k-1], last_bus_id=ids[coverage[k-1]]) for k in plan.BUDGETS])
    keys = ("schema", "case", "scheduler_task_id", "node", "graph_task", "partition_task",
            "coverage_task", "budgets", "physical_only_QR", "held", "validation_or_future_read")
    record = dict({k:complete[k] for k in keys}, primary_order_recomputed=False, orders=orders,
                  physical_node_ids=ids, candidate_rows=c, fixed_sentinel_rows=axes["fixed_sentinel_row_positions"].tolist())
    return dict(worker=worker, service=service, complete=complete, record=record, partition=partition,
                axes=axes, primary=primary, task="t99902", node="node001")


class PositionOwners(unittest.TestCase):
    def test_nominal_rows_direct_alias_and_ordered_bus_ids(self):
        args = inputs()
        result = plan.bind_owners(**args)
        self.assertEqual((result["available_control_coordinates"],result["paired_points_planned"]), (33,66))
        rows = result["ledger"]
        self.assertEqual(len(rows), 44)
        self.assertEqual(len(result["new_owner_keys"]), 21)
        self.assertEqual(len(result["aliases"]), 12)
        for first in (1,2):
            self.assertEqual(rows[first]["owner_key"], rows[0]["coordinate_key"])
        self.assertEqual(rows[1]["selected_physical_ids"], rows[0]["selected_physical_ids"][::-1])
        self.assertNotEqual(rows[1]["selected_physical_ids"], rows[1]["selected_rows"])
        self.assertEqual(rows[6]["owner_key"], rows[5]["coordinate_key"])
        self.assertIn(rows[5]["coordinate_key"], result["new_owner_keys"])
        self.assertEqual(sum(r["status"]=="primary_reuse" for r in rows), 11)

    def test_qr_hold_is_not_an_alias_or_point(self):
        args = inputs(False)
        result = plan.bind_owners(**args)
        self.assertEqual((result["available_control_coordinates"],result["paired_points_planned"]), (22,44))
        held = [r for r in result["ledger"] if r["status"]=="unavailable"]
        self.assertEqual([r["budget"] for r in held], plan.BUDGETS)
        self.assertTrue(all(r["owner_key"] is None and r["reason"]==worker.placement.CUT for r in held))
        args["record"]["orders"][plan.QR] = args["record"]["candidate_rows"]
        with self.assertRaisesRegex(ValueError, "availability"):
            plan.bind_owners(**args)

    def test_wrong_scope_or_eligible_rows_stops_before_mapping(self):
        for key, value in (("fit_task","t30921"),("same_information_reference",False),
                           ("time_basis","UTC"),("partition_task","t30949")):
            args = inputs()
            args["primary"][key] = value
            with self.assertRaisesRegex(ValueError, "t30946"):
                plan.bind_owners(**args)
        args = inputs()
        args["record"]["orders"][plan.DEGREE][-1] = args["record"]["fixed_sentinel_rows"][0]
        with self.assertRaisesRegex(ValueError, "eligible"):
            plan.bind_owners(**args)
        args = inputs()
        args["axes"]["constrained_ranked_physical_ids"][12] += 1
        with self.assertRaisesRegex(ValueError, "physical IDs"):
            plan.bind_owners(**args)
