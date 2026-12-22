"""Synthetic full-axis distances and ID records; no raw topology or service inputs."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import stage2_tamu_load_electrical_order_worker_20261213_r1 as w
from tests.test_stage2_tamu_load_placement_topology_worker_20261213_r1 import fixture


def inputs():
    raw,graph,partition,arrays = fixture()
    topology = dict(full_components=1,target_components=1,candidate_components=1,
                    all_targets_reachable=True,all_candidates_reachable=True,
                    path_status="ALL_TARGET_PATHS_STORED",branch_rows=3206,undirected_edges=2667,
                    parallel_reductions=539,reactance_fallback_rows=0,artifact=w.ARTIFACT.copy())
    published = dict(w.topology.expected("t46079","node002"),pandas="2.2.3",networkx="3.4.2",topology=topology)
    d = np.ones((w.N,w.N),dtype=np.float64)
    np.fill_diagonal(d,0)
    # Preserve an asymmetric pair outside the candidates and an exact medoid tie inside.
    d[0,5] = d[5,0] = w.ARTIFACT["maximum"]
    d[0,5] -= w.ARTIFACT["max_transpose_difference"]
    arrays["distance"] = d
    return dict(raw=raw,graph=graph,partition=partition,topology=published),arrays


class OrderWorker(unittest.TestCase):
    def test_visibility_and_unique_original_group(self):
        sources = w.source_inputs()
        self.assertEqual(len(sources),14)
        self.assertEqual(sources["topology"]["existing_observed_size"],1745)
        self.assertEqual(sources["distance"]["path"],str(w.topology.OUTPUT/w.CASE/w.topology.DISTANCE))
        self.assertEqual(set(sources),set(w.JSON_KEYS)|set(w.SOURCES)|set(w.topology.AXES)|{"node_ids","distance"})
        self.assertTrue(all(not s["path"].endswith(".csv") for s in sources.values()))
        with self.assertRaisesRegex(ValueError,"new coverage"):
            w.expected("t46079","node002")

    def test_full_order_keeps_original_precision_and_uses_all_prefixes(self):
        metadata,a = inputs()
        a["distance"].flags.writeable = False
        with patch.object(w.topology.paths,"original_electrical_path_distances",side_effect=AssertionError):
            report,order = w.compute("t99901","node004",metadata,a)
        self.assertEqual(report["observed_distance"],w.ARTIFACT)
        self.assertEqual(report["original_above_capacity_requests"],5)
        self.assertFalse(report["budget_selected"] or report["validation_or_future_read"])
        rows = np.sort(a["candidate_row_positions"])
        np.testing.assert_array_equal(order["rows"],rows)
        np.testing.assert_array_equal(order["physical_ids"],a["node_ids"][rows])
        self.assertEqual([r["last_row"] for r in report["prefixes"]],rows[np.array(w.BUDGETS)-1].tolist())
        self.assertEqual(len(report["prefixes"]),11)
        for obj in (report,order):
            self.assertLess(len(json.dumps(obj,allow_nan=False).encode()),32768)

    def test_no_float_repair_or_dropped_fixed_bus(self):
        meta,a = inputs()
        d = a["distance"]
        d[0,5] = d[5,0]
        with self.assertRaisesRegex(ValueError,"transpose difference"):
            w.compute("t99901","node004",meta,a)
        d[0,5] -= w.ARTIFACT["max_transpose_difference"]
        d[0,10] = d[10,0] = 0.
        with self.assertRaisesRegex(ValueError,"reachable"):
            w.compute("t99901","node004",meta,a)
        a["distance"] = d.astype(np.float32)
        with self.assertRaisesRegex(ValueError,"float64"):
            w.compute("t99901","node004",meta,a)

    def test_wrong_partition_and_topology_rejected(self):
        meta,a = inputs()
        a["candidate_physical_ids"][0] += 1
        with self.assertRaisesRegex(ValueError,"partition"):
            w.compute("t99901","node004",meta,a)
        meta["topology"]["scheduler_task_id"] = "t99902"
        with self.assertRaisesRegex(ValueError,"t46079"):
            w.compute("t99901","node004",meta,a)
