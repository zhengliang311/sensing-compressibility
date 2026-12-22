"""Synthetic preflight facts. The compute-node program is compiled, never run."""
import unittest

import stage1b_power_deployed_sampling_visibility_20261214_r1 as admission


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


class PowerVisibility(unittest.TestCase):
    def test_two_original_input_mirrors_no_signal_or_prediction(self):
        compile(admission.NODE, "<node>", "exec")
        for case, study, partition, curve, n, fixed, length, sources in (
                ("tamu_load_l0", "t11470", "t30932", "t30946", 1125, 113, 11, 15),
                ("simbench_l0", "t28572", "t30949", "t30954", 1942, 195, 16, 13)):
            with self.subTest(case=case):
                q, facts = fixture(case)
                self.assertEqual((q["study_task"],q["partition_task"],q["service_task"]), (study,partition,curve))
                self.assertEqual((len(q["budgets"]),len(q["inputs"])), (length,sources))
                self.assertEqual(q["budgets"], admission.worker.core.CASES[case]["expected_budgets"])
                self.assertTrue(q["inputs"]["service_complete"].endswith(f"/{case}/complete.json"))
                self.assertTrue(q["inputs"]["service"].endswith(admission.worker.inputs.SERVICES[case]+".py"))
                self.assertFalse({"truth","mask","model","center","scale","timestamps","prediction"} & set(q["inputs"]))
                payloads = dict(deployed=8*n, ranking=8*n, service_ids=8*n,
                                sentinel_rows=8*fixed, sentinel_ids=8*fixed)
                if case == "tamu_load_l0":
                    payloads.update(physical_ids=8*n, ranked_ids=8*n, basis=8*n*n)
                else:
                    self.assertTrue(q["inputs"]["guidance_arrays"].endswith("/guidance.npz"))
                self.assertEqual(admission.payload_sizes(case), payloads)
                admission.check(q, facts)

    def test_missing_input_short_array_or_changed_original_source(self):
        for issue in ("missing", "short", "source"):
            with self.subTest(issue=issue):
                q, facts = fixture("simbench_l0")
                measured = facts["input_bytes"]
                if issue == "missing":
                    del measured["static_complete"]
                elif issue == "short":
                    measured["ranking"] = 8*1942 - 1
                else:
                    measured[next(iter(q["source_bytes"]))] += 1
                with self.assertRaises(ValueError):
                    admission.check(q, facts)

    def test_wrong_node_occupied_destination_or_insufficient_memory(self):
        q, facts = fixture("tamu_load_l0")
        for change in (dict(node="node003"), dict(output_absent=False),
                       dict(mem_available_kib=4096 * 1024 - 1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                admission.check(q, dict(facts, **change))
