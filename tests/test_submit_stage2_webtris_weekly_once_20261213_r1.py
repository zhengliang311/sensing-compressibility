"""Contract tests, no Scheduleurm calls, data files or network."""
import ast
import json
import unittest
from unittest.mock import Mock, patch

from scripts.revision import submit_stage2_webtris_weekly_once_20261213_r1 as ctrl


class Controller(unittest.TestCase):
    def test_new_members_and_original_inputs(self):
        wire, members = ctrl.package()
        self.assertLessEqual(len(wire), 65536)
        self.assertEqual([m["name"] for m in members], [ctrl.w.NAME + ".py", ctrl.w.weekly.__name__ + ".py"])
        self.assertEqual(len(json.loads(wire)), 2)
        self.assertEqual(len(ctrl.w.source_inputs()), 8)
        code = ctrl.node_source()
        ast.parse(code, feature_version=(3, 10))
        self.assertIn("worker.window_module()", code)
        self.assertNotIn("binding_definition()", code)
        self.assertNotIn("worker.run(", code)
        self.assertNotIn("np.load(", code)

    def test_stale_binding_or_resource_wait(self):
        item = ctrl.descriptor("node003")
        inputs = ctrl.w.source_inputs()
        rows = [dict(role=k, path=v["path"], ready=True, bytes=v["max_bytes"]) for k,v in inputs.items()]
        obs = dict(state="NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY", case=ctrl.w.CASE, node=item["node"],
                   uid=1004,gid=1008,runtime=dict(ctrl.w.RUNTIME,scipy="1.13.1"), resource_ready=True,
                   arrays_read=False, scientific_execution=False, capacity_reserved=False, inputs=rows)
        ctrl.check_admission(item,inputs,obs)
        with self.assertRaises(RuntimeError):
            ctrl.check_admission(item, inputs, dict(obs,resource_ready=False))
        next(r for r in rows if r["role"]=="window_source")["bytes"]-=1
        with self.assertRaises(RuntimeError):
            ctrl.check_admission(item, inputs, obs)
        self.assertNotIn("20261125", item["cmd"])
        self.assertIn("--write", item["cmd"])
        self.assertEqual(item["output"],ctrl.w.expected("t987654","node003")["output"])

    def test_consumed_before_session(self):
        present=Mock()
        present.exists.return_value=True
        with patch.object(ctrl,"path",return_value=present), patch.object(ctrl.access,"KeyObservationSession") as session:
            with self.assertRaisesRegex(RuntimeError,"consumed"):
                ctrl.submit("node004")
            with self.assertRaisesRegex(RuntimeError,"consumed"):
                ctrl.collect()
            session.assert_not_called()
