"""Synthetic launch metadata and summary only; no actual session or queue."""
import base64
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from scripts.revision import collect_stage2_epa_t46147_first_check_once_20261214_r1 as c


def pair():
    out = str(c.stored.w.OUTPUT/c.CASE)
    attempts = [dict(timeout_attempt_1=i==0, queue_binding=i==1,
                     launch=dict(started=i*10+1, process="PID_ABSENT"),
                     exit=dict(code=i, epoch=i*10+2, marker_matches=True)) for i in (1, 0)]
    meta = dict(task_id=c.TASK, node=c.NODE, case=c.CASE, output=out, attempts=attempts, unbound_attempts=0,
                state="HOLD_ORIGINAL_LAUNCH_METADATA_ONLY", log=dict(bytes=669,mtime=11.5),
                summary=dict(bytes=908,mtime=500))
    tail = c.stored.w.NAME+'.py", line 147, in main\nraise FileExistsError(target)\nFileExistsError: '+out
    crash = dict(type="task_crashed", ts=1797191634.2977178,
                 payload=dict(id=c.TASK, node=c.NODE, log_size=669, tail=tail))
    return meta, crash


class VerificationCopy(TestCase):
    def test_both_exits_and_preexisting_directory(self):
        meta, crash = pair()
        self.assertEqual(c.evidence(meta, crash), 1)
        for which in (0, 1):
            bad, _ = pair()
            bad["attempts"][which]["exit"]["marker_matches"] = False
            with self.assertRaises(ValueError):
                c.evidence(bad, crash)
        crash["payload"]["tail"] = crash["payload"]["tail"].replace("147", "158")
        with self.assertRaises(ValueError):
            c.evidence(meta, crash)

    def test_no_unrecorded_or_concurrent_writer(self):
        meta, crash = pair()
        with self.assertRaises(ValueError):
            c.evidence(dict(meta, unbound_attempts=1), crash)
        meta["attempts"][0]["launch"]["started"] = 1.5
        with self.assertRaises(ValueError):
            c.evidence(meta, crash)

    def test_first_check_identity_size_and_runtime(self):
        wanted = c.stored.w.expected(c.CASE,c.TASK,c.NODE,"t46143",14630,366527)
        for edit in ({}, dict(source_task="t46141"), dict(elapsed_seconds=2.), dict(weight_denominator=98)):
            raw = dict(wanted, tied_groups=4, peak_rss_kib=1680, elapsed_seconds=.42)
            raw.update(edit)
            b = json.dumps(raw,separators=(",",":")).encode().ljust(908)
            value = dict(node=c.NODE, body=base64.b64encode(b).decode())
            if edit:
                with self.assertRaises(ValueError):
                    c.checked_body(value,wanted,1)
            else:
                self.assertEqual(c.checked_body(value,wanted,1),b)
                value["body"] = base64.b64encode(b[:-1]).decode()
                with self.assertRaises(ValueError):
                    c.checked_body(value,wanted,1)

    def test_preexisting_intent_or_destination_blocks_session(self):
        with patch.object(c.sys, "argv", ["fixture"]), patch.object(Path, "cwd", return_value=c.stored.c.LOCAL), \
                patch.object(c.stored.access, "KeyObservationSession") as session:
            for occupied in (True, False):
                with patch.object(Path, "exists", return_value=occupied), \
                        patch.object(Path, "glob", return_value=[Path("prior.intent.json")]):
                    with self.assertRaisesRegex(RuntimeError,"unavailable"):
                        c.collect()
            session.assert_not_called()
