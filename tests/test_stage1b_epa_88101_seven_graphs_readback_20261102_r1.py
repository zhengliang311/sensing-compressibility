"""FIRST2 fixed new graph readback contracts, entirely local and in memory."""
import ast
import base64
from contextlib import nullcontext
import copy
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import readback_stage1b_epa_88101_seven_graphs_once_20261102_r1 as scope


def bound(case):
    fixed = scope.identity(case); item = scope.control.task(case, fixed["node"])
    row = dict(id=fixed["task_id"], signature=item["signature"], cmd=item["command"], cwd=scope.control.ROOT,
        cpu_cores=item["cpu_cores"], ram_mb=item["ram_mib"], allowed_nodes=[fixed["node"]], max_auto_retry=0,
        status="done", exit_code=0, node=fixed["node"], exit_status_path=fixed["exit_path"],
        exit_status_token=fixed["exit_token"], log_path=fixed["log_path"])
    return item, row


def response(case):
    fixed = scope.identity(case); item, _ = bound(case)
    body = json.dumps(scope.expected_complete(case), sort_keys=True).encode()
    value = dict(state="EPA_SEVEN_GRAPH_SMALL_COMPLETE_CAPTURED_ONLY", task_id=fixed["task_id"], node=fixed["node"], uid=1004, gid=1008,
        original_exit="0\t1793590000.25\t" + fixed["exit_token"] + "\n", original_exit_code=0,
        original_exit_token_matches=True, manifest_or_array_bodies_read=False,
        remote_path=item["output"] + "/complete.json", bytes=len(body), data_base64=base64.b64encode(body).decode())
    return body, value


class FirstSevenReadbackContracts(unittest.TestCase):
    def test_first_actual_seven_receipts_native_ids_and_success_terminal_only(self):
        actual = json.loads(scope.ACTUAL.read_text(encoding="utf-8"))
        native = json.loads(scope.NATIVE_CAPTURE.read_text(encoding="utf-8"))
        self.assertEqual(set(scope.FIXED), set(scope.control.worker.CASES))
        for case in scope.FIXED:
            fixed = scope.identity(case); item, row = bound(case)
            receipt = json.loads(Path(str(scope.control.BASE) + "." + case + "_submission_receipt.json").read_text(encoding="utf-8"))
            original = next(value for value in native["tasks"] if value["id"] == fixed["task_id"])
            self.assertEqual((original["node"], original["exit_status_path"], original["exit_status_token"], original["log_path"]),
                (fixed["node"], fixed["exit_path"], fixed["exit_token"], fixed["log_path"]))
            self.assertEqual(scope.bind_task(case, receipt, actual, row), (item, row))
            running = dict(row, status="running", exit_code=None)
            self.assertIsNone(scope.bind_task(case, receipt, actual, running))
            for key, value in (("exit_status_token", "wrong"), ("exit_code", 1), ("node", "node007"), ("status", "failed")):
                with self.assertRaises(RuntimeError):
                    scope.bind_task(case, receipt, actual, dict(row, **{key: value}))
        case = next(iter(scope.FIXED))
        with mock.patch.object(scope, "context", return_value=None), mock.patch.object(scope, "save") as save, \
                mock.patch.object(scope.control.access, "KeyObservationSession") as session:
            self.assertEqual(scope.execute(case)["state"], "EPA_GRAPH_NOT_CACHED_SUCCESS_TERMINAL_NO_SESSION")
            session.assert_not_called(); save.assert_not_called()
        ast.parse(Path(scope.__file__).read_bytes(), feature_version=(3, 10))
        ast.parse(scope.SOURCE, feature_version=(3, 10))
        self.assertIn("stream.read(4097)", scope.SOURCE)
        self.assertIn("stream.read(65537)", scope.SOURCE)
        self.assertIn("stream.read(4096)", scope.SOURCE)
        self.assertIn("if len(encoded.encode())>102400", scope.SOURCE)

    def test_first_raw_result_token_decode_one_request_and_single_original_copy(self):
        case = next(iter(scope.FIXED)); item, row = bound(case); body, value = response(case)
        self.assertEqual(scope.decode_complete(case, value, item), body)
        wrong = copy.deepcopy(value); wrong["original_exit"] = "0\t1793590000.25\twrong\n"
        with self.assertRaises(RuntimeError):
            scope.decode_complete(case, wrong, item)
        wrong = dict(value, bytes=65537, data_base64=base64.b64encode(b"x" * 65537).decode())
        with self.assertRaises(RuntimeError):
            scope.decode_complete(case, wrong, item)
        with mock.patch.object(scope, "save") as save, mock.patch.object(scope.json, "loads") as parse:
            with self.assertRaises(RuntimeError):
                scope.retain_reply(case, SimpleNamespace(returncode=2, stdout="already retained", stderr="failed"), "GPU2")
            self.assertEqual(save.call_args.args[2]["stdout"], "already retained"); parse.assert_not_called()
        session = mock.Mock(selected_gateway="GPU2")
        session.node.return_value = SimpleNamespace(returncode=0, stdout=json.dumps(value), stderr="")
        manager = mock.MagicMock(); manager.__enter__.return_value = session
        with mock.patch.object(scope, "context", return_value=(item, row)), mock.patch.object(scope, "save") as save, \
                mock.patch.object(scope.control.access, "KeyObservationSession", return_value=manager), \
                mock.patch.object(scope, "copy_original", return_value=scope.DESTINATION / case / "complete.json") as copy_original:
            report = scope.execute(case)
            self.assertEqual(report["original_files"], 1)
            session.node.assert_called_once(); copy_original.assert_called_once_with(case, body)
            self.assertEqual([call.args[1] for call in save.call_args_list], ["intent", "result"])
        files = {}; directories = set()
        def mkdir(path, **kwargs):
            key = path.as_posix()
            if key in directories: raise FileExistsError(key)
            directories.add(key)
        def open_new(path, mode, **kwargs):
            self.assertEqual(mode, "xb"); key = path.as_posix()
            if key in files: raise FileExistsError(key)
            stream = io.BytesIO(); files[key] = stream; return nullcontext(stream)
        with mock.patch.object(scope.Path, "mkdir", autospec=True, side_effect=mkdir), \
                mock.patch.object(scope.Path, "open", autospec=True, side_effect=open_new), \
                mock.patch.object(scope.Path, "read_bytes", autospec=True, side_effect=lambda path: files[path.as_posix()].getvalue()) as read:
            path = scope.copy_original(case, body)
            self.assertEqual(files[path.as_posix()].getvalue(), body); read.assert_called_once()
            with self.assertRaises(FileExistsError): scope.copy_original(case, body)


if __name__ == "__main__":
    unittest.main()
