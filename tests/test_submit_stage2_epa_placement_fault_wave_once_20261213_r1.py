"""Probe-wave transitions with synthetic plans, task rows, in-memory logs and first copies."""
import base64
from contextlib import ExitStack
import io
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch, mock_open

from scripts.revision import submit_stage2_epa_placement_fault_wave_once_20261213_r1 as wave
from tests.test_stage2_epa_placement_fault_wave_20261213_r1 import local
from tests.test_stage2_epa_placement_fault_range_binding_20261213_r1 import fixture, L1, L2, NODE


class ProbeController(TestCase):
    def test_measurement_must_match_and_occupied_scoring_cannot_repeat(self):
        with local(L1,elapsed_seconds=20.,cpu_seconds=24.) as (first, intents, decision):
            req, plan = wave.score_request(L1,53,24,36,12,1)
            self.assertEqual(plan["measured"]["computed_owner_coordinates"],24)
            with self.assertRaises(ValueError):
                wave.score_request(L1,53,24,48,12,1)
            key = wave.edge.key_for(L1,req)
            item = wave.binding.score_descriptor(req,NODE)
            intents[wave.edge.path(key,"submission_intent")] = dict(item,state=wave.INTENTS[0],watch_start=400)
            self.assertEqual(wave.original_range(L1,53,24,36),req)
            with patch.object(wave.access,"KeyObservationSession") as session, self.assertRaises(ValueError):
                wave.submit(L1,53,24,36,node=NODE,target_seconds=12,parallel_slots=1)
            session.assert_not_called()
            with self.assertRaises(ValueError):
                wave.original_range(L1,53,0,24)

    def test_same_node_check_admission_stops_before_cli_on_missing_input(self):
        req, pilot, key, files = fixture(L2)
        data = dict(files)
        data[wave.check.path("source","prepared")] = {"installed":"only_in_memory"}
        with ExitStack() as stack:
            def mock(obj,key,**kw):
                return stack.enter_context(patch.object(obj,key,**kw))
            mock(wave,"original_range",return_value=req)
            for ctrl in (wave.edge,wave.check,wave):
                mock(ctrl,"read",side_effect=data.__getitem__)
            mock(wave.edge,"pilot_report",return_value=pilot)
            mock(Path,"glob",return_value=[])
            mock(Path,"exists",return_value=False)
            mock(wave,"WATCH").stat.return_value.st_size=600
            mock(wave.check.admission,"request",return_value={})
            mock(wave.edge.prior,"no_existing")
            save = mock(wave.check,"save")
            mock(wave.check,"retain",return_value={})
            mock(wave.check.admission,"check",side_effect=ValueError("missing dependency"))
            conn = mock(wave.access,"KeyObservationSession").return_value.__enter__.return_value
            run = mock(wave.subprocess,"run")
            with self.assertRaisesRegex(ValueError,"missing dependency"):
                wave.submit(L2,req["budget"],req["start"],req["stop"])
            self.assertEqual(conn.node.call_args.args[0],NODE)
            self.assertEqual(save.call_args.args[:2],(key,"submission_intent"))
            intent = save.call_args.args[2]
            self.assertEqual((intent["watch_start"],intent["state"],intent["shard_task_id"]),
                             (600,wave.INTENTS[1],"t99996"))
            run.assert_not_called()

    def collect_mock(self, checking, retry):
        req, pilot, key, files = fixture(L1)
        ctrl = wave.check if checking else wave.edge
        receipt = files[ctrl.path(key,"receipt")]
        task = receipt["task_id"]
        saved = files[ctrl.path(key,"first_copy")]
        body = json.dumps(files[saved["original"]]).encode()
        row = dict(status="done",node=NODE,started_at=1,finished_at=2,exit_code=0,exit_status_token="simulated",
                   exit_status_path="/tmp/scheduleurm_exit_"+task+"_example",log_path="/tmp/sched_"+task+".log")
        identity = dict(id=task,node=NODE)
        events = [dict(type="task_launched",payload=identity),dict(type="post_launch_snapshot",payload=dict(task=identity))]
        if retry:
            events.insert(0,dict(type="task_launch_retry",payload=dict(task_id=task)))
        log = io.BytesIO(b" "*123+b"\n".join(json.dumps(x).encode() for x in events))
        with ExitStack() as stack:
            def mock(obj,key,**kw):
                return stack.enter_context(patch.object(obj,key,**kw))
            mock(wave,"original_range",return_value=req)
            mock(wave.edge,"pilot_report",return_value=pilot)
            for service in (wave.edge,wave.check,wave):
                mock(service,"read",side_effect=files.__getitem__)
            mock(Path,"exists",return_value=False)
            mock(wave.records,"exact_queue_records",return_value={task:row})
            mock(wave.edge.maps,"match",return_value={})
            mock(wave,"WATCH").open.return_value=log
            save = mock(ctrl,"save")
            client = mock(wave.access,"KeyObservationSession")
            mock(ctrl,"retain",return_value=dict(task_id=task,node=NODE,original_exit_code=0,
                   original_exit_token_matches=True,state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY",
                   remote_path=receipt["output"]+"/complete.json",data_base64=base64.b64encode(body).decode(),bytes=len(body)))
            mock(Path,"mkdir")
            mock(Path,"open",new=mock_open())
            mock(Path,"read_bytes",return_value=body)
            args = L1,req["budget"],req["start"],req["stop"]
            if retry:
                with self.assertRaisesRegex(RuntimeError,"prior launch attempt"):
                    wave.collect(*args,checking=checking)
                client.assert_not_called()
                save.assert_not_called()
            else:
                self.assertEqual(wave.collect(*args,checking=checking),saved)
                self.assertEqual(save.call_args.args,(key,"first_copy",saved))

    def test_both_original_outputs_have_distinct_collection_shapes(self):
        for checking in (False, True):
            with self.subTest(checking=checking):
                self.collect_mock(checking,False)

    def test_acknowledged_retry_does_not_reach_readback(self):
        self.collect_mock(True,True)
