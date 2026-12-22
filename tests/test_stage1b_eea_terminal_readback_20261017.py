"""First synthetic cases for the new fixed EEA terminal-only SSH scope."""
import ast
import base64
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import readback_stage1b_eea_boundary_once_20261017 as reader


def observation():
    return dict(task_id="t7777", node="node006", uid=1004, gid=1008, original_exit_code=0,
        original_exit_identity_matches=True, arrays_or_future_payloads_read=False,
        files=[dict(relative=name, remote_path=reader.OUTPUT + "/" + name, bytes=3,
                    sha256="0" * 64, data_base64=base64.b64encode(b"{}\n").decode())
               for name in reader.RELATIVES])


def test_new_remote_scope_parses_and_checks_original_exit_before_five_json_reads():
    ast.parse(reader.SOURCE, feature_version=(3, 10))
    assert reader.SOURCE.index("if not matched or code!=0") < reader.SOURCE.index("for relative in relatives")
    assert "sftp" not in reader.SOURCE and "np.load" not in reader.SOURCE


def test_original_fixed_five_byte_bodies_decode_without_future_or_array_scope():
    records, decoded = reader.decode_originals(observation(), {"id": "t7777", "node": "node006"})
    assert [record["relative"] for record in records] == list(reader.RELATIVES)
    assert decoded == [b"{}\n"] * 5


@pytest.mark.parametrize("failure", ["wrong_relative", "array_scope"])
def test_scope_mismatch_cannot_reach_original_file_install(failure):
    observed = observation()
    if failure == "wrong_relative":
        observed["files"][-1]["relative"] = "train_pm25.npy"
    else:
        observed["arrays_or_future_payloads_read"] = True
    with pytest.raises(RuntimeError):
        reader.decode_originals(observed, {"id": "t7777", "node": "node006"})


def test_new_terminal_admission_requires_cached_done_exit0_before_intent_or_session():
    receipt = dict(state="EEA_BOUNDARY_SUBMITTED_ONLY", signature=reader.SIGNATURE,
                   output=reader.OUTPUT, task_id="t7777")
    task = dict(id="t7777", signature=reader.SIGNATURE, node="node006",
                exit_status_path="/tmp/synthetic.status", exit_status_token="synthetic")
    with patch.object(reader, "RECEIPT", SimpleNamespace(read_text=lambda **kwargs: json.dumps(receipt))):
        for status, exit_code in (("running", 0), ("done", 1), ("done", 0)):
            task.update(status=status, exit_code=exit_code)
            queue = SimpleNamespace(read_text=lambda **kwargs: json.dumps({"tasks": [task]}))
            with patch.object(reader, "QUEUE", queue):
                if (status, exit_code) == ("done", 0):
                    assert reader.exact_task()["id"] == "t7777"
                else:
                    with pytest.raises(RuntimeError, match="before intent or Session"):
                        reader.exact_task()
