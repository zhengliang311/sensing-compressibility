"""New reference route only: no network, scheduler, real arrays or old suites."""
import json
from pathlib import Path
import sys
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import prepare_stage1_t4124_reference_20261017 as control
import stage1_t4124_reference_worker_20261017 as worker


def candidate():
    return dict(status='reference_completed', reference_only=True,
        scientific_acceptance_or_merge_performed=False, scale_id='tamu_voltage_N10000',
        subset='L1+L2+L3+L4', omega=10.0, interval=[.95625,.9625], tol=1e-9,
        max_relative_residual_allowed=1e-7, raw_true_relative_residual_max=3.426e-7,
        corrected_true_relative_residual_max=9e-9, eps_converged_reason=1,
        n_eigenpairs=114, diagnostics={'unchanged_boundary_exclusion_satisfied':True})


def small_record(value):
    path=Mock(spec=Path); path.is_file.return_value=True
    archive=Mock(spec=Path); archive.is_file.return_value=True
    archive.stat.return_value.st_size=4096; path.with_suffix.return_value=archive
    value=dict(value,reference_scalar_archive=str(archive),
        reference_scalar_archive_reference_only=True,reference_scalar_archive_has_corrected=True,
        reference_scalar_archive_fields=['raw_eigenvalues','raw_modal_energy',
            'raw_reported_relative_residual','raw_true_relative_residual',
            'raw_true_absolute_residual','raw_vector_norm','eigenvalues','modal_energy',
            'relative_residual','absolute_residual'])
    path.stat.return_value.st_size=512; path.read_text.return_value=json.dumps(value)
    return path


def test_raw_failure_remains_adverse_but_does_not_reject_corrected_reference():
    path=small_record(candidate())
    result=worker.validate_candidate(path)
    assert result['raw_true_relative_residual_max'] > 1e-7
    assert result['scientific_acceptance_or_merge_performed'] is False


def test_corrected_scalar_archive_cannot_be_discarded_after_long_solve():
    path=small_record(candidate()); path.with_suffix.return_value.is_file.return_value=False
    with pytest.raises(worker.v3.DirectRunError,match='scalar archive missing'):
        worker.validate_candidate(path)


@pytest.mark.parametrize('delta',[
    {'corrected_true_relative_residual_max': 2e-7},
    {'diagnostics': {'unchanged_boundary_exclusion_satisfied':False}},
])
def test_reference_cannot_bypass_residual_or_boundary_rules(delta):
    path=small_record(dict(candidate(),**delta))
    with pytest.raises(worker.v3.DirectRunError): worker.validate_candidate(path)


def test_preparation_manifest_binds_new_scope_without_opening_a_session():
    saved={}
    with patch.object(control,'save',side_effect=lambda key,value:saved.setdefault(key,value)), \
         patch.object(control,'session',side_effect=RuntimeError('MEMORY_ONLY_STOP_BEFORE_SESSION')):
        with pytest.raises(RuntimeError,match='MEMORY_ONLY_STOP'): control.prepare()
    manifest=saved['manifest']
    assert manifest['noncanonical'] is True
    assert manifest['prefix']==worker.PREFIX
    assert manifest['source_task']=='t4124' and manifest['source_diagnostic_task']=='t6241'
    assert len(manifest['files'])==7
    assert set(worker.ORIGINAL_FILES).issubset(manifest['files'])
    for key,value in worker.SETTINGS.items(): assert manifest[key]==value
    assert manifest['admission']['actual_target_admission']=='AT_WORKER_BEFORE_SCIENCE'


def test_submit_has_six_cpu_pool_zero_retry_no_sync_and_no_sbatch():
    saved={}
    reply=type('Reply',(),dict(returncode=0,stdout='submitted t999999',stderr=''))()
    with patch.object(control,'save',side_effect=lambda key,value:saved.setdefault(key,value)), \
         patch.object(control.subprocess,'run',return_value=reply) as run:
        result=control.submit('new_reference','fixed reference command','sensing/reference',12,65536,control.NODES)
    args=run.call_args.args[0]
    assert args[args.index('--max-auto-retry')+1]=='0'
    assert args[args.index('--cpu')+1]=='12'
    assert args[args.index('--ram-mb')+1]=='65536'
    assert args.count('--allowed-node')==6
    assert '--require-node' not in args and '--result-dir' not in args and 'sbatch' not in args
    assert result['scientific_acceptance'] is False
    assert saved['new_reference_intent']['state']=='SOLE_SUBMISSION_CONSUMED_BEFORE_CLI'
