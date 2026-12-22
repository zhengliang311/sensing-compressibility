"""Only local published metadata; the pattern lists here are synthetic placeholders."""
import json
from pathlib import Path
import unittest

import stage1b_two_actual_mask_sampling_stability_20261106_r1 as study
import stage2_three_mature_retained_service_20261112_r1 as service
import stage1b_deployed_sampling_inputs_20261214_r1 as binding


LOG = Path(__file__).resolve().parents[2] / "logs"


def read(name, subdir=""):
    path = LOG / (name + "_originals") / subdir / "complete.json"
    return json.loads(path.read_text(encoding="utf-8"))


class SamplingInputs(unittest.TestCase):
    def test_observed_sources_share_axes_and_join_the_right_publications(self):
        partition = read(service.IDS_NAME)
        for case, n in (("eea_l0", 12), ("webtris_l0", 16)):
            with self.subTest(case=case):
                previous = read(study.NAME, "patterns/" + case)
                result = read(service.NAME, case)
                sources = binding.source_inputs(case, study, service)
                self.assertEqual(sources["raw_mask"]["path"], service.source_inputs(case)["mask"]["path"])
                self.assertNotEqual(sources["deployed"]["path"], sources["ranking"]["path"])
                self.assertFalse({"truth", "model", "covariance", "reference", "prediction"} & sources.keys())
                self.assertEqual(sources["patterns"]["path"], previous["target"]["output"] + "/patterns.json")
                detail = dict(case=case, schema=study.NAME,
                              patterns=[None] * previous["unique_count_sufficient_patterns"])
                def join():
                    return binding.match(case, study, service, previous, partition, result, detail)
                selected = join()
                self.assertEqual(len(selected["original_budgets"]), n)
                for role in ("deployed", "sentinel_rows", "sentinel_ids"):
                    spec = sources[role]
                    self.assertEqual(selected["artifacts"][spec["filename"]],
                                     dict(shape=spec["shape"], dtype=spec["dtype"]))
                detail["case"] = "different"
                with self.assertRaises(ValueError):
                    join()
                detail["case"] = case
                result["results"].pop()
                with self.assertRaises(ValueError):
                    join()
