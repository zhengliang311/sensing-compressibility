"""Read local decision records only; negative cases mutate independent in-memory copies."""
import unittest
from unittest.mock import patch

import stage1b_power_deployed_sampling_upstream_20261214_r1 as upstream


class PowerDecisions(unittest.TestCase):
    def test_original_training_and_service_ids(self):
        tx = upstream.accepted("tamu_load_l0")
        self.assertEqual((tx["graph_task"],tx["study_task"],tx["observation_task"],tx["partition_task"],
                          tx["fit_task"],tx["service_task"],len(tx["budgets"]),tx["budgets"][-1]),
                         ("t10578","t11470","t28706","t30932","t30922","t30946",11,951))
        de = upstream.accepted("simbench_l0")
        self.assertEqual((de["study_task"],de["partition_task"],de["fit_task"],de["service_task"],len(de["budgets"])),
                         ("t28572","t30949","t30930","t30954",16))
        self.assertNotIn("graph_task",de)
        with self.assertRaises(ValueError):
            upstream.accepted("eea_l0")

    def changed(self, case, path, fields, replacement):
        read = upstream._read
        decision = read(path)
        target = decision
        for field in fields[:-1]:
            target = target[field]
        target[fields[-1]] = replacement
        with patch.object(upstream,"_read",side_effect=lambda p: decision if p==path else read(p)):
            with self.assertRaises(ValueError):
                upstream.accepted(case)

    def test_texas_must_use_accepted_axis_ranking_partition_and_full_grid(self):
        for path,fields,value in (
                (upstream.GRAPH+"scientific_acceptance_20261019_r1.json",("main_disposition",),"HOLD"),
                (upstream.RANK+"independent_qualification_20261020_r1.json",("verdict",),"HOLD"),
                (upstream.AXIS+"independent_acceptance.json",("cases","tamu_load_l0","observed","count"),2483999),
                (upstream.PARTITION+"acceptance.json",("task_id",),"t30949"),
                (upstream.TEXAS_CURVE,("accepted_scope","budgets"),[951])):
            with self.subTest(path=path):
                self.changed("tamu_load_l0",path,fields,value)

    def test_voltage_requires_original_static_points_and_no_bus_redraw(self):
        for path,fields,value in (
                (upstream.STATIC,("independent",),"HOLD"),
                (upstream.FIXED+"20261113_r1_terminal_acceptance.json",("draw","seed_sequence"),[20261112,105,0]),
                (upstream.VOLTAGE_CURVE,("task_id",),"t46071"),
                (upstream.VOLTAGE_CURVE,("completeness","fixed_sentinel_observed_cells_each_budget"),685229)):
            with self.subTest(path=path):
                self.changed("simbench_l0",path,fields,value)
