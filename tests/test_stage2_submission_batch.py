from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from scripts.revision.run_stage2_submission_18scale_batch import (
    EU_SCALES,
    US_SCALES,
    build_commands,
)


def args(tmp_path: Path, phase: str = "all") -> SimpleNamespace:
    return SimpleNamespace(
        phase=phase,
        python="python",
        device="cuda",
        k_frac=0.2,
        window=48,
        train_stride=24,
        eval_stride=48,
        batch_size=2,
        epochs=30,
        patience=10,
        out_dir=tmp_path / "out",
        train_graph_dir=tmp_path / "graphs",
        train_stage1_l5_summary=tmp_path / "best.csv",
        train_stage1_l5_all_configs=tmp_path / "all.csv",
        selection_checkpoint_dir=tmp_path / "selection",
        no_tqdm=False,
        force=False,
    )


def test_submission_matrix_is_18_scales_by_three_variants_by_five_seeds(tmp_path: Path) -> None:
    commands = build_commands(args(tmp_path))
    assert len(commands) == 54
    scales = {cmd[cmd.index("--scale-id") + 1] for cmd in commands}
    assert scales == set(US_SCALES + EU_SCALES)
    for cmd in commands:
        start = cmd.index("--seed") + 1
        stop = cmd.index("--k-frac")
        assert cmd[start:stop] == ["0", "1", "2", "3", "4"]
        assert cmd[cmd.index("--graph-prior-contract") + 1] == "train_only_v1"


def test_submission_matrix_excludes_superseded_epa_scale_ids(tmp_path: Path) -> None:
    text = " ".join(" ".join(cmd) for cmd in build_commands(args(tmp_path)))
    assert "epa_us_2024_N807" not in text
    assert "epa_ca_2024_N103" not in text
    assert "epa_us_multiyear_N689" not in text
