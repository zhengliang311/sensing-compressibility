"""NEW synthetic path-delta contracts; no remote files or scientific arrays."""

import pytest

from scripts.revision import prepare_stage1_v10k_postpilot_parent_file_binding_20261007 as preparation
from tests.test_prepare_stage1_v10k_postpilot_parent_file_binding_20261007 import inputs


RELEASE = "code_snapshots/stage1_v10k_postpilot_seq2_20261006/logs/stage1_v10k_post_pilot_sequence2_release_20261006_r1.json"


@pytest.mark.parametrize("sequence", [2, 4])
def test_new_path_uses_original_frozen_snapshot_without_promoting_candidate(sequence):
    assert preparation.worker.RELEASE == RELEASE
    candidate = preparation.build_binding(*inputs(sequence))
    assert candidate["files"]["release"]["path"] == preparation.worker.ROOT + "/" + RELEASE
    assert candidate["state"] == "PREPARATION_ONLY"
    assert candidate["reviewed"] is False
    assert candidate["scientific_execution_authorized"] is False


def test_old_unobserved_root_copy_is_not_a_supported_release_binding():
    args = inputs()
    args[3]["release"]["path"] = preparation.worker.ROOT + "/logs/stage1_v10k_post_pilot_sequence2_release_20261006_r1.json"
    with pytest.raises(ValueError, match="explicit observed path differs"):
        preparation.build_binding(*args)
