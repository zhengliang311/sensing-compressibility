"""Synthetic scheduler events only; no local or remote production reads."""
import json
import unittest

from scripts.revision import stage2_epa_t46159_probe_20261214_r1 as probe


def fixture():
    task, node, shard = "t46159", "node003", "k0053_0048_0168"
    submitted, start, stop = 1797200526.8075671, 1797201789.1564238, 1797201856.767157
    item = dict(node=node, case="L1__full_training", shard=shard, map_task_id="t46136",
                budget=53, start=48, stop=168, allowed_nodes=[node], cpu_cores=1, ram_mb=4096,
                signature="sensing-compressibility/stage2_epa_placement_fault_shard_worker_20261213_r1/"
                          "L1__full_training/k0053_0048_0168",
                no_auto_requeue=True, cmd="synthetic-command", cwd="/synthetic")
    launched = dict(item, id=task, status="running", submitted_at=submitted, started_at=start,
                    log_path="/tmp/sched_t46159.log")
    done = dict(launched, status="done", finished_at=stop)
    row = dict(done, exit_code=0, exit_status_token="synthetic-token",
               exit_status_path="/tmp/scheduleurm_exit_t46159_test.status")
    snap = dict(stage="pre_launch", target_node=node, task=dict(id=task, node=node))
    retry = dict(task_id=task, attempt=1, error="cwd probe failed on node003: /synthetic; "
                 "attempt 1: rc=124 err=timeout after 10s; attempt 2: rc=255 err=Connection closed by "
                 "192.0.2.10 port 22")
    payloads = [snap, retry, dict(snap), launched, dict(snap, stage="post_launch_estimated"), done]
    events = [dict(type=k, ts=t, payload=p) for (k, t), p in zip(probe.HISTORY, payloads)]
    decision = dict(task=task, node=node, shard=shard, main="ATTEMPT_1_PRE_LAUNCH_CWD_PROBE_ONLY",
                    independent=dict(decision="PASS_PREWORKER_ONLY_THEN_SINGLE_LAUNCH"),
                    actual_first_worker_started=False,
                    probe=dict(task=task, node=node, start=946086880, time=submitted, matching=True,
                               ack=False, marker=False, attempt=1),
                    queue={"id":task, "node":node, "target":node, "state":"done", "exit":0,
                           "from":start, "till":stop, "original":True, "deferred":None, "launch_failures":None},
                    events=[dict(id=task, kind=k, time=t, unknown=False) for k,t in probe.HISTORY])
    return row, item, 946086880, events, decision


class TestProbe(unittest.TestCase):
    def test_exact_probe_and_later_launch(self):
        row, item, offset, events, decision = fixture()
        events.insert(1, dict(type="other", payload=dict(id="other", text="t46159")))
        out = probe.validate(row, item, offset, iter(events), decision)
        self.assertEqual(out["events"].count("task_launched"), 1)
        self.assertFalse(out["worker_exit_observed"] or out["scientific_acceptance"])
        for private in ("synthetic", "192.0.2.10", "/tmp/", "port 22"):
            self.assertNotIn(private, json.dumps(out))

    def test_extra_direct_event_or_success_only_not_allowed(self):
        for payload in (dict(id="t46159"), dict(task_id="t46159"), dict(task=dict(id="t46159"))):
            args = fixture()
            args[3].append(dict(type="unexpected", ts=1797201952., payload=payload))
            with self.assertRaises(ValueError):
                probe.validate(*args)
        args = fixture()
        del args[3][:2]
        with self.assertRaises(ValueError):
            probe.validate(*args)

    def test_not_a_worker_timeout_or_different_transport(self):
        for error in ("launch acknowledgement timeout", "rc=124 err=timeout after 20s",
                      "rc=255 err=Connection closed by 192.0.2.10 port 22; worker started"):
            args = fixture()
            p = args[3][1]["payload"]
            p["error"] = p["error"].split("attempt 2: ")[0] + "attempt 2: " + error
            with self.assertRaises(ValueError):
                probe.validate(*args)

    def test_identity_times_and_review(self):
        for change in (lambda a: a[0].update(launch_ack_uncertain=True),
                       lambda a: a[0].update(submitted_at=0),
                       lambda a: a[1].update(start=24),
                       lambda a: a.__setitem__(2, 0),
                       lambda a: a[3][2].update(ts=0),
                       lambda a: a[3][3]["payload"].update(cmd="different"),
                       lambda a: a[3][5]["payload"].update(finished_at=0),
                       lambda a: a[4].update(actual_first_worker_started=True),
                       lambda a: a[4]["independent"].update(decision="pending")):
            args = list(fixture())
            change(args)
            with self.assertRaises(ValueError):
                probe.validate(*args)
