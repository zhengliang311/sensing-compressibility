"""Only new WebTRIS rank/argv and one-worker visibility contracts."""
import ast
import json
from pathlib import Path
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import prepare_submit_stage1b_webtris_fixed_basis_held_once_20261018 as control


def test_two_fixed_webtris_ranks_are_explicit_in_one_cpu_four_gib_argv():
    assert control.FIXED_K == {"train2w_hold2w": 73, "train4w_hold2w": 109}
    for view, rank in control.FIXED_K.items():
        task = control.prepare_task(view, control.NODES)
        command = shlex.split(task["command"])
        assert command[-5:] == ["--view", view, "--fixed-k", str(rank), "--write"]
        assert task["fixed_K"] == rank
        assert (task["cpu_cores"], task["ram_mib"], task["max_auto_retry"], task["result_sync"]) == (1, 4096, 0, False)
        assert control.SNAPSHOT + ":" + control.SHARED_SCORING in task["command"]
        argv = task["argv"]
        assert [argv[i + 1] for i, value in enumerate(argv) if value == "--allowed-node"] == list(control.NODES)
        assert "--protect-from-auto-eviction" in argv and "--skip-launch-staging" in argv
        assert "--require-node" not in argv and "--result-dir" not in argv and "--local-result-dir" not in argv


def test_new_source_batch_is_only_webtris_worker_and_metadata_source_never_imports_or_loads_old_arrays():
    wire, inventory = control.source_batch()
    member = json.loads(wire)
    assert member["path"] == inventory["path"] == "run_stage1b_webtris_fixed_basis_held_operational_20261018.py"
    assert member["bytes"] == inventory["bytes"] and len(wire) < 65536
    ast.parse(Path(control.__file__).read_text(encoding="utf-8"), feature_version=(3, 10))
    ast.parse(control.INSTALL_SOURCE, feature_version=(3, 10))
    tree = ast.parse(control.NODE_SOURCE, feature_version=(3, 10))
    imports = {alias.name for item in ast.walk(tree) if isinstance(item, ast.Import) for alias in item.names}
    assert imports == {"json", "os", "pathlib", "socket", "sys"}
    assert "np.load" not in control.NODE_SOURCE and "numpy" not in control.NODE_SOURCE
    assert "held_training_model_input_centered_log1p.npy" in control.NODE_SOURCE
    assert "analysis_center_model_input.npy" in control.NODE_SOURCE
    assert "held_training_model_input_z.npy" not in control.NODE_SOURCE
    assert "analysis_center_z.npy" not in control.NODE_SOURCE
