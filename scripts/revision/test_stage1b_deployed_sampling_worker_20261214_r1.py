"""End-to-end synthetic deployed sampling; no production inputs or dispatch."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

import numpy as np
import stage1b_deployed_sampling_worker_20261214_r1 as worker
import stage1b_four_saved_sampling_stability_20261103_r1 as sampling


def synthetic_case():
    original = np.array([2, 0, 3, 1], dtype=np.int64)
    deployed = np.array([2, 0, 1, 3], dtype=np.int64)
    sentinels = np.array([3], dtype=np.int64)
    # The two rows {0,1} are collinear even though their number equals K.
    basis = np.repeat(np.eye(2), 2, axis=0) / np.sqrt(2.)
    mask = np.array([[1, 1, 1, 0], [1, 1, 0, 0], [0, 1, 1, 1],
                     [1, 1, 0, 1], [0, 1, 0, 1], [1, 0, 1, 0]], dtype=bool)
    service_rows = []
    for budget in (1, 2, 3):
        views = dict(all_network=deployed, dynamic_unretained=deployed[budget:],
                     fixed_sentinel=sentinels)
        service_rows.append(dict(budget=budget, views={
            view: dict(target_observation_count=int(mask[:, rows].sum()))
            for view, rows in views.items()}))
    half = float(1 / np.sqrt(2.))
    point = sampling.point_from_singular_values
    return dict(basis=basis, original=original, deployed=deployed, sentinels=sentinels,
                mask=mask, service_rows=service_rows, sampling=sampling,
                points={2: point(2, 2, half, half, "static"), 3: point(3, 2, half, 1., "static")},
                patterns=[dict(physical_row_positions=[1, 2],
                               exact_metrics=point(2, 2, half, half, "pattern"))])


class DeployedWorker(unittest.TestCase):
    def test_profile_summary_and_publication(self):
        report, details = worker.compute(synthetic_case(), np=np)
        self.assertEqual((report["N"], report["K"], report["rows"]), (4, 2, 6))
        self.assertEqual((report["unique_patterns"], report["new_svd_count"]), (4, 2))
        fields = ("budget", "valid_retained", "below_K", "passed", "numerical_hold", "reused", "new")
        self.assertEqual([tuple(row[f] for f in fields) for row in report["by_budget"]],
                         [(1, 3, 6, 0, 0, 0, 0), (2, 7, 4, 2, 0, 2, 0), (3, 12, 1, 3, 2, 2, 3)])
        self.assertEqual({tuple(d["physical_row_positions"]): d["origin"] for d in details},
                         {(0, 2): "static", (1, 2): "pattern", (0, 1): "new", (0, 1, 2): "new"})
        self.assertEqual(json.loads(json.dumps(report, allow_nan=False)), report)
        with TemporaryDirectory(dir=Path.cwd()) as temp:
            folder = Path(temp) / "synthetic"
            worker.publish(folder, report, details)
            self.assertEqual(json.loads((folder / "patterns.json").read_text("utf-8"))["patterns"], details)
            summary = json.loads((folder / "complete.json").read_text("utf-8"))
            self.assertEqual(summary["by_budget"], report["by_budget"])
            self.assertNotIn("patterns", summary)

    def test_missing_below_k_budget_rejected_even_without_detail_times(self):
        profile = worker.core.profile

        def omit_first(*args, **kwargs):
            rows, details = profile(*args, **kwargs)
            return rows[1:], details

        with mock.patch.object(worker.core, "profile", side_effect=omit_first):
            with self.assertRaises(ValueError):
                worker.compute(synthetic_case(), np=np)
