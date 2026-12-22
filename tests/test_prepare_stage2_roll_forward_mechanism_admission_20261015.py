"""First checks for the newly authorized target-local r2 resource policy."""

from __future__ import annotations

import pytest

from scripts.revision import prepare_stage2_roll_forward_mechanism_admission_20261015 as prep
from scripts.revision import (
    prepare_stage2_roll_forward_mechanism_direct_context_20261015 as install,
)


def case():
    account = dict(
        hostname="zndx",
        uid=1004,
        gid=1008,
        captured_at_epoch=1000,
        queue=[],
        occupied=[],
        observation_complete=True,
        scope_nodes=["node004", "node006"],
    )
    nodes = {
        node: dict(
            node=node,
            uid=1004,
            gid=1008,
            captured_at_epoch=1000,
            processes=[],
            topology=[[0, 0, 0], [96, 0, 0], [2, 0, 2], [98, 0, 2]],
            mem_available_kib=16 * 1024**2,
            load_1m=15,
            mechanism_cpu_pairs=[
                dict(logical_cpus=pair, lock_available=True) for pair in ([0, 96], [2, 98])
            ],
        )
        for node in prep.NODES
    }
    scheduler = dict(captured_at_epoch=1000, allocations=[])
    return account, nodes, scheduler


def test_r2_only_targets_two_cpu_nodes_and_preserves_installed_r1_science():
    account, nodes, scheduler = case()
    result = prep.target_node_admission(account, nodes, scheduler, scheduler, now=1010)
    assert prep.NODES == ("node004", "node006")
    assert "node007" not in prep.NODE_SOURCE and "node007" not in prep.ACCOUNT_SOURCE
    assert str(install.SNAPSHOT).endswith("direct_context_20261015_r2")
    assert str(install.SCIENTIFIC_SNAPSHOT).endswith("mechanism_20261015_r1")
    assert install.INTENT.name.endswith("r2.intent.json") and prep.INTENT.name.endswith(
        "r2.intent.json"
    )
    for admission in result.values():
        assert admission["schema"].endswith("_v2")
        assert "account_external_logical_cpu_upper_bound" not in admission
        assert admission["observed_load_1m"] == 15


def test_existing_same_node_compute_is_reconciled_and_a_disjoint_core_is_selected():
    account, nodes, scheduler = case()
    nodes["node004"]["processes"] = [
        dict(pid=10, ppid=1, pgid=10, comm="bash", logical_cpus=[0, 96, 2, 98]),
        dict(pid=11, ppid=10, pgid=10, comm="python", logical_cpus=[0, 96]),
    ]
    scheduler["allocations"] = [
        dict(
            id="t9999",
            node="node004",
            remote_pids=[10],
            process_group=10,
            cpu_cores=1,
            started_at=900,
        )
    ]
    result = prep.target_node_admission(account, nodes, scheduler, scheduler, now=1010)
    assert result["pems"]["logical_cpu_pair"] == [2, 98]
    assert result["pems"]["occupied_logical_cpus"] == [0, 96]


@pytest.mark.parametrize("failure", ["overlap", "legacy", "topology", "changed_claim"])
def test_actual_target_conflicts_still_hold_under_new_policy(failure):
    account, nodes, scheduler = case()
    after = dict(captured_at_epoch=1000, allocations=[])
    if failure == "overlap":
        nodes["node004"]["processes"] = [
            dict(pid=11, ppid=1, comm="python", logical_cpus=[0, 96, 2, 98])
        ]
    elif failure == "legacy":
        account["queue"] = [dict(user="other_user", state="RUNNING", nodes="node004")]
    elif failure == "topology":
        nodes["node004"]["topology"][1][2] = 1
    else:
        after["allocations"] = [dict(id="t9999", node="node004", started_at=1001)]
    with pytest.raises(RuntimeError):
        prep.target_node_admission(account, nodes, scheduler, after, now=1010)


def test_new_fixed_remote_sources_compile_without_calling_them():
    compile(prep.NODE_SOURCE, "r2_target_node_metadata", "exec")
    compile(prep.ACCOUNT_SOURCE, "r2_target_legacy_metadata", "exec")
