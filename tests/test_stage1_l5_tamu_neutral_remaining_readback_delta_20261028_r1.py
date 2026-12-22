"""FIRST own-key natural-shard binding and asynchronous small-original contracts."""
import base64
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import readback_stage1_l5_tamu_neutral_remaining_once_20261028_r1 as readback


def fixture(case):
    c = readback.control.context(case)
    rows = [dict(target=target, original_failed_task_id="synthetic-failed", original_output="/synthetic/failed",
        native_reader_output="/synthetic/native") for target in readback.control.worker.coordinates(case)]
    manifest = dict(schema=readback.control.NAME, case=case, targets=rows, other_case_released_by_this_entry=False,
        scope="synthetic-only", accepted_neutral=dict(task_id="synthetic-export"), accepted_pilot=dict(case=case, task_id="synthetic-pilot"),
        cases={case: dict(cache="/synthetic/source.pkl", neutral_directory="/synthetic/neutral/" + case, snapshot_baseline="synthetic.csv",
            N=1125 if case == "tamu_load" else 2000, T=8784, n_modes_max=1600 if case == "tamu_load" else 2400)})
    items = [readback.control.task(c, row, ["node002", "node003"]) for row in rows]
    prepared = dict(state="CASE_REMAINING_L5_PREPARED_NOT_SUBMITTED", case=case, config=manifest, tasks=items)
    item = items[0]; task_id = "t99991"
    receipt = dict(item, task_id=task_id, state="NEW_REMAINING_NATURAL_L5_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)
    task = dict(id=task_id, signature=item["signature"], cmd=item["command"], cwd=readback.control.ROOT,
        cpu_cores=2, ram_mb=8192, allowed_nodes=item["allowed_nodes"], max_auto_retry=0, status="done", node="node003", exit_code=0,
        exit_status_path="/synthetic/exit", exit_status_token="synthetic-only", log_path="/synthetic/log")
    return c, rows[0]["target"]["key"], prepared, manifest, receipt, task


class FirstNaturalShardReadbackContracts(unittest.TestCase):
    def test_only_frozen_own_case_key_receipt_binds_and_unfavourable_candidate_is_preserved(self):
        for case, count in (("tamu_load", 9), ("tamu_v2k", 12)):
            c, key, prepared, manifest, receipt, task = fixture(case)
            self.assertEqual(len(manifest["targets"]), count)
            bound = readback.bind_task(c, key, prepared, manifest, receipt, task)
            self.assertEqual(bound[0]["target"]["key"], key)
            self.assertIsNone(readback.bind_task(c, key, prepared, manifest, receipt, dict(task, status="running")))
            other = "tamu_v2k" if case == "tamu_load" else "tamu_load"
            with self.assertRaisesRegex(RuntimeError, "frozen natural key"):
                readback.bind_task(c, readback.control.worker.coordinates(other)[0]["key"], prepared, manifest, receipt, task)
            with self.assertRaisesRegex(RuntimeError, "identity/resources"):
                readback.bind_task(c, key, prepared, manifest, receipt, dict(task, cpu_cores=4))
            wanted = readback.expected_complete(bound[0], manifest, task)
            value = dict(wanted, captured_energy_fraction=0.93, quality=dict(finite=True, maximum_relative_residual=2.e-7), results=[dict(epsilon=0.05,resolved=False)])
            body = (json.dumps(value) + "\n").encode()
            observed = dict(state="NATURAL_L5_SHARD_SMALL_COMPLETE_CAPTURED_ONLY", task_id=task["id"], node=task["node"],
                original_exit_code=0, original_exit_token_matches=True, remote_path=bound[1]["output"] + "/complete.json", bytes=len(body),
                data_base64=base64.b64encode(body).decode())
            received, result = readback.decode_complete(observed, task, bound[1], wanted)
            self.assertEqual(received, body); self.assertFalse(result["scientific_acceptance"])
            self.assertEqual(result["quality"]["maximum_relative_residual"], 2.e-7)
            self.assertEqual(result["accepted_pilot"]["case"], case)

    def test_nonterminal_key_consumes_nothing_and_selected_result_precedes_parsing(self):
        c, key, prepared, manifest, receipt, task = fixture("tamu_load")
        labels = []
        def load(context, label):
            self.assertEqual(context, c); labels.append(label)
            return {"prepared":prepared,"manifest":manifest,"submission_"+key+"_receipt":receipt}[label]
        with patch.object(Path,"exists",return_value=False), patch.object(readback.control,"load",side_effect=load), patch.object(
                readback.control.records,"exact_queue_records",return_value={task["id"]:dict(task,status="running")}) as cached, patch.object(
                readback.control.access.shared,"KeyObservationSession") as session, patch.object(readback,"save") as save:
            report = readback.execute(c["case"], key)
        self.assertEqual(report["state"],"NATURAL_L5_SHARD_NOT_CACHED_TERMINAL_NO_SESSION")
        self.assertEqual(labels,["prepared","manifest","submission_"+key+"_receipt"])
        cached.assert_called_once_with([task["id"]]); session.assert_not_called(); save.assert_not_called()
        bound = readback.bind_task(c,key,prepared,manifest,receipt,task); publications=[]
        session = SimpleNamespace(selected_gateway="GPU2",node=Mock(return_value=SimpleNamespace(returncode=0,stdout="invalid JSON",stderr="")))
        with patch.object(readback,"save",side_effect=lambda case,key,label,value:publications.append((case,key,label,value))):
            with self.assertRaises(json.JSONDecodeError):readback.collect_key(bound,manifest,session)
        session.node.assert_called_once(); self.assertEqual(publications[0][:3],(c["case"],key,"result"))
        self.assertEqual(publications[0][3]["stdout"],"invalid JSON")
        session.node.reset_mock();session.node.return_value=SimpleNamespace(returncode=2,stdout="retained partial",stderr="synthetic capture failure")
        with patch.object(readback,"save",side_effect=lambda case,key,label,value:publications.append((case,key,label,value))):
            with self.assertRaisesRegex(RuntimeError,"no later request"):readback.collect_key(bound,manifest,session)
        session.node.assert_called_once()


if __name__ == "__main__": unittest.main()
