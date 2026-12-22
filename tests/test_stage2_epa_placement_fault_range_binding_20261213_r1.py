"""Generated per-range records only. No original files, execution or queue."""
import json
import shlex
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import stage2_epa_placement_fault_range_binding_20261213_r1 as binding
from tests.test_stage2_epa_placement_fault_coverage_20261213_r1 import leading, L1, L2, NODE

edge, check = binding.edge, binding.check


def fixture(case):
    first, pilot, old = leading(case)
    old_key = edge.key_for(case, first)
    width = first["stop"]
    req = dict(first, start=width, stop=2*width)
    key = edge.key_for(case, req)
    files = {}

    def publish(ctrl, descriptor, task, summary, changes, intent):
        files[ctrl.path(key, "submission_intent")] = dict(descriptor, state=intent, watch_start=123)
        files[ctrl.path(key, "receipt")] = dict(descriptor, state=ctrl.c.original.SUBMITTED, task_id=task,
                                                result_sync=False, scientific_acceptance=False)
        name = f"{ctrl.BASE}_originals/{case}/{descriptor['shard']}/complete.json"
        files[name] = summary
        copied = dict(old[ctrl.path(old_key, "first_copy")], shard=descriptor["shard"], task_id=task,
                      original=name, original_bytes=len(json.dumps(summary).encode()), **changes)
        files[ctrl.path(key, "first_copy")] = copied
        files[ctrl.path(key, "collect.disposition")] = copied.copy()
        return copied

    item = binding.score_descriptor(req, NODE)
    score = dict(old[old[edge.path(old_key, "first_copy")]["original"]],
                 **edge.w.expected(case, req, "t99996", NODE))
    copied = publish(edge, item, "t99996", score, {}, "CONSUMED_BEFORE_SHARD_ADMISSION")
    original = check.w.original_request(case, "t99996", NODE, copied, score, req, edge.w)
    verified = dict(check.w.specification(original, edge.w)["expected_complete"],
                    scheduler_task_id="t99997", elapsed_seconds=.2, worker_peak_rss_KiB=123456)
    result = publish(check, check.descriptor(original), "t99997", verified,
                     dict(shard_task_id="t99996"), "CONSUMED_BEFORE_SHARD_CHECK_ADMISSION")
    for role in ("main", "independent"):
        files[check.path(key, role+"_acceptance")] = dict(
            old[check.path(old_key, role+"_acceptance")], shard=item["shard"],
            shard_task_id="t99996", check_task_id="t99997",
            original=copied["original"], check_original=result["original"])
    return req, pilot, key, files


class RangeBinding(TestCase):
    def test_leading_range_excluded_other_budgets_keep_zero_start(self):
        for case in (L1, L2):
            first, _, _ = leading(case)
            for start in (0, first["stop"]-1):
                with self.assertRaisesRegex(ValueError, "overlap"):
                    binding.score_descriptor(dict(first, start=start, stop=first["stop"]+1), NODE)
            small = dict(first, budget=first["map_report"]["budgets"][0], stop=2)
            item = binding.score_descriptor(small, NODE)
            tokens = shlex.split(item["cmd"])
            self.assertEqual(edge.maps.w.decode_request(tokens[tokens.index("--request")+1]), small)
            self.assertEqual((item["allowed_nodes"], item["cpu_cores"], item["ram_mb"]), ([NODE], 1, 4096))
            self.assertIn(item["signature"], edge.arguments(item))

    def test_both_cases_bind_the_same_node_and_preserve_local_columns(self):
        for case in (L1, L2):
            req, pilot, _, files = fixture(case)
            with patch.object(edge, "pilot_report", return_value=pilot), \
                    patch.object(edge, "read", side_effect=files.__getitem__), \
                    patch.object(check, "read", side_effect=files.__getitem__):
                handoff = binding.checked_input(req)
                self.assertEqual(check.descriptor(handoff)["allowed_nodes"], [NODE])
                part, scored, verified = binding.accepted(req)
                self.assertEqual(part, req)
                self.assertEqual(scored, handoff["expected"])
                self.assertEqual((verified["task_id"], verified["scheduler_task_id"]), ("t99996", "t99997"))
                self.assertEqual(verified["daily_columns"], 2*(req["stop"]-req["start"]))

    def test_wrong_intent_partial_copy_or_unconfirmed_range_blocks_join(self):
        req, pilot, key, files = fixture(L1)
        with patch.object(edge, "pilot_report", return_value=pilot), \
                patch.object(edge, "read", side_effect=files.__getitem__), \
                patch.object(check, "read", side_effect=files.__getitem__):
            for ctrl, label, change in (
                (edge, "submission_intent", dict(start=0)),
                (edge, "collect.disposition", dict(original_exit_code=1)),
                (check, "submission_intent", dict(watch_start=-1)),
                (check, "receipt", dict(node="node003")),
                (check, "first_copy", dict(shard_task_id="t99998")),
                (check, "main_acceptance", dict(check_task_id="t99999")),
                (check, "independent_acceptance", dict(independent="HOLD")),
            ):
                with self.subTest(ctrl=ctrl.BASE, label=label), \
                        patch.dict(files[ctrl.path(key, label)], change), self.assertRaises(ValueError):
                    binding.accepted(req)
