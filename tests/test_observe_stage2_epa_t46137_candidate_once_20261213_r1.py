"""In-memory cases for the t46137 diagnostic only; no remote or queue access."""
import ast
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import observe_stage2_epa_t46137_candidate_once_20261213_r1 as m


def pair():
    def attempt(first):
        t = 10 if first else 1000
        return dict(queue_binding=not first, timeout_attempt_2=first, launch=dict(started=t,process="PID_ABSENT"),
                    exit=dict(epoch=t+1, code=0 if first else 1, marker_matches=True))
    return dict(task_id=m.TASK,node=m.NODE,case=m.CASE,output=str(m.maps.w.OUTPUT/m.CASE),
                state="HOLD_ORIGINAL_LAUNCH_METADATA_ONLY",writer_resolved=False,unbound_attempts=0,
                attempts=[attempt(False),attempt(True)],log=dict(bytes=648,mtime=1000.5),
                summary=dict(bytes=3314,mtime=450),map_file=dict(bytes=14101803,mtime=450))


class Candidate(TestCase):
    def test_order_uses_launch_clock_not_shared_mtime(self):
        meta = pair()
        self.assertEqual(m.bound(meta),1)
        meta["attempts"][1]["exit"]["marker_matches"]=False
        with self.assertRaises(ValueError):
            m.bound(meta)

    def test_only_two_small_reads_and_no_ordinary_copy(self):
        ast.parse(m.SOURCE)
        self.assertEqual(m.SOURCE.count("=small("),2)
        self.assertNotIn("=small(out/\"map.json\"",m.SOURCE)
        self.assertNotIn("first_copy.json",m.SOURCE)
        with patch.object(m, "TARGET") as target, patch.object(m.maps.access, "KeyObservationSession") as session:
            target.exists.return_value=True
            with patch.object(m.sys,"argv",["candidate"]):
                with self.assertRaises(RuntimeError):
                    m.observe()
            session.assert_not_called()
