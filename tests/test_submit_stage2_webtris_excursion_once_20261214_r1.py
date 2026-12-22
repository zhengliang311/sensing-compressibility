"""Two M25 windows, simulated admission and collection only. No live connections."""
import base64
import json
from pathlib import Path
import shlex
import unittest
from unittest.mock import patch

from scripts.revision import submit_stage2_webtris_excursion_once_20261214_r1 as ctrl


def original(view):
    desired = ctrl.w.expected(view, "t90001", "node003")
    grid = ctrl.w.assets.prefixes.budgets(view)
    rows = []
    for b, sources in grid.items():
        total = 672 * (desired["N"]-b)
        weeks = [dict(week=i, valid_count=total, unretained_count=total, flagged_count=0,
                      flagged_valid=0, unflagged_valid=total, sse=total, flagged_sse=0,
                      unflagged_sse=total, p=0, q=0, max_unflagged_abs_error=1) for i in (1, 2)]
        rows.append(dict(budget=b, sources=sources, weeks=weeks))
    report = dict(desired, peak_rss_kib=200000, worker_pid=210, elapsed_seconds=7,
                  started_epoch=17, shrinkage_alpha=.3, covariance_rcond_lower_bound=.01, budgets=rows)
    body = ctrl.compact(report).encode()
    return desired, dict(task_id="t90001", node="node003", original_exit_code=0,
        original_exit_token_matches=True, state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY",
        remote_path=desired["output"]+"/complete.json", bytes=len(body),
        data_base64=base64.b64encode(body).decode())


class M25(unittest.TestCase):
    def test_prior_hold_without_remote_intent_stops_before_any_phase(self):
        from unittest.mock import Mock
        with patch.object(ctrl, "path", side_effect=lambda key,label: Mock(
                exists=lambda: label.endswith(".disposition"))), patch.object(ctrl, "read") as read, \
                patch.object(ctrl.access, "KeyObservationSession") as session:
            for fn, args in [(ctrl.install, ()), (ctrl.submit, (ctrl.VIEWS[0], "node005")),
                             (ctrl.collect, (ctrl.VIEWS[0],))]:
                with self.assertRaisesRegex(RuntimeError, "consumed"):
                    fn(*args)
            read.assert_not_called()
            session.assert_not_called()

    def test_installation_payload_and_actual_fold_source_records(self):
        ctrl.upstream()
        wire, members = ctrl.pack()
        self.assertEqual(6, len(members))
        self.assertLessEqual(len(wire), 65536)
        for row, member in zip(json.loads(wire), members, strict=True):
            self.assertEqual(base64.b64decode(row.pop("body_b64")),
                             Path(ctrl.__file__).with_name(row["name"]).read_bytes())
            self.assertEqual(row, member)
        for view in ctrl.VIEWS:
            request = ctrl.admission.request("node003", view, ctrl.prior.retained.prepared(members))
            self.assertEqual(request["graph_task"], ctrl.w.assets.GRAPHS[view])
            cmd = shlex.split(ctrl.access.transport.python_command(
                ctrl.admission.NODE, ctrl.compact(request), environment=ctrl.c.ENV))
            self.assertEqual(cmd[cmd.index("-c")-1], str(ctrl.w.PYTHON))
            self.assertIn("PYTHONDONTWRITEBYTECODE=1", cmd)

    def test_exclusive_window_resources_and_command(self):
        ids = set()
        for view in ctrl.VIEWS:
            item = ctrl.descriptor(view, "node005")
            self.assertEqual(shlex.split(item["cmd"])[-3:], ["--view",view,"--write"])
            args = ctrl.arguments(item)
            self.assertEqual(args[args.index("--ram-resource-family")+1], item["signature"])
            self.assertIn("--no-auto-requeue", args)
            self.assertEqual((item["cpu_cores"],item["ram_mb"],item["allowed_nodes"]), (1,4096,["node005"]))
            ids.add(item["signature"])
        self.assertEqual(len(ids), 2)
        with self.assertRaises(ValueError):
            ctrl.descriptor("full_training", "node005")
        with self.assertRaises(ValueError):
            ctrl.descriptor(ctrl.VIEWS[0], "node007")

    def test_original_exit_and_matching_weekly_report(self):
        first, second = ctrl.VIEWS
        expected, value = original(first)
        self.assertEqual(len(json.loads(ctrl.verified_body(value, expected, 0))["budgets"]), 15)
        wanted, other = original(second)
        self.assertEqual(len(json.loads(ctrl.verified_body(other, wanted, 0))["budgets"]), 16)
        with self.assertRaises(RuntimeError):
            ctrl.verified_body(dict(value, original_exit_token_matches=False), expected, 0)
        with self.assertRaises(ValueError):
            ctrl.verified_body(dict(value, remote_path=other["remote_path"]), wanted, 0)

    def test_no_second_request_after_consumed_intent(self):
        with patch.object(ctrl, "path") as slot, patch.object(ctrl.access, "KeyObservationSession") as session:
            slot.return_value.exists.return_value = True
            with self.assertRaises(RuntimeError):
                ctrl.submit(ctrl.VIEWS[0], "node003")
            with self.assertRaises(RuntimeError):
                ctrl.install()
            session.assert_not_called()

    def test_no_cli_after_incomplete_admission(self):
        _, members = ctrl.pack()
        intent = []
        with patch.object(ctrl, "path") as slot, patch.object(ctrl, "read", return_value=ctrl.prior.retained.prepared(members)), \
                patch.object(ctrl, "WATCH"), patch.object(ctrl.prior, "no_existing"), \
                patch.object(ctrl.c.protocol, "keys", return_value={}), patch.object(ctrl.access, "KeyObservationSession") as session, \
                patch.object(ctrl, "save", side_effect=lambda v,l,r: intent.append(l)), patch.object(ctrl.subprocess, "run") as cli:
            slot.return_value.exists.return_value = False
            result = session.return_value.__enter__.return_value.node.return_value
            result.returncode, result.stderr, result.stdout = 1, "incomplete", ""
            with self.assertRaises(RuntimeError):
                ctrl.submit(ctrl.VIEWS[0], "node003")
            self.assertEqual(intent, ["submission_intent","visibility"])
            cli.assert_not_called()
