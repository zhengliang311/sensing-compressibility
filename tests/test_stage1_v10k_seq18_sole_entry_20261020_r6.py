"""First pure contracts for the new sibling18 admission/submission interface."""
import ast
import copy
import importlib.util
from pathlib import Path
import time
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "scripts/revision/prepare_submit_stage1_v10k_seq18_scheduleurm_once_20261020_r6.py"
spec = importlib.util.spec_from_file_location("seq18_new_sole_entry", FILE)
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


class NewSoleEntryContracts(unittest.TestCase):
    def test_node_unknown_excludes_only_that_candidate_and_retains_live_task(self):
        facts = dict(captured_at_epoch=time.time(), processes=[dict(pid=211, ppid=1, pgid=211)])
        unknown = dict(id="t_old", remote_pids=[], process_group=None,
            exit_status_path=None, exit_status_token=None)
        self.assertFalse(c.classify_node("node001", [unknown], facts)["eligible"])
        self.assertFalse(c.classify_node("node002", [unknown], facts)["eligible"])
        live = dict(unknown, id="t_live", remote_pids=[211], process_group=211,
            started_at=facts["captured_at_epoch"] - 10)
        decision = c.classify_node("node003", [live], facts)
        self.assertTrue(decision["eligible"])
        self.assertEqual(decision["live"], [dict(task_id="t_live", actual_live_pids=[211])])
        self.assertEqual(decision["exit_items"], [])
        self.assertTrue(c.classify_node("node004", [], facts)["eligible"])

    def test_original_exit_unknown_is_node_hold_but_token_corruption_stops(self):
        items = [dict(id="t_old", exit_status_path="/tmp/original.status", exit_status_token="token")]
        facts = dict(node="node002", uid=1004, gid=1008, queue_modified=False,
            scientific_execution=False, log_or_scientific_output_read=False,
            complete=False, state="NODE_UNKNOWN_ORIGINAL_EXIT_EXCLUDED",
            observed=[dict(task_id="t_old", terminal=False, reason="original_exit_absent")])
        self.assertFalse(c.exits_eligible("node002", items, facts))
        facts.update(complete=True, state="NODE_ORIGINAL_EXITS_TERMINAL",
            observed=[dict(task_id="t_old", terminal=True, original_exit="1\t100.0\ttoken\n",
                original_exit_code=1, original_exit_token_matches=True)])
        self.assertTrue(c.exits_eligible("node002", items, facts))
        facts["observed"][0]["original_exit"] = "0\t100.0\tother-token\n"
        with self.assertRaisesRegex(RuntimeError, "exit identity differs"):
            c.exits_eligible("node002", items, facts)

    def test_actual_static_binding_and_fixed_cli_resource_identity(self):
        config = c.validate_local_target()
        self.assertEqual(config["sequence"], 18)
        self.assertEqual(config["real_boundary"]["observed_lower_count"], 219)
        self.assertNotIn("run_id", config)
        run_id = c.RUN_PREFIX + "20261020T120000Z"
        prepared = dict(state="SEQ18_PREPARED_NOT_SUBMITTED", signature=c.SIGNATURE,
            prefix=c.PREFIX, interval=[.9625, .975], run_id=run_id,
            allowed_nodes=["node002", "node006"], command=c.phase_command(run_id),
            complete_account_nodes=list(c.NODES), account_reconciled_for_allowed_nodes=True,
            worker_reobserves_and_holds_resources=True, prepared_at_epoch=time.time())
        argv = c.submission_argv(prepared)
        self.assertEqual(argv[argv.index("--cpu") + 1], "12")
        self.assertEqual(argv[argv.index("--ram-mb") + 1], "65536")
        self.assertEqual(argv[argv.index("--max-auto-retry") + 1], "0")
        self.assertEqual([argv[i + 1] for i, value in enumerate(argv) if value == "--allowed-node"], prepared["allowed_nodes"])
        self.assertTrue(prepared["command"].endswith('--scheduler-task-id "$SCHEDULEURM_TASK_ID"'))
        wrong = copy.deepcopy(prepared); wrong["allowed_nodes"].append("node001")
        with self.assertRaises(RuntimeError):
            c.submission_argv(wrong)
        stale = dict(prepared, prepared_at_epoch=time.time() - 121)
        with self.assertRaises(RuntimeError):
            c.submission_argv(stale)

    def test_first_request_failure_is_retained_before_parse_and_no_install(self):
        saved = []
        class Session:
            selected_gateway = "GPU1"
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def login(self, *args, **kwargs):
                return types.SimpleNamespace(returncode=7, stdout="retained-small-output", stderr="retained-small-error")
            def node(self, *args, **kwargs):
                raise AssertionError("first failure must stop before candidate requests")
            @property
            def hpc(self):
                raise AssertionError("first failure must stop before installation")
        config = c.validate_local_target()
        with patch.object(c, "validate_local_target", return_value=config), patch.object(c, "require_unattempted"), \
                patch.object(c, "save", side_effect=lambda label, value: saved.append((label, value))), \
                patch.object(c.access, "KeyObservationSession", side_effect=lambda keys: Session()):
            with self.assertRaisesRegex(RuntimeError, "selected request incomplete"):
                c.prepare()
        self.assertEqual([label for label, value in saved], ["preparation_intent", "manifest", "preinstall_target"])
        self.assertEqual(saved[-1][1]["returncode"], 7)
        self.assertEqual(saved[-1][1]["stdout"], "retained-small-output")


if __name__ == "__main__":
    unittest.main()
