"""Synthetic events and small exports only. All external interfaces are replaced."""
import base64
import io
from contextlib import contextmanager, ExitStack
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import mock_open, patch

from scripts.revision import collect_stage2_epa_after_probe_once_20261214_r1 as intake
from tests.test_stage2_epa_probe_history_20261214_r1 import example
from tests.test_stage2_epa_placement_fault_edge_20261213_r1_controller import synthetic


def payload(task, node, stack):
    source, case = intake.ORIGINALS[task], "L2__full_training" if task == "t46143" else intake.CASE
    if source is intake.scenario:
        d = source.w.dist
        groups = [dict(case=case, original_budget=k, method=m, nominal_percent=p, view=v,
                       failed_count=(k*p+99)//100, unique_owners=1, rmse_original=1.,
                       rmse_by_replicate=[1.]*99, worst_replicates=list(range(99)))
                  for k in d.BUDGETS[case] for m in d.METHODS for p in d.RATES for v in d.VIEWS]
        report = dict(source.w.expected(case, task, node), detail_bytes=10000,
                      elapsed_seconds=1., peak_rss_kib=1000)
        report.update(source.w.records.compact(case, groups, distribution=d))
        return source.descriptor(case, node), report
    req, pilot, *_ = synthetic(case)
    stack.enter_context(patch.object(source, "first", return_value=req))
    stack.enter_context(patch.object(source, "pilot_report", return_value=pilot))
    wanted = source.w.expected(case, req, task, node)
    artifacts = {k+".npy": dict(shape=[365, 48], dtype="int64" if k == "valid_count" else "float64")
                 for k in ("valid_count", "model_sse", "matched_reference_sse")}
    artifacts["day_start_us.npy"] = dict(shape=[365], dtype="int64")
    report = dict(wanted, source_tasks=pilot["source_tasks"], nominal_reference_rows=26,
                  random_reference_rows=25, leverage_reference_rows=1, alias_rows=2,
                  elapsed_seconds=1., cpu_seconds=.8, worker_peak_rss_KiB=1000,
                  input_blocks=1, output_blocks=10, artifacts=artifacts,
                  diagnostic_maxima=dict(maximum_normalized_backward_error=1e-14,
                                         maximum_conservative_forward_error_bound=1e-8))
    return source.descriptor(req, case, node), report


@contextmanager
def run(task, *, result_delta=None, bad_summary=False):
    source = intake.ORIGINALS[task]
    row, _, _, events = example(task)
    node = row["node"]
    with ExitStack() as stack:
        item, report = payload(task, node, stack)
        row.update(item, protect_from_auto_eviction=True, skip_launch_staging=True,
                   est_vram_mb=0, ram_resource_family=item["signature"])
        receipt = dict(item, task_id=task, state=source.c.original.SUBMITTED,
                       result_sync=False, scientific_acceptance=False)
        for i in (3, 5):
            events[i]["payload"].update(item)
        p = events[1]["payload"]
        p["error"] = p["error"].replace("/work", item["cwd"])
        if bad_summary:
            report["alias_rows"] = 20
        body = json.dumps(report, separators=(",", ":")).encode()
        value = dict(task_id=task, node=node, original_exit_code=0, original_exit_token_matches=True,
                     state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY", bytes=len(body),
                     remote_path=item["output"] + "/complete.json", data_base64=base64.b64encode(body).decode())
        value.update(result_delta or {})
        def original(actual, watcher):
            if watcher != intake.scenario.WATCH:
                raise AssertionError("wrong history source")
            return intake.history.reconcile(actual, receipt, item, events)
        def replace(obj, name, **kw):
            return stack.enter_context(patch.object(obj, name, **kw))
        replace(intake, "reviewed")
        replace(intake.history, "original", side_effect=original)
        replace(source, "read", return_value=receipt)
        replace(source.records, "exact_queue_records", return_value={task: row})
        replace(source.access.transport, "python_command", return_value="synthetic")
        replace(source.c.protocol, "keys", return_value=None)
        client = replace(source.access, "KeyObservationSession")
        session = client.return_value.__enter__.return_value
        session.selected_gateway = "fixture"
        session.node.return_value = SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(value))
        save = replace(source, "save")
        exists = replace(Path, "exists", return_value=False)
        replace(Path, "mkdir")
        stream = stack.enter_context(patch.object(Path, "open", mock_open()))
        replace(Path, "read_bytes", return_value=body)
        yield SimpleNamespace(events=events, save=save, row=row, client=client, session=session,
                              exists=exists, stream=stream, body=body)


class AfterProbe(TestCase):
    def test_original_keys_and_destination_for_both_downstream_checks(self):
        for task, prefix, end, suffix in (("t46141", "", "", ""), ("t46142", "."+intake.SHARD, ".edge", "/"+intake.SHARD)):
            with self.subTest(task=task), run(task) as f:
                result = intake.collect(task)
                key = intake.CASE + prefix
                self.assertEqual([x.args[:2] for x in f.save.call_args_list],
                                 [(key, "readback_intent"), (key, "readback_result"), (key, "first_copy"),
                                  (intake.CASE+end, "collect.disposition")])
                self.assertEqual(f.save.call_args_list[0].args[2]["probe_history"]["task_id"], task)
                self.assertEqual(f.save.call_args_list[-1].args[2], result)
                self.assertEqual(f.save.call_args_list[-2].args[2], result)
                self.assertEqual(result["original"], intake.ORIGINALS[task].BASE+"_originals/"+intake.CASE+suffix+"/complete.json")
                self.assertFalse(result["scientific_acceptance"])
                f.stream.assert_called_once_with("xb")
                f.stream().write.assert_called_once_with(f.body)
                f.session.node.assert_called_once_with(f.row["node"], "synthetic", timeout=35)

    def test_other_attempt_or_unsettled_dispatch_stops_before_intent(self):
        for task in intake.ORIGINALS:
            with run(task) as f:
                f.events.insert(2, f.events[1])
                with self.assertRaises(ValueError):
                    intake.collect(task)
                f.events.pop(2)
                f.row["launch_fail_count"] = 1
                with self.assertRaises(RuntimeError):
                    intake.collect(task)
                f.client.assert_not_called()
                f.save.assert_not_called()

    def test_prior_attempt_stays_consumed(self):
        with run("t46142") as f:
            f.exists.side_effect = [False, False, True]
            with self.assertRaisesRegex(RuntimeError, "consumed"):
                intake.collect("t46142")
            f.client.assert_not_called()

    def test_wrong_exit_path_count_or_failed_request_has_no_second_read(self):
        for task, delta, bad in (("t46141", dict(original_exit_token_matches=False), False),
                                 ("t46142", dict(remote_path="/other/complete.json"), False),
                                 ("t46142", {}, True), ("t46141", None, False)):
            with run(task, result_delta=delta, bad_summary=bad) as f:
                if delta is None:
                    f.session.node.side_effect = TimeoutError()
                with self.assertRaises((ValueError, TimeoutError)):
                    intake.collect(task)
                f.session.node.assert_called_once()
                f.stream.assert_not_called()
                self.assertEqual(f.save.call_args_list[-1].args[2]["state"], "HOLD_NO_REPLAY")
                self.assertEqual(f.save.call_args_list[0].args[1], "readback_intent")


class L2ProbeExtension(TestCase):
    def test_first_attempt_and_original_segment(self):
        row, receipt, intent, events = example("t46143")
        self.assertEqual((row["node"], row["submitted_at"]), ("node001", 1797186557.4081798))
        self.assertEqual([e["ts"] for e in events[:2]], [1797189954.9915679, 1797189955.0827725])
        proof = dict(task="t46143", main="ATTEMPT_1_PRE_LAUNCH_CWD_PROBE_TIMED_OUT",
                     original_worker_launched_on_attempt_1=False, independent=dict(finding="cwd"),
                     receipt="receipt", intent="intent")
        class Segment(io.BytesIO):
            def seek(self, offset):
                if offset != 945210986:
                    raise AssertionError("not the L2 offset")
                return super().seek(0)
        for offset in (945210986, intake.history.OFFSET):
            intent["watch_start"] = offset
            with patch.object(Path, "read_text", side_effect=list(map(json.dumps, (proof, receipt, intent)))), \
                    patch.object(Path, "open", return_value=Segment(
                        b"".join(json.dumps(e).encode()+b"\n" for e in events))) as opened:
                if offset == 945210986:
                    result = intake.history.original(row, Path("fixture"))
                    self.assertEqual(result["task_id"], "t46143")
                    self.assertFalse(result["worker_exit_observed"])
                else:
                    with self.assertRaisesRegex(ValueError, "offset"):
                        intake.history.original(row, Path("fixture"))
                    opened.assert_not_called()
        events[1]["ts"] += .01
        with self.assertRaisesRegex(ValueError, "first attempt"):
            intake.history.reconcile(row, receipt, intent, events)

    def test_task_specific_review_is_additional(self):
        base = [dict(independent="PASS", controller=f"scripts/revision/{intake.NAME}.py"),
                dict(python_exit=0, test_module="tests.test_"+intake.NAME)]
        extra = dict(main="PASS_NEW_TESTS_ONLY", independent="PASS", task="t46143")
        for change in ({}, dict(task="t46141"), dict(main="HOLD"), dict(independent="HOLD")):
            with patch.object(intake.scenario, "reviewed") as prior, \
                    patch.object(intake.scenario, "read", side_effect=base+[dict(extra, **change)]) as read:
                if change:
                    with self.assertRaisesRegex(RuntimeError, "extension"):
                        intake.reviewed(intake.scenario, "t46143")
                else:
                    intake.reviewed(intake.scenario, "t46143")
                prior.assert_called_once()
                read.assert_called_with("logs/stage2_epa_t46143_observer_extension_20261214_0319_r1.json")

    def test_l2_only_first_capture_and_no_extra_attempt(self):
        case = "L2__full_training"
        with run("t46143") as f:
            result = intake.collect("t46143")
            self.assertEqual(result["original"], intake.scenario.BASE+"_originals/"+case+"/complete.json")
            self.assertEqual((result["node"], result["case"], result["join_task"]),
                             ("node001", case, "t44730"))
            self.assertEqual([c.args[:2] for c in f.save.call_args_list], [
                (case, k) for k in ("readback_intent", "readback_result", "first_copy", "collect.disposition")])
            self.assertFalse(result["scientific_acceptance"])
            f.session.node.assert_called_once_with("node001", "synthetic", timeout=35)
        with run("t46143") as f:
            f.events.insert(2, f.events[1])
            with self.assertRaisesRegex(ValueError, "one known failed probe"):
                intake.collect("t46143")
            f.client.assert_not_called()
            f.save.assert_not_called()
