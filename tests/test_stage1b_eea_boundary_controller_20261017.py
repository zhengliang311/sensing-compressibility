"""First memory-only contracts for the new EEA preparation/queue separation."""
import ast
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import prepare_submit_stage1b_eea_boundary_once_20261017 as controller


def facts(node, resource_ready=True):
    return dict(state="NEW_EEA_NODE_PREREQUISITES_OBSERVED_ONLY", node=node, uid=1004, gid=1008,
                source_visibility=True, input_visibility=True, output_unoccupied=True,
                input_sizes={"manifest_bytes": 30000, "fixed_example_npz_bytes": 200000},
                runtime_imports_repeated=False, values_header_repeated=False,
                values_or_completeness_read=False, scientific_execution=False,
                mem_available_kib=8388608, affinity_logical_cpu_count=8,
                resource_ready_at_capture=resource_ready)


def descriptor():
    return controller.prepared_descriptor([], [facts(node) for node in controller.NODES])


def test_new_embedded_scopes_parse_and_only_stat_inputs_without_old_header_or_runtime_readback():
    install = ast.parse(controller.INSTALL_SOURCE, feature_version=(3, 10))
    node = ast.parse(controller.NODE_SOURCE, feature_version=(3, 10))
    assert install and node
    imports = [alias.name for item in ast.walk(node) if isinstance(item, ast.Import) for alias in item.names]
    assert not {"numpy", "pandas", "zipfile", "struct", "ast"}.intersection(imports)
    assert "values.npy" not in controller.NODE_SOURCE and "archive.open" not in controller.NODE_SOURCE
    assert "np.load" not in controller.NODE_SOURCE and ".open(" not in controller.NODE_SOURCE


def test_saved_descriptor_and_cli_fix_six_nodes_one_cpu_four_gib_no_retry_or_sync():
    ready = [facts(node, node == "node003") for node in controller.NODES]
    saved = controller.prepared_descriptor([], ready)
    assert saved["resource_ready_nodes_at_preparation"] == ["node003"]
    assert saved["allowed_nodes"] == list(controller.NODES)
    args = controller.submission_argv(saved)
    assert args[args.index("--cpu") + 1] == "1"
    assert args[args.index("--ram-mb") + 1] == "4096"
    assert args[args.index("--max-auto-retry") + 1] == "0"
    assert [args[i + 1] for i, value in enumerate(args) if value == "--allowed-node"] == list(controller.NODES)
    assert "--protect-from-auto-eviction" in args and "--allow-cpu-training" in args
    assert "--result-dir" not in args and "--local-result-dir" not in args
    assert saved["result_directory_sync"] is False


def test_first_node_binding_failure_stops_later_requests_and_cannot_save_descriptor():
    inventory = [{"name": name, "bytes": 1} for name in controller.NAMES]
    labels, saved = [], []

    class Session:
        def __enter__(self): return self
        def __exit__(self, *args): pass

    def request(connection, label, *args, **kwargs):
        labels.append(label)
        if label == "installation_result":
            return dict(state="NEW_EEA_BOUNDARY_SOURCE_INSTALLED_ONLY", copied_byte_comparison=True,
                        installed=inventory)
        bad = facts("node001")
        bad.pop("values_or_completeness_read")
        return bad

    with patch.object(controller, "source_members", return_value=([], inventory)), \
            patch.object(controller, "exact_queue_matches", return_value=[]), \
            patch.object(controller, "save", side_effect=lambda label, value: saved.append(label)), \
            patch.object(controller, "KeyObservationSession", return_value=Session()), \
            patch.object(controller, "request", side_effect=request), \
            patch.object(controller.subprocess, "run", side_effect=AssertionError("preparation must not queue")):
        with pytest.raises(RuntimeError, match="stop all remote"):
            controller.prepare()
    assert labels == ["installation_result", "prepared_node001"]
    assert "prepared" not in saved


def test_sole_queue_consumption_precedes_cli_and_result_precedes_receipt_without_session():
    events = []

    def run(*args, **kwargs):
        assert kwargs["env"]["SCHEDULEURM_STATE_DIR"] == str(controller.QUEUE.parent)
        assert kwargs["env"]["SCHEDULEURM_NODES_FILE"] == str(controller.QUEUE.parent / "nodes.json")
        assert kwargs["env"]["SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS"] == "0"
        events.append("cli")
        return SimpleNamespace(returncode=0, stdout="submitted t7777\n", stderr="")

    with patch.object(controller, "read", return_value=descriptor()), \
            patch.object(controller, "exact_queue_matches", return_value=[]), \
            patch.object(controller, "save", side_effect=lambda label, value: events.append(label)), \
            patch.object(controller, "KeyObservationSession", side_effect=AssertionError("queue mode cannot open Session")), \
            patch.object(controller.subprocess, "run", side_effect=run):
        receipt = controller.submit_prepared()
    assert events == ["submission_intent", "cli", "submission_result", "receipt"]
    assert receipt["task_id"] == "t7777" and receipt["scientific_acceptance"] is False


def test_uncertain_cli_is_retained_once_without_receipt_or_replay():
    events = []
    with patch.object(controller, "read", return_value=descriptor()), \
            patch.object(controller, "exact_queue_matches", return_value=[]), \
            patch.object(controller, "save", side_effect=lambda label, value: events.append((label, value))), \
            patch.object(controller.subprocess, "run", side_effect=subprocess.TimeoutExpired("synthetic", 60, output=b"")) as run:
        with pytest.raises(RuntimeError, match="uncertain; never replay"):
            controller.submit_prepared()
    assert run.call_count == 1
    assert [label for label, _ in events] == ["submission_intent", "submission_result"]
    assert events[-1][1]["uncertain"] is True
