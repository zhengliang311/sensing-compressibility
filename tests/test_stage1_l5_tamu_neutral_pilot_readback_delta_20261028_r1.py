"""FIRST two JSON/RAM-only asynchronous pilot original-collection contracts."""
import base64
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import readback_stage1_l5_tamu_neutral_pilots_once_20261028_r1 as readback


def fixture():
    pilots, cases, items, receipts, tasks = [], {}, [], [], {}
    for index, case in enumerate(readback.CASES):
        key = readback.control.worker.PILOTS[index]
        row = dict(target=dict(case=case, key=key, subset="L5", omega=1,
            output=(readback.control.worker.ROOT / "data" / (readback.control.NAME + "__" + key)).as_posix()),
            original_failed_task_id="synthetic-failed", original_output="/synthetic/failed", native_reader_output="/synthetic/native")
        cases[case] = dict(cache="/synthetic/" + case + ".pkl", neutral_directory="/synthetic/neutral/" + case,
            snapshot_baseline="synthetic_baseline.csv", N=1125 if index == 0 else 2000, T=8784, n_modes_max=1600 if index == 0 else 2400)
        item = readback.control.task(row, ["node002", "node003"]); task_id = "t" + str(99990 + index)
        receipt = dict(item, task_id=task_id, state="NEW_NEUTRAL_L5_PILOT_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)
        task = dict(id=task_id, signature=item["signature"], cmd=item["command"], cwd=readback.control.ROOT,
            cpu_cores=2, ram_mb=8192, allowed_nodes=item["allowed_nodes"], max_auto_retry=0,
            status="done" if index == 0 else "running", node="node002", exit_code=0,
            exit_status_path="/synthetic/exit", exit_status_token="synthetic-only", log_path="/synthetic/log")
        pilots.append(row); items.append(item); receipts.append(receipt); tasks[task_id] = task
    manifest = dict(schema=readback.control.NAME, pilots=pilots, cases=cases, scope="synthetic-only", accepted_neutral=dict(task_id="synthetic-proof"), remaining21_released=False)
    prepared = dict(state="TWO_NEUTRAL_L5_PILOTS_PREPARED_NOT_SUBMITTED", config=manifest, tasks=items)
    return prepared, manifest, receipts, tasks


class FirstNeutralPilotReadbackContracts(unittest.TestCase):
    def test_selected_case_terminal_can_be_collected_without_waiting_for_peer(self):
        prepared, manifest, receipts, tasks = fixture()
        first = tasks[receipts[0]["task_id"]]; second = tasks[receipts[1]["task_id"]]
        bound = readback.bind_task("tamu_load", prepared, manifest, receipts[0], first)
        self.assertEqual(bound[2]["id"], first["id"])
        self.assertIsNone(readback.bind_task("tamu_v2k", prepared, manifest, receipts[1], second))
        with self.assertRaisesRegex(RuntimeError, "sole actual receipt"):
            readback.bind_task("tamu_load", prepared, manifest, receipts[1], first)
        with self.assertRaisesRegex(RuntimeError, "identity/resources"):
            readback.bind_task("tamu_load", prepared, manifest, receipts[0], dict(first, ram_mb=4096))
        wanted = readback.expected_complete(bound[0], manifest, first)
        value = dict(wanted, captured_energy_fraction=0.93, results=[dict(epsilon=0.05, resolved=False)])
        body = (json.dumps(value) + "\n").encode()
        observed = dict(state="NEUTRAL_L5_PILOT_SMALL_COMPLETE_CAPTURED_ONLY", task_id=first["id"], node=first["node"],
            original_exit_code=0, original_exit_token_matches=True, remote_path=bound[1]["output"] + "/complete.json",
            bytes=len(body), data_base64=base64.b64encode(body).decode())
        received, result = readback.decode_complete(observed, first, bound[1], wanted)
        self.assertEqual(received, body); self.assertFalse(result["scientific_acceptance"])
        self.assertEqual(result["captured_energy_fraction"], 0.93)
        bad = copy.deepcopy(observed); bad["remote_path"] = "/synthetic/old/complete.json"
        with self.assertRaisesRegex(RuntimeError, "identity/path"): readback.decode_complete(bad, first, bound[1], wanted)

    def test_each_selected_result_is_retained_before_parsing_and_failures_end_the_request(self):
        prepared, manifest, receipts, tasks = fixture()
        task = tasks[receipts[0]["task_id"]]
        bound = readback.bind_task("tamu_load", prepared, manifest, receipts[0], task)
        publications = []; session = SimpleNamespace(selected_gateway="GPU2", node=Mock(return_value=SimpleNamespace(returncode=0, stdout="not JSON", stderr="")))
        with patch.object(readback, "save", side_effect=lambda case,label,value: publications.append((case,label,value))):
            with self.assertRaises(json.JSONDecodeError): readback.collect_case(bound, manifest, session)
        session.node.assert_called_once(); self.assertEqual(publications[0][:2], ("tamu_load", "result"))
        self.assertEqual(publications[0][2]["stdout"], "not JSON")
        session.node.reset_mock(); session.node.return_value = SimpleNamespace(returncode=2, stdout="retained partial", stderr="synthetic capture failure")
        with patch.object(readback, "save", side_effect=lambda case,label,value: publications.append((case,label,value))):
            with self.assertRaisesRegex(RuntimeError, "no later request"): readback.collect_case(bound, manifest, session)
        session.node.assert_called_once()
        failure = dict(state="NEUTRAL_L5_PILOT_ORIGINAL_FAILURE_LOG_ONLY", task_id=task["id"], node=task["node"], original_exit_code=1,
            original_exit_token_matches=True, log_tail="synthetic original failure")
        session.node.reset_mock(); session.node.return_value = SimpleNamespace(returncode=0, stdout=json.dumps(failure), stderr="")
        failed_bound = (bound[0], bound[1], dict(task, exit_code=1))
        with patch.object(readback, "save", side_effect=lambda case,label,value: publications.append((case,label,value))):
            disposition = readback.collect_case(failed_bound, manifest, session)
        session.node.assert_called_once(); self.assertIn("ORIGINAL_FAILURE", disposition["state"])
        self.assertFalse(disposition["scientific_acceptance"])


if __name__ == "__main__": unittest.main()
