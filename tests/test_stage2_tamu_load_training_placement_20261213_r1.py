"""Synthetic full-width training axes only. No actual spectra or service inputs."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import numpy as np
import scipy.sparse as sp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import stage2_tamu_load_placement_worker_20261213_r1 as w
from tests.test_stage2_tamu_load_placement_topology_worker_20261213_r1 import fixture

p = w.placement


def sample():
    raw, graph, partition, axes = fixture()
    graph["artifacts"]["W_dist.npz"] = p.KERNEL.copy()
    graph["graph_policy"] = dict(physical=p.POLICY.copy())
    rows = np.sort(axes["candidate_row_positions"])
    ids = axes["node_ids"][rows]
    seq = dict(scheduler_task_id="t46111", case=w.CASE, topology_task="t46079", partition_task="t30932",
               order_name="electrical_coverage", rows=rows.tolist(), physical_ids=ids.tolist())
    prefixes = [dict(budget=k, last_row=int(rows[k-1]), last_bus_id=int(ids[k-1])) for k in p.BUDGETS]
    published = dict(w.coverage.expected("t46111", "node002"), observed_distance=w.coverage.ARTIFACT.copy(),
                     order_count=p.CANDIDATES, distinct_physical_ids=p.CANDIDATES,
                     sentinel_overlap=0, prefixes=prefixes)
    meta = dict(raw=raw, graph=graph, partition=partition, coverage=published, sequence=seq)
    # The highest degree bus has many very weak edges to the excluded buses only.
    n = p.N-1
    ring = np.arange(n)
    i, j = np.r_[ring, ring, ring[:675]], np.r_[(ring+1)%n, (ring+2)%n, ring[:675]+3]
    kernel = np.zeros((p.N, p.N))
    kernel[i, j] = 1.
    kernel[n, axes["fixed_sentinel_row_positions"]] = 1e-8
    return meta, axes, sp.csr_matrix(kernel+kernel.T)


def modules(state):
    def complete(weights, candidates, k, epa, core, numpy):
        if k != 951 or weights.shape != (1125, 1125) or numpy is not np:
            raise AssertionError("changed original physical comparator interface")
        ends = [p.N] if state == p.CUT else [k, p.N]
        status = dict(fixed_K=k, complete_block_ends=ends, maximum_residual=1e-13, state=state)
        order = None
        if state == "FIXED_K_PHYSICAL_ORDER_CREATED":
            order = np.roll(candidates, 1)
            status.update(candidate_seed_minimum_singular_value=1e-4,
                          candidate_complete_order_length=len(order), oversampling="original_fixed_seed_D_optimal")
        return order, status, None, None
    return SimpleNamespace(complete_physical_order=complete), None, None


class Placement(unittest.TestCase):
    def test_training_sources_only(self):
        inputs = w.source_inputs()
        self.assertEqual(len(inputs), 20)
        self.assertEqual(set(inputs), set(w.coverage.SOURCES) | set(w.SOURCES) | set(w.coverage.topology.AXES)
                         | {"node_ids", "weights", "raw", "graph", "partition", "coverage", "sequence"})
        self.assertTrue(inputs["weights"]["path"].endswith("__full_training/W_dist.npz"))
        self.assertEqual(inputs["coverage"]["existing_observed_size"], 2612)
        self.assertTrue(inputs["sequence"]["path"].endswith("/electrical_coverage_order.json"))
        with self.assertRaises(ValueError):
            w.expected("t46111", "node002")

    def test_full_degree_ties_and_qr(self):
        meta, axes, graph = sample()
        report, record, *_ = w.compute("t99901", "node002", meta, axes, graph,
                                       modules("FIXED_K_PHYSICAL_ORDER_CREATED"))
        self.assertEqual(report["order_count"], 4)
        self.assertEqual(report["random_replicates"], 0)
        self.assertFalse(report["validation_or_future_read"] or report["placement_scored"])
        orders = record["orders"]
        candidates = axes["candidate_row_positions"].tolist()
        self.assertEqual(orders[p.BASE[0]], candidates)
        self.assertEqual(orders[p.BASE[2]], sorted(candidates))
        self.assertEqual(orders[p.BASE[1]][0], 1124)
        self.assertEqual(orders[p.BASE[1]], sorted(candidates, key=lambda r: (-graph.getrow(r).nnz, r)))
        self.assertEqual(orders[p.QR], candidates[-1:]+candidates[:-1])
        self.assertLess(len(json.dumps(report, allow_nan=False).encode()), 32768)

    def test_held_qr_keeps_other_controls(self):
        inputs = sample()
        for state in (p.CUT, p.RANK):
            report, record, *_ = w.compute("t99901", "node002", *inputs, modules(state))
            self.assertEqual(report["order_names"], p.BASE)
            self.assertEqual(report["held"], {p.QR: state})
            self.assertNotIn(p.QR, record["orders"])
            report["physical_qr_available"] = True
            with self.assertRaises(ValueError):
                w.check_counts(report)

    def test_mixed_kernel_or_electrical_owner(self):
        meta, axes, graph = sample()
        args = ("t99901", "node002", meta, axes, graph, modules(p.CUT))
        meta["sequence"]["physical_ids"][-1] += 1
        with self.assertRaisesRegex(ValueError, "BUS_I"):
            w.compute(*args)
        meta["sequence"]["physical_ids"][-1] -= 1
        meta["coverage"]["prefixes"][0]["last_bus_id"] += 1
        with self.assertRaisesRegex(ValueError, "endpoints"):
            w.compute(*args)
        meta["coverage"]["prefixes"][0]["last_bus_id"] -= 1
        meta["graph"]["graph_policy"]["physical"]["k"] = 5
        with self.assertRaisesRegex(ValueError, "kernel"):
            w.compute(*args)
