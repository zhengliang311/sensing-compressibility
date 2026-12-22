"""New WebTRIS target bindings; no remote preparation or queue execution."""
import ast
from pathlib import Path
import shlex
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import prepare_submit_stage1b_webtris_boundary_once_20261017 as controller


def facts(node):
    return dict(state="NEW_WEBTRIS_NODE_PREREQUISITES_OBSERVED_ONLY", node=node, uid=1004, gid=1008,
                source_visibility=True, input_visibility=True, output_unoccupied=True,
                input_sizes={"source_complete_bytes": 600, "source_file_manifest_bytes": 180000,
                             "site_metadata_bytes": 3194412, "example_csv_gz_bytes": 10000},
                runtime_imports_repeated=False, raw_metadata_readback_repeated=False,
                transfer_byteverification_repeated=False, report_volume_values_read=False,
                scientific_execution=False, mem_available_kib=8388608, affinity_logical_cpu_count=8,
                resource_ready_at_capture=True)


def descriptor():
    return controller.prepared_descriptor([], [facts(node) for node in controller.NODES])


def test_exact_three_sources_new_pythonpath_and_six_node_stat_only_scope():
    assert controller.NAMES == ("stage1b_epa_calendar_boundary_core_20261017.py",
        "stage1b_webtris_training_boundary_adapter_20261017.py", "run_stage1b_webtris_training_boundary_20261017.py")
    args = shlex.split(controller.worker_command())
    assert "PYTHONPATH=" + controller.SNAPSHOT in args and controller.SNAPSHOT + "/" + controller.NAMES[-1] in args
    tree = ast.parse(controller.NODE_SOURCE, feature_version=(3, 10))
    imports = [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names]
    assert not {"numpy", "pandas", "gzip", "hashlib", "csv"}.intersection(imports)
    assert ".open(" not in controller.NODE_SOURCE and ".read_bytes(" not in controller.NODE_SOURCE
    saved = descriptor()
    cli = controller.submission_argv(saved)
    assert [cli[i + 1] for i, item in enumerate(cli) if item == "--allowed-node"] == list(controller.NODES)
    assert cli[cli.index("--cpu") + 1] == "1" and cli[cli.index("--ram-mb") + 1] == "4096"
    assert cli[cli.index("--max-auto-retry") + 1] == "0" and "--protect-from-auto-eviction" in cli
    assert saved["result_directory_sync"] is False and "--result-dir" not in cli


def test_missing_first_node_report_scope_stops_preparation_before_later_nodes_or_cli():
    inventory = [{"name": name, "bytes": 1} for name in controller.NAMES]
    requests, saves = [], []

    class Session:
        def __enter__(self): return self
        def __exit__(self, *args): pass

    def request(connection, label, *args, **kwargs):
        requests.append(label)
        if label == "installation_result":
            return dict(state="NEW_WEBTRIS_BOUNDARY_SOURCE_INSTALLED_ONLY", copied_byte_comparison=True, installed=inventory)
        result = facts("node001")
        result.pop("report_volume_values_read")
        return result

    with patch.object(controller, "source_members", return_value=([], inventory)), \
            patch.object(controller, "exact_queue_matches", return_value=[]), \
            patch.object(controller, "save", side_effect=lambda label, value: saves.append(label)), \
            patch.object(controller, "KeyObservationSession", return_value=Session()), \
            patch.object(controller, "request", side_effect=request), \
            patch.object(controller.subprocess, "run", side_effect=AssertionError("preparation must not queue")):
        with pytest.raises(RuntimeError, match="stop all remote action"):
            controller.prepare()
    assert requests == ["installation_result", "prepared_node001"] and "prepared" not in saves


def test_new_webtris_sole_cli_uses_fixed_state_nodes_and_no_session_with_ordered_retention():
    events = []

    def run(argv, **kwargs):
        assert kwargs["env"]["SCHEDULEURM_STATE_DIR"] == str(controller.QUEUE.parent)
        assert kwargs["env"]["SCHEDULEURM_NODES_FILE"] == str(controller.QUEUE.parent / "nodes.json")
        assert kwargs["env"]["SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS"] == "0"
        assert argv[argv.index("--signature") + 1] == "sensing-compressibility/webtris-m25-training-boundary-20261017-r1"
        events.append("cli")
        return SimpleNamespace(returncode=0, stdout="submitted t8888\n", stderr="")

    with patch.object(controller, "read", return_value=descriptor()), \
            patch.object(controller, "exact_queue_matches", return_value=[]), \
            patch.object(controller, "save", side_effect=lambda label, value: events.append(label)), \
            patch.object(controller, "KeyObservationSession", side_effect=AssertionError("queue mode cannot open Session")), \
            patch.object(controller.subprocess, "run", side_effect=run):
        receipt = controller.submit_prepared()
    assert events == ["submission_intent", "cli", "submission_result", "receipt"]
    assert receipt["task_id"] == "t8888" and receipt["scientific_acceptance"] is False
