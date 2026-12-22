"""In-memory t46184 examples; no launch, observation or result intake."""
import json
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import stage2_epa_t46184_first_writer_candidate_20261214_r1 as c


class FirstWriter(TestCase):
    def setUp(self):
        p, w = c.prior, c.edge.w
        local = dict(c.IDENTITY, status="failed", exit_code=1, timeout_attempt=1,
                     first_delivery_unknown=True, event_epoch=p.RETRY, ack_epoch=p.ACK,
                     watch_start=p.OFFSET, queue_started=p.STARTED, queue_finished=p.FINISHED)
        # The observer lists the bound failure first, not the earlier successful writer.
        attempts = [dict(timeout_attempt_1=timeout, queue_binding=not timeout,
                         launch=dict(started=t[0], process="PID_ABSENT"),
                         exit=dict(code=code, epoch=t[1], marker_matches=True))
                    for timeout, t, code in ((False, c.SECOND, 1), (True, c.FIRST, 0))]
        self.meta = dict(c.IDENTITY, local=local, attempts=attempts, directory=True, unbound_attempts=0,
                         state="HOLD_FAILED_LAUNCH_METADATA_ONLY", summary=c.SUMMARY.copy(),
                         log=dict(bytes=640, mtime=c.SECOND[1]-.01), observed_epoch=c.SECOND[1]+500,
                         writer_resolved=False, first_copy_authorized=False, retry_authorized=False,
                         scientific_acceptance=False, data_read=False, remote_writes=False)
        mapping = dict(schema=w.MAP, state="EPA_DETERMINISTIC_OUTAGE_MAP_ONLY_PENDING_REVIEW",
                       case=p.CASE, output=str(w.ROOT/"data"/w.MAP/p.CASE), map_file="map.json",
                       method="sample_lmmse", views=list(w.shards.VIEWS), nominal_weights_exact=True,
                       future_read=False, runtime=w.RUNTIME, node=p.NODE, map_bytes=1234,
                       budgets=[47, 53, 63], by_budget=[dict(budget=47, new_owners=566)],
                       scheduler_task_id="t46136", pilot_task_id="t46055", verification_task_id="t46133")
        self.req = dict(map_report=mapping, budget=47, start=355, stop=566)
        arrays = {"day_start_us.npy":dict(shape=[365], dtype="int64")}
        for name in ("valid_count", "model_sse", "matched_reference_sse"):
            arrays[name+".npy"] = dict(shape=[365,422], dtype="int64" if name=="valid_count" else "float64")
        self.report = dict(w.expected(p.CASE, self.req, p.TASK, p.NODE), artifacts=arrays,
                           nominal_reference_rows=212, random_reference_rows=210, leverage_reference_rows=2,
                           alias_rows=1, elapsed_seconds=95., cpu_seconds=90., worker_peak_rss_KiB=1000,
                           input_blocks=0, output_blocks=50, source_tasks={"fixture":"A"},
                           diagnostic_maxima=dict(maximum_normalized_backward_error=0.,
                                                  maximum_conservative_forward_error_bound=0.))

    def compare(self, **changes):
        body = json.dumps(self.report, separators=(",", ":")).encode().ljust(1696)
        args = dict(meta=self.meta, req=self.req, path=c.prior.OUTPUT+"/complete.json",
                    before=c.SUMMARY.copy(), body=body, after=c.SUMMARY.copy())
        with patch.object(c.edge, "pilot_report", return_value=dict(source_tasks={"fixture":"A"})):
            return c.candidate(**dict(args, **changes))

    def test_independent_storage_clock_and_both_exits_retained(self):
        self.assertGreater(c.SUMMARY["mtime"], c.SECOND[1])
        result = self.compare()
        self.assertEqual((result["first_node_exit"], result["acknowledged_node_exit"],
                          result["queue_status"], result["queue_exit"]), (0, 1, "failed", 1))
        self.assertEqual(result["state"], "HOLD_FIRST_WRITER_CANDIDATE_ONLY")
        self.assertFalse(result["first_copy_authorized"] or result["retry_authorized"]
                         or result["scientific_acceptance"])

    def test_no_other_or_ambiguous_writer(self):
        later, first = self.meta["attempts"]
        for obj, change in ((first["exit"], dict(marker_matches=False)), (later["exit"], dict(code=0)),
                            (first, dict(queue_binding=True)), (later, dict(launch=None)),
                            (self.meta["local"], dict(status="done", exit_code=0)),
                            (self.meta, dict(unbound_attempts=1)), (self.meta["log"], dict(mtime=c.FIRST[1]))):
            with patch.dict(obj, change), self.assertRaises(ValueError):
                self.compare()

    def test_original_range_first_duration_same_file_and_alias_accounting(self):
        for change in (dict(after=dict(c.SUMMARY, mtime=1.)), dict(path="other/complete.json"),
                       dict(body=b"{}"), dict(req=dict(self.req, start=354))):
            with self.assertRaises(ValueError):
                self.compare(**change)
        for change in (dict(elapsed_seconds=97.776), dict(alias_rows=2),
                       dict(scheduler_task_id="t11111"), dict(source_tasks={"fixture":"B"})):
            with patch.dict(self.report, change), self.assertRaises(ValueError):
                self.compare()
