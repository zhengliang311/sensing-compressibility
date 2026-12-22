"""Synthetic watcher transitions only. No access to scheduler state."""
import io
import json
import unittest

from scripts.revision import stage2_epa_probe_history_20261214_r1 as history


def example(task="t46142"):
    node, submitted, pre, retry, _ = history.FIRST[task]
    item = dict(node=node, cwd="/work", cmd="example", signature="case", cpu_cores=1,
                ram_mb=4096, allowed_nodes=[node], no_auto_requeue=True)
    intent = dict(item)
    receipt = dict(item, task_id=task)
    launched = dict(item, id=task, submitted_at=submitted, started_at=retry+10,
                    status="running", log_path=f"/tmp/sched_{task}.log")
    row = dict(launched, status="done", finished_at=retry+40, exit_code=0,
               exit_status_path=f"/tmp/scheduleurm_exit_{task}_example", exit_status_token="fixture")
    snapshot = dict(stage="pre_launch", task=dict(id=task, node=node), target_node=node)
    retry_event = dict(task_id=task, attempt=1,
                       error=f"cwd probe failed on {node}: /work; attempt 1: rc=124 err=timeout after 10s; "
                             "attempt 2: rc=124 err=timeout after 20s")
    sequence = [(pre, "pre_launch_snapshot", snapshot),
                (retry, "task_launch_retry", retry_event),
                (retry+11, "pre_launch_snapshot", snapshot.copy()),
                (retry+12, "task_launched", launched),
                (retry+13, "post_launch_snapshot", dict(snapshot, stage="post_launch_estimated")),
                (retry+41, "task_done", row.copy())]
    return row, receipt, intent, [dict(ts=t, type=kind, payload=p) for t, kind, p in sequence]


class Attribution(unittest.TestCase):
    def test_interleaved_attempts_do_not_cross_task_boundaries(self):
        class Segment(io.BytesIO):
            def seek(self, offset):
                if offset != 944705158:
                    raise AssertionError("wrong original offset")
                return super().seek(0)

        a, b = example("t46141")[-1], example("t46142")[-1]
        block = Segment(b"".join(json.dumps(e).encode()+b"\n" for pair in zip(a, b) for e in pair))
        self.assertEqual(list(history.task_events(block, "t46141")), a)
        self.assertEqual(list(history.task_events(block, "t46142")), b)

    def test_known_preworker_failure_then_one_launch(self):
        for task in history.FIRST:
            result = history.reconcile(*example(task))
            self.assertEqual(result["events"][1], "task_launch_retry")
            self.assertFalse(result["worker_exit_observed"])
            self.assertFalse(result["scientific_acceptance"])

    def test_no_success_suffix_or_extra_attempt(self):
        row, receipt, intent, events = example()
        for sequence in (events[:2], events[2:], events[:4]+events, events[:2]+events, events[:-1]):
            with self.assertRaises(ValueError):
                history.reconcile(row, receipt, intent, sequence)

    def test_unknown_acknowledgement_and_changed_probe(self):
        for field, value in (("error", "launch_ack_uncertain"), ("attempt", 2)):
            args = example()
            args[-1][1]["payload"][field] = value
            with self.assertRaises(ValueError):
                history.reconcile(*args)

    def test_no_mismatched_identity_or_deferred_terminal(self):
        for index, field, value in ((2, "target_node", "node004"), (3, "cmd", "different"),
                                    (5, "started_at", 1), (5, "finished_at", 2)):
            args = example("t46141")
            args[-1][index]["payload"][field] = value
            with self.assertRaises(ValueError):
                history.reconcile(*args)
        for field, value in (("terminal_transition_deferred", True), ("exit_code", 1),
                             ("launch_ack_uncertain", True), ("exit_status_token", "")):
            args = example()
            args[0][field] = value
            with self.assertRaises(ValueError):
                history.reconcile(*args)
