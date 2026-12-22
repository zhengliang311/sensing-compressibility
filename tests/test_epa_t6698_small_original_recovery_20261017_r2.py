"""Only new bounded SSH-copy decode behavior, without a Session or old science."""
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import base64
import pytest

SPEC = spec_from_file_location('epa_new_recovery', Path(__file__).resolve().parents[1] /
    'scripts/revision/recover_stage1b_epa_t6698_small_originals_20261017_r2.py')
recovery = module_from_spec(SPEC)
SPEC.loader.exec_module(recovery)


def sample():
    raw = b'{"original": true}\n'
    records = [dict(relative='complete.json', bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())]
    observed = dict(task_id='t6698', node='node005', uid=1004, gid=1008, arrays_read=False,
                    files=[dict(relative='complete.json', data_base64=base64.b64encode(raw).decode())])
    return raw, records, observed


def test_exact_original_bytes_pass():
    raw, records, observed = sample()
    assert recovery.decode_originals(observed, records) == [raw]


def test_changed_original_is_not_installed():
    _, records, observed = sample()
    observed['files'][0]['data_base64'] = base64.b64encode(b'{"original":false}\n').decode()
    with pytest.raises(RuntimeError, match='bytes differ'):
        recovery.decode_originals(observed, records)


def test_duplicate_or_wrong_file_scope_stops():
    _, records, observed = sample()
    observed['files'] *= 2
    with pytest.raises(RuntimeError, match='coverage differs'):
        recovery.decode_originals(observed, records)
