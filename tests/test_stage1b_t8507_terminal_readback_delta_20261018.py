"""Only the new t8507 nonterminal non-consumption contract."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "scripts/revision/readback_stage1b_tamu_load_t8507_boundary_once_20261018.py"
SPEC = importlib.util.spec_from_file_location("new_t8507_readback", SOURCE)
READBACK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(READBACK)


class NewT8507TerminalScope(unittest.TestCase):
    def test_queued_and_running_leave_intent_and_session_untouched(self):
        nodes = [f"node{i:03d}" for i in range(1, 7)]
        receipt = dict(state="NEW_TAMU_LOAD_BOUNDARY_SUBMITTED_ONLY", task_id="t8507",
            signature=READBACK.SIGNATURE, output=READBACK.OUTPUT, allowed_nodes=nodes, scientific_acceptance=False,
            source_upload_record="logs/stage1b_tamu_load_source_stream_upload_20261018_r1.disposition.json")
        prepared = dict(state="NEW_TAMU_LOAD_BOUNDARY_PREPARED_NOT_SUBMITTED",
            task=dict(command="new-fixed-TAMU-command", output=READBACK.OUTPUT, allowed_nodes=nodes))
        for status in ("queued", "running"):
            queue = dict(tasks=[dict(id="t8507", signature=READBACK.SIGNATURE, cmd="new-fixed-TAMU-command",
                cwd=READBACK.ROOT, status=status, exit_code=None)])

            def read(path, *args, **kwargs):
                if str(path).endswith(".receipt.json"):
                    return json.dumps(receipt)
                if str(path).endswith(".prepared.json"):
                    return json.dumps(prepared)
                if path == READBACK.QUEUE:
                    return json.dumps(queue)
                raise AssertionError("unexpected source read")

            with self.subTest(status=status), patch.object(Path, "read_text", read), \
                    patch.object(READBACK, "save") as save, patch.object(READBACK.access, "KeyObservationSession") as session:
                result = READBACK.run_once()
                self.assertEqual(result["state"], "LOCAL_TAMU_NOT_TERMINAL_NO_INTENT_OR_SESSION")
                save.assert_not_called()
                session.assert_not_called()


if __name__ == "__main__":
    unittest.main()
