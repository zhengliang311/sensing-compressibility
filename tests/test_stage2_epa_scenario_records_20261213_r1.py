"""Use accepted manifest identities, synthetic totals, and no file reads from compute nodes."""
import json
from pathlib import Path
from unittest import TestCase

from scripts.revision import stage2_epa_l1_fault_join_20261126_r1 as l1
from scripts.revision import stage2_epa_l2_fault_join_20261205_r1 as l2
from scripts.revision import stage2_epa_scenario_records_20261213_r1 as records
from scripts.revision import stage2_epa_scenario_distribution_20261213_r1 as dist
from tests.test_stage2_epa_scenario_distribution_20261213_r1 import fixture


def config(name):
    return json.loads((Path(__file__).resolve().parents[1]/"configs"/name).read_text(encoding="utf-8"))


class OriginalLayouts(TestCase):
    def test_accepted_manifests_and_original_pilots(self):
        inputs = config("stage2_epa_joint792_inference_20261205_r1.accepted_inputs.json")
        batches = config("stage2_epa_l2_fault_join_20261205_r1.accepted_batches.json")
        for join, task, count in ((l1, "t38209", 11), (l2, "t38232", 246)):
            base, parts = records.layout(join, inputs, batches)
            self.assertEqual(base.name, join.CASE)
            self.assertEqual(len({r["source_directory"] for r in parts}), count)
            self.assertEqual(len({r["task_id"] for r in parts}), count)
            self.assertEqual(parts[-1]["task_id"], task)
            self.assertEqual(parts[-1]["source_directory"], str(join.PILOT))
        inputs["inputs"]["l2_fault"]["task_id"] = "t39084"
        with self.assertRaises(ValueError):
            records.layout(l2, inputs, batches)

    def test_compact_synthetic_summaries_and_wrong_case(self):
        for case in (dist.L1, dist.L2):
            joined, descriptive, sources = fixture(case)
            def read(path, limit):
                directory, task, data = next(x for x in sources if x[0] == path.parent.name)
                if path.name == "complete.json":
                    report = dict(case=case, scheduler_task_id=task, daily_columns=2*len(data), future_read=False)
                    if directory == "pilot":
                        return dict(report, records=data)
                    return dict(report, block="base", batch="k0006_p000")
                self.assertEqual((path.name, directory), ("owner_records.json", "regular"))
                return data
            parts = [dict(source_directory=d, task_id=t, owners=len(r),
                          batch="base" if case == dist.L1 else "k0006_p000") for d, t, r in sources]
            rows = dist.restore(case, joined, descriptive, records._sources(case, parts, read))
            small = records.compact(case, rows, distribution=dist)
            self.assertEqual(len(small["rows"]), 176)
            self.assertLess(len(json.dumps(small).encode()), 32768)
            self.assertEqual(small["rows"][-1][7:], [1., 3., 0, 1])
            with self.assertRaises(ValueError):
                records.compact(case, rows[:-1], distribution=dist)
            with self.assertRaises(ValueError):
                next(records._sources(dist.L1 if case == dist.L2 else dist.L2, parts, read))
