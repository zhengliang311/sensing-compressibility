"""Synthetic local handoff. Real coverage and ordering, no files of results."""
from contextlib import contextmanager
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import stage2_epa_position_daily_request_20261214_r1 as daily
from tests.test_stage2_epa_placement_fault_edge_20261213_r1_controller import synthetic, L1, L2, NODE


@contextmanager
def panel(case):
    c = daily.coverage
    first, *_ = synthetic(case)
    report, high, width = first["map_report"], first["budget"], first["stop"]
    low = report["budgets"][0]
    intents = {k: [] for k in report["budgets"]}
    for row in report["by_budget"]:
        k = row["budget"]
        n = {low: 2, high: width+3}.get(k, 0)
        row.update(new_owners=n, new_alias_rows=0, nominal_controls=n,
                   pilot_reference_rows=0, full_set_reference_rows=0)
    accepted = {}
    for i, (k, start, stop) in enumerate(((high, 0, width), (high, width, width+3), (low, 0, 2))):
        req = dict(map_report=report, budget=k, start=start, stop=stop)
        item = (c.edge.descriptor(req, case, NODE) if i == 0 else
                dict(daily.binding.score_descriptor(req, NODE), watch_start=i))
        intents[k].insert(0, dict(item, state="CONSUMED_BEFORE_SHARD_ADMISSION"))
        score = c.edge.w.expected(case, req, f"t8100{i}", NODE)
        score.update(nominal_reference_rows=stop-start, random_reference_rows=stop-start,
                     leverage_reference_rows=0, alias_rows=0)
        check = dict(score, task_id=score["scheduler_task_id"], scheduler_task_id=f"t8200{i}", state=c.check.w.STATE)
        accepted[k, start, stop] = req, score, check
    def later(req):
        return accepted[req["budget"], req["start"], req["stop"]]
    with patch.object(c, "accepted_edge", return_value=accepted.pop((high, 0, width))), \
            patch.object(c, "occupied", return_value=intents), \
            patch.object(daily.binding, "accepted", side_effect=later) as read:
        yield high, width, intents, read


class DailyRequest(TestCase):
    def test_both_cases_original_edge_and_later_named_ranges(self):
        for case in (L1, L2):
            with self.subTest(case=case), panel(case) as (high, width, _, read):
                request = daily.request(case)
                self.assertEqual(set(request), {"report", "ranges"})
                self.assertEqual(read.call_count, 2)
                self.assertEqual([(r["budget"], r["start"], r["stop"], r["check_task_id"])
                                  for r in request["ranges"]],
                                 [(request["report"]["budgets"][0], 0, 2, "t82002"),
                                  (high, 0, width, "t82000"), (high, width, width+3, "t82001")])

    def test_original_intent_and_complete_coverage_required(self):
        with panel(L1) as (high, _, intents, read):
            intents[high][-1]["watch_start"] = 0
            with self.assertRaisesRegex(ValueError, "original measured"):
                daily.request(L1)
            read.assert_not_called()
            del intents[high][-1]["watch_start"]
            intents[high].pop(0)
            with self.assertRaisesRegex(ValueError, "unclaimed"):
                daily.request(L1)

    def test_unaccepted_pair_is_not_skipped(self):
        with panel(L2) as (_, _, _, read):
            read.side_effect = ValueError("missing independent decision")
            with self.assertRaisesRegex(ValueError, "independent"):
                daily.request(L2)
