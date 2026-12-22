"""Synthetic preflight facts. The compute-node program is compiled, never run."""
import unittest

import stage1b_deployed_sampling_visibility_20261214_r1 as admission


def fixture(case):
    installed = dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY",
                     members=admission.members(), first_copy_bytes_compared=True,
                     scientific_execution=False)
    q = admission.request("node002", case, installed)
    sizes = admission.payload_sizes(case)
    measured = {role: sizes[role] + 128 if path.endswith(".npy")
                else q["source_bytes"].get(role, 2048) for role, path in q["inputs"].items()}
    facts = dict(q, state=admission.STATE, uid=1004, gid=1008, output_absent=True,
                 data_bodies_read=False, scientific_execution=False, capacity_reserved=False,
                 captured_epoch=1., affinity_cpu_count=8, load1m=2., mem_available_kib=5000000,
                 available_bytes=256 * 1024**2, input_bytes=measured)
    return q, facts


class DeployedVisibility(unittest.TestCase):
    def test_two_original_input_mirrors_no_signal_or_prediction(self):
        compile(admission.NODE, "<node>", "exec")
        for case, study, service, n, steps, width, fixed, budgets in (
                ("eea_l0", "t28938", "t30944", 146, 8760, 28, 15,
                 [3, 7, 15, 22, 29, 44, 52, 73, 77, 102, 103, 129]),
                ("webtris_l0", "t28939", "t30945", 743, 2016, 20, 75,
                 [15, 37, 62, 74, 92, 111, 123, 149, 154, 185, 223, 246, 369, 372, 492, 520])):
            with self.subTest(case=case):
                q, facts = fixture(case)
                self.assertEqual((q["case"], q["study_task"], q["service_task"]), (case, study, service))
                self.assertEqual(q["budgets"], budgets)
                self.assertTrue(q["output"].endswith("/" + case))
                self.assertTrue(q["inputs"]["service_complete"].endswith(f"/{case}/complete.json"))
                self.assertTrue(q["inputs"]["patterns"].endswith(f"/{case}/patterns.json"))
                self.assertEqual(len(q["source_bytes"]), 4)
                self.assertEqual(admission.payload_sizes(case), dict(
                    raw_mask=steps * n, timestamps=steps * 8, basis=n * n * 8,
                    validation_ids=n * width, physical_ids=n * width, ranked_physical_ids=n * width,
                    ranking=n * 8, deployed=n * 8, sentinel_rows=fixed * 8, sentinel_ids=fixed * width))
                files = {r: p.rsplit("/", 1)[-1] for r, p in q["inputs"].items() if p.endswith(".npy")}
                self.assertEqual(files, dict(raw_mask="validation_observed.npy",
                    timestamps="validation_timestamps_us.npy", validation_ids="node_ids.npy",
                    basis="node_basis.npy", physical_ids="node_ids.npy", ranking="ranking.npy",
                    ranked_physical_ids="ranked_node_ids.npy", deployed="constrained_ranking_rows.npy",
                    sentinel_rows="fixed_sentinel_row_positions.npy", sentinel_ids="fixed_sentinel_physical_ids.npy"))
                admission.check(q, facts)

    def test_missing_input_short_array_or_changed_original_source(self):
        for issue in ("missing", "short", "source"):
            with self.subTest(issue=issue):
                q, facts = fixture("webtris_l0")
                measured = facts["input_bytes"]
                if issue == "missing":
                    del measured["patterns"]
                elif issue == "short":
                    measured["raw_mask"] = 2016 * 743 - 1
                else:
                    measured[next(iter(q["source_bytes"]))] += 1
                with self.assertRaises(ValueError):
                    admission.check(q, facts)

    def test_wrong_node_occupied_destination_or_insufficient_memory(self):
        q, facts = fixture("eea_l0")
        for change in (dict(node="node003"), dict(output_absent=False),
                       dict(mem_available_kib=4096 * 1024 - 1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                admission.check(q, dict(facts, **change))
