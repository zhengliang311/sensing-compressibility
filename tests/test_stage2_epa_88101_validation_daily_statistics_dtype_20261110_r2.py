"""New reader regressions only: retained declarations plus synthetic arrays."""
import json
from pathlib import Path
import unittest
from unittest import mock

import numpy as np

from scripts.revision import stage2_epa_88101_validation_daily_statistics_20261110_r1 as previous
from scripts.revision import stage2_epa_88101_validation_daily_statistics_20261110_r2 as current


ORIGINAL = Path(__file__).resolve().parents[1] / "logs/stage2_epa_88101_2022_fixed_cohort_inputs_20261104_r1_originals/complete.json"


def fixture(case):
    # The original tiny declaration is retained evidence; no scientific array
    # or prediction is opened. All arrays below are synthetic in-memory data.
    complete = json.loads(ORIGINAL.read_text(encoding="utf-8"))
    own = next(row for row in complete["cases"] if row["case"] == case)
    n, _, task, observed = current.CASE_FACTS[case]
    truth = np.full((8760, n), np.nan, dtype=np.float64)
    truth.reshape(-1)[:observed] = 1.
    ids = np.asarray(["%011d" % i for i in range(n)], dtype="U11")
    arrays = dict(truth=truth, mask=np.isfinite(truth), physical_ids=ids,
        timestamps=np.arange(np.datetime64("2022-01-01T00", "h"),
            np.datetime64("2023-01-01T00", "h"), np.timedelta64(1, "h")).astype("datetime64[us]").astype(np.int64),
        boundary_ids=ids.copy(), center=np.zeros(n, dtype=np.float64))
    boundary = dict(schema=current.BOUNDARY_NAME, source_unit="Micrograms/cubic meter (LC)",
        summary={"case": case}, artifacts={"node_ids.npy": dict(shape=[n], dtype="<U11"),
            "train_center_pm25.npy": dict(shape=[n], dtype="float64")})
    documents = dict(input_complete=complete,
        input_manifest=dict(schema=current.INPUT_NAME, summary=own, raw_mask_is_scoring_truth=True),
        boundary_manifest=boundary,
        boundary_complete=dict(schema=current.BOUNDARY_NAME, scheduler_task_id=task, case=case,
            state="OWN_FIT_PRIMARY88101_BOUNDARY_PUBLISHED_ONLY", summary=boundary["summary"]),
        accepted_ID_metadata={"synthetic": True})
    identity = mock.Mock()
    identity.bind_IDs.return_value = np.arange(n)
    return documents, arrays, identity


def reader_context(module, documents, arrays):
    return (mock.patch.object(module, "_read", side_effect=lambda sources, role: documents[role]),
        mock.patch.object(module, "_path", side_effect=lambda sources, role: Path(role)),
        mock.patch.object(module.np, "load", side_effect=lambda path, **kwargs: arrays[str(path)]))


class ActualNumpyIDDeclaration(unittest.TestCase):
    def test_retained_two_case_declarations_reproduce_old_failure_and_new_success(self):
        for case in current.CASES:
            documents, arrays, identity = fixture(case)
            self.assertEqual(documents["input_manifest"]["summary"]["artifacts"]["node_ids.npy"]["dtype"], "<U11")
            for module in (previous, current):
                with self.subTest(case=case, reader=module.NAME):
                    read, path, load = reader_context(module, documents, arrays)
                    with read, path, load as opened:
                        if module is previous:
                            with self.assertRaisesRegex(ValueError, "declaration/axis differs: physical_ids"):
                                module.read_scoring_inputs(case, identity)
                            self.assertEqual([str(call.args[0]) for call in opened.call_args_list],
                                ["truth", "mask", "timestamps", "physical_ids"])
                        else:
                            _, actual, ranking = module.read_scoring_inputs(case, identity)
                            self.assertIs(actual["truth"], arrays["truth"])
                            np.testing.assert_array_equal(ranking, np.arange(current.CASE_FACTS[case][0]))
                            self.assertEqual([str(call.args[0]) for call in opened.call_args_list],
                                ["truth", "mask", "timestamps", "physical_ids", "boundary_ids", "center"])

    def test_genuinely_wrong_ID_width_declaration_still_rejected(self):
        case = current.CASES[0]
        documents, arrays, identity = fixture(case)
        documents["input_manifest"]["summary"]["artifacts"]["node_ids.npy"]["dtype"] = "<U10"
        read, path, load = reader_context(current, documents, arrays)
        with read, path, load, self.assertRaisesRegex(ValueError, "declaration/axis differs: physical_ids"):
            current.read_scoring_inputs(case, identity)
        identity.bind_IDs.assert_not_called()

    def test_actual_ID_dtype_shape_and_boundary_axis_are_not_relaxed(self):
        case = current.CASES[0]
        for defect in ("dtype", "shape", "boundary_axis"):
            with self.subTest(defect=defect):
                documents, arrays, identity = fixture(case)
                if defect == "dtype": arrays["physical_ids"] = arrays["physical_ids"].astype("U10")
                elif defect == "shape": arrays["physical_ids"] = arrays["physical_ids"][:-1]
                else: arrays["boundary_ids"] = arrays["boundary_ids"][::-1]
                expected = "calendar, raw mask or frozen mean differs" if defect == "boundary_axis" else "declaration/axis differs: physical_ids"
                read, path, load = reader_context(current, documents, arrays)
                with read, path, load, self.assertRaisesRegex(ValueError, expected):
                    current.read_scoring_inputs(case, identity)
                identity.bind_IDs.assert_not_called()


if __name__ == "__main__": unittest.main()
