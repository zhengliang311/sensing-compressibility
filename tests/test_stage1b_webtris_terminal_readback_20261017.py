"""New fixed WebTRIS terminal scope; synthetic records, no requests or copies."""
import ast
import base64
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import readback_stage1b_webtris_boundary_once_20261017 as reader


def observation():
    return dict(task_id="t7278", node="node004", uid=1004, gid=1008, original_exit_code=0,
        original_exit_identity_matches=True, arrays_or_future_payloads_read=False,
        files=[dict(relative=name, remote_path=reader.OUTPUT + "/" + name, bytes=3,
                    sha256="0" * 64, data_base64=base64.b64encode(b"{}\n").decode())
               for name in reader.RELATIVES])


def test_fixed_five_sources_and_original_exit_precede_small_file_reads():
    ast.parse(reader.SOURCE, feature_version=(3, 10))
    assert reader.RELATIVES == ("complete.json", "source_input_scope.json", "full_training/manifest.json",
                               "train2w_hold2w/manifest.json", "train4w_hold2w/manifest.json")
    assert reader.SOURCE.index("if not matched or code!=0") < reader.SOURCE.index("for relative in relatives")
    assert "gzip" not in reader.SOURCE and "np.load" not in reader.SOURCE and "sftp" not in reader.SOURCE
    records, raw = reader.decode_originals(observation(), {"id": "t7278", "node": "node004"})
    assert len(records) == len(raw) == 5


def test_old_family_or_wrong_view_file_cannot_enter_new_original_copy():
    value = observation()
    value["files"][3]["relative"] = "train2018_hold2019/manifest.json"
    with pytest.raises(RuntimeError, match="file coverage"):
        reader.decode_originals(value, {"id": "t7278", "node": "node004"})


@pytest.mark.parametrize("sizes", [[16385, 3, 3, 3, 3], [8000, 8000, 8000, 8000, 8000]])
def test_declared_original_byte_ceilings_hold_without_expansion(sizes):
    value = observation()
    for record, size in zip(value["files"], sizes):
        record.update(bytes=size, data_base64=base64.b64encode(b"x" * size).decode())
    with pytest.raises(RuntimeError):
        reader.decode_originals(value, {"id": "t7278", "node": "node004"})


def test_cached_done_exit0_is_required_before_consumption_or_session():
    receipt = dict(state="WEBTRIS_BOUNDARY_SUBMITTED_ONLY", signature=reader.SIGNATURE,
                   output=reader.OUTPUT, task_id="t7278")
    task = dict(id="t7278", signature=reader.SIGNATURE, node="node004",
                exit_status_path="/tmp/synthetic.status", exit_status_token="synthetic")
    with patch.object(reader, "RECEIPT", SimpleNamespace(read_text=lambda **kwargs: json.dumps(receipt))):
        for status, exit_code in (("running", 0), ("done", 1), ("done", 0)):
            task.update(status=status, exit_code=exit_code)
            queue = SimpleNamespace(read_text=lambda **kwargs: json.dumps({"tasks": [task]}))
            with patch.object(reader, "QUEUE", queue):
                if (status, exit_code) == ("done", 0):
                    assert reader.exact_task()["id"] == "t7278"
                else:
                    with pytest.raises(RuntimeError, match="before intent or Session"):
                        reader.exact_task()
