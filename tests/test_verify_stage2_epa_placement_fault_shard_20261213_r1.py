"""In-memory toy publication only; no prediction or scientific inputs."""
from copy import deepcopy
from unittest import TestCase

import numpy as np

from scripts.revision import verify_stage2_epa_placement_fault_shard_20261213_r1 as v
from scripts.revision import stage2_epa_placement_fault_shard_worker_20261213_r1 as worker
from tests.test_stage2_epa_placement_fault_shard_worker_20261213_r1 import CASE, sample


def toy():
    request, mapping, orders, _ = sample()
    request["stop"] = 2
    piece, references = worker.select_piece(CASE, request, mapping, orders)
    report = worker.expected(CASE, request, "t99974", "node001")
    counts = np.tile(np.array([72, 24], dtype=np.int64), (365, 1))
    counts[0] = [48, 0]
    totals = counts.sum(axis=0).tolist()
    n = np.tile(counts, (1, 2))
    arrays = dict(day_start_us=v.DAY.copy(), valid_count=n,
                  model_sse=n*[4., 2., 6., 3.], matched_reference_sse=n*[8., 5., 9., 5.])
    tables = dict(references=deepcopy(references), owner_records=[], columns=[])
    maxima = dict(zip(v.LIMITS, [1e-13, 1e-7]))
    for i, key in enumerate(piece["keys"]):
        diag = dict(maxima, original_fit_reused=True, original_primary_binding_mutated=False,
                    fixed_time_block_rows=256)
        row = dict(deepcopy(mapping["owners"][key]), daily_columns=[2*i, 2*i+1], diagnostics=diag, totals={})
        for j, name in enumerate(v.VIEWS):
            col = 2*i+j
            tables["columns"].append(dict(column=col, owner_key=key, view=name))
            row["totals"][name] = dict(valid_count=totals[j], **{
                loss:float(arrays[loss][:, col].sum()) for loss in v.LOSSES})
        tables["owner_records"].append(row)
    report.update(source_tasks=mapping["pilot_source_tasks"], valid_counts=totals, diagnostic_maxima=maxima,
                  nominal_reference_rows=3, random_reference_rows=2, leverage_reference_rows=1, alias_rows=1,
                  artifacts={k+".npy":dict(shape=list(a.shape), dtype=str(a.dtype)) for k, a in arrays.items()})
    return dict(request=request, mapping=mapping, report=report, arrays=arrays,
                tables=tables, expected_counts=counts)


class StoredShard(TestCase):
    def test_two_owners_three_references_and_no_family_claim(self):
        result = v.verify_values(**toy())
        self.assertEqual((result["computed_owner_coordinates"], result["daily_columns"]), (2, 4))
        self.assertEqual((result["random_reference_rows"], result["leverage_reference_rows"],
                          result["alias_rows"]), (2, 1, 1))
        self.assertFalse(result["prediction_recomputed"] or result["scientific_acceptance"])

    def test_alias_loss_wrong_weight_and_changed_owner(self):
        x = toy()
        x["tables"]["references"].pop(1)
        with self.assertRaisesRegex(ValueError, "nominal reference"):
            v.verify_values(**x)
        x = toy()
        x["mapping"]["ledger"][2]["weight_denominator"] = 1
        x["tables"]["references"][1]["weight_denominator"] = 1
        with self.assertRaisesRegex(ValueError, "weight"):
            v.verify_values(**x)
        x = toy()
        x["tables"]["owner_records"][1]["failed_rows"] = [0]
        with self.assertRaisesRegex(ValueError, "failed rows"):
            v.verify_values(**x)

    def test_dates_daily_counts_and_views_not_just_totals(self):
        x = toy()
        x["arrays"]["day_start_us"][:2] = v.DAY[1::-1]
        with self.assertRaisesRegex(ValueError, "calendar"):
            v.verify_values(**x)
        x = toy()
        x["arrays"]["valid_count"][:2, 2] += [1, -1]
        with self.assertRaisesRegex(ValueError, "daily or annual"):
            v.verify_values(**x)
        x = toy()
        x["tables"]["columns"][1]["view"] = "all_network"
        with self.assertRaisesRegex(ValueError, "view"):
            v.verify_values(**x)

    def test_both_sse_zero_targets_and_numerical_limits(self):
        for name in v.LOSSES:
            x = toy()
            x["arrays"][name][2, 2] += 1.
            with self.assertRaisesRegex(ValueError, name):
                v.verify_values(**x)
            x = toy()
            x["arrays"][name][:2, 1] += [1., -1.]
            with self.assertRaisesRegex(ValueError, name):
                v.verify_values(**x)
        x = toy()
        x["tables"]["owner_records"][1]["diagnostics"]["maximum_normalized_backward_error"] = 1e-8
        with self.assertRaisesRegex(ValueError, "numerical limit"):
            v.verify_values(**x)
        x = toy()
        x["report"]["diagnostic_maxima"]["maximum_conservative_forward_error_bound"] = 0.
        with self.assertRaisesRegex(ValueError, "maxima"):
            v.verify_values(**x)
