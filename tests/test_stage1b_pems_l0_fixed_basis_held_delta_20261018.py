"""First new PeMS held-domain and sole-dispatch contracts; no old math suite."""
import ast
from pathlib import Path
import shlex
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import run_stage1b_pems_l0_fixed_basis_held_20261018 as worker
import prepare_submit_stage1b_pems_l0_fixed_basis_held_once_20261018 as dispatch
import readback_stage1b_pems_l0_fixed_basis_held_once_20261018 as readback


def test_new_raw_flow_mask_uses_saved_logmedian_center_and_fixed33_not_z_or_held_center():
    target = np.full((4, 40), 3., dtype=np.float64)
    mask = np.ones(target.shape, dtype=np.bool_)
    mask[1:3, 0] = False
    target[~mask] = np.nan
    median = np.arange(40, dtype=np.float64) + .5
    center = np.arange(40, dtype=np.float64) - 3.
    basis = np.eye(40)
    scoring = SimpleNamespace(__file__=str(dispatch.LOCAL / 'scripts/revision/stage1b_epa_fixed_basis_held_operational_20261017.py'),
                             score_fixed_subspace=Mock(return_value={}))
    report = worker.score_inputs(target, mask, median, basis, center, scoring, np)
    received, got_basis, got_center, got_mask = scoring.score_fixed_subspace.call_args.args
    expected = np.full(target.shape, np.log(4.))
    expected[1:3, 0] = median[0]
    np.testing.assert_array_equal(received, expected)
    assert got_basis is basis and got_center is center and got_mask is mask
    assert scoring.score_fixed_subspace.call_args.kwargs == dict(rank=33)
    assert not np.allclose(got_center, received.mean(axis=0))
    assert report['energy_signal'] == worker.ENERGY_SIGNAL
    assert report['centering'] == 'subtract_existing_fitted_analysis_center_log1p_only'
    assert report['normalization'] == 'none_scale_ones'
    assert report['boundary_z_used'] is False and report['cohort_refiltered_on_held'] is False
    assert not any('input_z' in name or name.startswith('train_') for name in worker.HELD_INPUTS)


def test_new_one_worker_stdin_batch_sole_argv_resources_and_all_new_AST():
    for module in (worker, dispatch, readback):
        ast.parse(Path(module.__file__).read_text(encoding='utf-8'), feature_version=(3, 10))
    for source in (dispatch.INSTALL_SOURCE, dispatch.NODE_SOURCE, readback.SOURCE):
        ast.parse(source, feature_version=(3, 10))
    wire, inventory = dispatch.source_batch()
    assert inventory['path'] == Path(worker.__file__).name and 0 < len(wire) <= 65536
    task = dispatch.prepare_task(('node001', 'node003'))
    assert shlex.split(task['command'])[-3:] == ['--fixed-k', '33', '--write']
    argv = task['argv']
    assert argv[argv.index('--cpu') + 1] == '1' and argv[argv.index('--ram-mb') + 1] == '4096'
    assert argv[argv.index('--max-auto-retry') + 1] == '0'
    assert [argv[i + 1] for i, value in enumerate(argv) if value == '--allowed-node'] == ['node001', 'node003']
    assert '--result-dir' not in argv and '--require-node' not in argv
    assert task['result_sync'] is False and task['fixed_K'] == 33 and task['physical_nodes'] == 320
    assert 'np.load' not in dispatch.NODE_SOURCE and 'numpy' not in dispatch.NODE_SOURCE
