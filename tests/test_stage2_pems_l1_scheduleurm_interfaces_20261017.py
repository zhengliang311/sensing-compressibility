"""First contracts for fixed dispatcher descriptions and original-exit metadata."""
import builtins
from contextlib import redirect_stdout
import io
import json
from types import SimpleNamespace

import pytest

from scripts.revision import stage2_pems_l1_scheduleurm_interfaces_20261017 as interfaces
from scripts.revision import stage2_pems_l1_user_validation_files_20261017 as validation


def context():
    order = dict(attempt_id="synthetic_ordinary", candidate_shard_count=1,
                 remote_root=validation.ROOT, snapshot_relative="code_snapshots/synthetic_prepared",
                 actual_execution_authorized=False)
    receipts, tasks, observed = [], [], []
    for index, coordinate in enumerate(interfaces.shard_coordinates(order), 1):
        decoder, start, stop = coordinate
        signature = interfaces.shard_signature(order, coordinate)
        task_id = f"t{index}"
        receipts.append(dict(decoder_id=decoder, start=start, stop=stop, signature=signature, scheduler_task_id=task_id))
        tasks.append(dict(id=task_id, signature=signature, node="node005", status="running",
                          exit_status_path=f"/tmp/synthetic_{task_id}.exit", exit_status_token=f"private_{task_id}"))
        observed.append(dict(task_id=task_id, node="node005", uid=1004, gid=1008,
                             original_exit_code=0, original_exit_identity_matches=True, original_finished_epoch=1.0))
    return order, receipts, tasks, observed


def test_default_dispatch_does_not_invent_a_resource_budget():
    order, _receipts, _tasks, _observed = context()
    assert interfaces.dispatch_descriptions(order)["state"] == "DISPATCH_RESOURCES_NOT_REVIEWED_NO_ARGV"
    proposal = interfaces.dispatch_descriptions(order, resource_proposal=dict(cpu_cores=4, ram_mib=8192))
    first = proposal["shards"][0]
    assert first["actual_submission_performed"] is False
    assert "OMP_NUM_THREADS=4" in first["command"]
    assert first["cli_argv"][first["cli_argv"].index("--ram-mb") + 1] == "8192"


def test_original_exit_zero_is_authoritative_without_faking_queue_done():
    order, receipts, tasks, observed = context()
    requests = interfaces.prepare_original_exit_queries(order, receipts, tasks)
    assert requests["node005"][0]["exit_status_token"] == "private_t1"
    result = interfaces.completion_records_from_observations(order, receipts, tasks, observed)
    assert all(record["scheduler_status"] == "running" for record in result["records"])
    assert result["local_queue_status_promoted"] is False
    assert "private_t1" not in json.dumps(result)
    validation.validate_completion_records(result["records"], interfaces.shard_coordinates(order))


def test_failed_original_exit_or_wrong_task_cannot_enable_merge():
    order, receipts, tasks, observed = context()
    with pytest.raises(validation.UserValidationError):
        interfaces.completion_records_from_observations(order, receipts, tasks,
            [{**observed[0], "original_exit_code": 1}, *observed[1:]])
    with pytest.raises(validation.UserValidationError):
        interfaces.completion_records_from_observations(order, receipts, tasks,
            [{**observed[0], "task_id": "t999"}, *observed[1:]])


def test_embedded_original_exit_uses_actual_three_tab_format_and_hides_token():
    raw = "0\t1792204257\tprivate_token\n"
    fake_file = SimpleNamespace(is_file=lambda: True, stat=lambda: SimpleNamespace(st_size=len(raw)), read_text=lambda: raw)
    replacements = {
        "os": SimpleNamespace(getuid=lambda: 1004, getgid=lambda: 1008),
        "socket": SimpleNamespace(gethostname=lambda: "node005"),
        "pathlib": SimpleNamespace(Path=lambda _path: fake_file),
        "sys": SimpleNamespace(argv=["source", "node005", json.dumps([
            dict(task_id="t1", exit_status_path="/tmp/synthetic.exit", exit_status_token="private_token")])]),
    }
    def local_import(name, *args, **kwargs):
        return replacements[name] if name in replacements else builtins.__import__(name, *args, **kwargs)
    namespace = {"__builtins__": {**vars(builtins), "__import__": local_import}}
    output = io.StringIO()
    with redirect_stdout(output):
        exec(compile(interfaces.ORIGINAL_EXIT_METADATA_SOURCE, "<new-original-exit-contract>", "exec"), namespace)
    result = json.loads(output.getvalue())
    assert result["records"][0]["original_exit_code"] == 0
    assert result["records"][0]["original_exit_identity_matches"] is True
    assert "private_token" not in output.getvalue()
