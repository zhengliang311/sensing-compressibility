"""Only the new foreign-versus-own legacy overlap delta; no old suite or remote."""
import ast
import importlib.util
from pathlib import Path
import unittest

LOCAL=Path(__file__).resolve().parents[1]
FILE=LOCAL/"scripts/revision/continue_submit_stage1_v10k_seq18_lower1_measured_nodes_once_20261021_r2.py"
spec=importlib.util.spec_from_file_location("new_lower_installed_legacy_delta",FILE)
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)


class NewLegacyAccountDelta(unittest.TestCase):
    def test_foreign_allocations_do_not_discard_measured_ready_candidates(self):
        queue=[dict(user="aiyw04",state="RUNNING",nodes="node002",logical_cpus=48),
            dict(user="aiyw02",state="RUNNING",nodes="node003",logical_cpus=48)]
        self.assertEqual(c.legacy_blocked_nodes(queue),set())
        self.assertEqual(c.remaining_candidates(list(c.original.NODES),queue,set()),["node002","node003"])
        self.assertEqual(c.remaining_candidates(["node002","node003"],queue,{"node002"}),["node003"])
        self.assertEqual(c.remaining_candidates(["node006"],queue,set()),[])
        ast.parse(FILE.read_text(),feature_version=(3,10))

    def test_own_active_legacy_overlap_remains_a_node_hold(self):
        queue=[dict(user="zhengliang01",state="RUNNING",nodes="node002",logical_cpus=24),
            dict(user="zndx",state="COMPLETING",nodes="node003",logical_cpus=24),
            dict(user="zhengliang01",state="RUNNING",nodes="node007",logical_cpus=24)]
        self.assertEqual(c.legacy_blocked_nodes(queue),{"node002","node003"})
        self.assertEqual(c.remaining_candidates(["node002","node003"],queue,set()),[])
        queue[0]["state"]="PENDING"
        self.assertEqual(c.remaining_candidates(["node002","node003"],queue,set()),["node002"])


if __name__=="__main__":unittest.main()
