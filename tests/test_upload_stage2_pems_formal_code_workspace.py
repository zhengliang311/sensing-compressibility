from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from scripts.revision import upload_stage2_pems_formal_code_workspace as uploader

EXPECTED_CODE_PATHS = {
    "scripts/revision/stage2_actionable_node_bandwidth.py",
    "scripts/revision/stage2_pems_l1_scientific_requirements_publisher.py",
    "scripts/revision/stage2_pems_l1_stage1_guided_service_publisher.py",
    "scripts/revision/stage2_pems_l1_validation_resample_file_worker.py",
    "scripts/revision/stage2_retention_service_validation.py",
    "scripts/revision/stage2_simbench_power_l0_boundary_adapter.py",
    "scripts/revision/stage2_simbench_power_l0_guidance_file_worker.py",
    "scripts/revision/stage2_simbench_power_l0_multilayer_graph.py",
    "scripts/revision/stage2_stage1_guided_complete_ranking.py",
    "scripts/revision/stage2_train_only_graph_signal_file_worker.py",
    "scripts/revision/stage2_train_only_graph_signal_validation.py",
    "scripts/revision/stage2_train_only_guidance_file_worker.py",
    "scripts/revision/stage2_train_only_multilayer_v2.py",
    "scripts/revision/stage2_train_only_sample_lmmse_file_worker.py",
    "scripts/revision/stage2_train_only_sample_lmmse_validation.py",
    "scripts/revision/stage2_train_only_transformer_file_worker.py",
    "scripts/revision/stage2_transformer_validation_contract.py",
    "scripts/revision/stage2_validation_curve_resample_bundle.py",
    "sensingcompress/__init__.py",
    "sensingcompress/nn/__init__.py",
    "sensingcompress/nn/causal_graph_temporal_transformer.py",
}


def test_inventory_is_the_exact_local_import_closure_and_completion_marker_is_last() -> None:
    items, inventory = uploader.build_inventory()
    assert {record["path"] for record in inventory["files"]} == EXPECTED_CODE_PATHS
    assert inventory["file_count"] == 21
    assert inventory["transformer_worker_included"] is True
    assert inventory["tests_included"] is False
    assert inventory["documentation_included"] is False
    assert inventory["data_included"] is False
    assert items[-1].relative_path == uploader.REMOTE_CODE_INVENTORY
    assert items[-1].role == "inventory"
    assert sum(item.byte_count for item in items[:-1]) == inventory["total_code_bytes"]


def test_plan_never_calls_remote_upload(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        uploader,
        "upload",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("remote upload called")),
    )
    assert uploader.main([]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["event"] == "stage2_pems_formal_code_upload_plan"
    assert plan["upload_requested"] is False
    assert plan["upload_object_count"] == plan["file_count"] + 1


def test_new_code_snapshot_prefix_changes_targets_without_changing_workspace() -> None:
    prefix = "code_snapshots/stage2_pems_formal_20260912_r2"
    _items, inventory = uploader.build_inventory(remote_code_prefix=prefix)
    assert inventory["remote_root"] == uploader.REMOTE_ROOT
    assert inventory["remote_code_prefix"] == prefix
    assert (
        uploader._remote_target(  # noqa: SLF001
            "scripts/revision/example.py", remote_code_prefix=prefix
        )
        == f"{uploader.REMOTE_ROOT}/{prefix}/scripts/revision/example.py"
    )


@pytest.mark.parametrize("value", ("/absolute", "../escape", "safe/../escape"))
def test_remote_code_snapshot_prefix_must_stay_inside_workspace(value: str) -> None:
    with pytest.raises(uploader.CodeUploadError, match="unsafe remote code prefix"):
        uploader.build_inventory(remote_code_prefix=value)


def test_existing_different_remote_code_is_never_replaced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    item = uploader.UploadItem(
        relative_path="scripts/revision/example.py",
        payload=b"print('new')\n",
        sha256=uploader.hashlib.sha256(b"print('new')\n").hexdigest(),
        role="entrypoint",
    )

    class ExistingSFTP:
        def stat(self, _path: str) -> SimpleNamespace:
            return SimpleNamespace(st_size=item.byte_count)

    monkeypatch.setattr(uploader, "_remote_sha256", lambda _client, _path: "0" * 64)
    with pytest.raises(uploader.CodeUploadError, match="existing remote code differs"):
        uploader._upload_one(ExistingSFTP(), object(), item)


def test_only_python_project_files_are_admitted() -> None:
    paths = uploader.dependency_closure(uploader.entrypoints())
    assert paths
    assert all(path.endswith(".py") for path in paths)
    assert not any(path.startswith(("tests/", "docs/", "data/")) for path in paths)
