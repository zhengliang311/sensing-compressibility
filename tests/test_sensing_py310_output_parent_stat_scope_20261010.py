"""New fixed directory-metadata scope only; no old software tests or remote I/O."""
import ast
import json
from pathlib import Path
import stat
from types import SimpleNamespace
import pytest

SCOPE = Path(__file__).resolve().parents[1] / 'logs/sensing_py310_output_parent_stat_scope_20261010_r1.json'

def new_observer():
    source = json.loads(SCOPE.read_text(encoding='utf-8'))['remote_source']
    tree = ast.parse(source)
    function = next(node for node in tree.body if isinstance(node, ast.FunctionDef))
    namespace = {'stat': stat}
    exec(compile(ast.Module(body=[function], type_ignores=[]), '<new-scope>', 'exec'), namespace)
    return namespace['observe_parent'], tree

def test_directory_metadata_only():
    observer, _ = new_observer()
    seen = []
    def metadata():
        seen.append('stat')
        return SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=1004, st_gid=1008)
    assert observer(SimpleNamespace(stat=metadata), 1004, 1008) == {'exists': True, 'is_directory': True, 'mode': 0o755, 'owner_uid': 1004, 'owner_gid': 1008}
    assert seen == ['stat']

def test_missing_parent_is_complete_metadata_not_creation():
    observer, _ = new_observer()
    def absent():
        raise FileNotFoundError
    assert observer(SimpleNamespace(stat=absent), 1004, 1008) == {'exists': False, 'is_directory': False}

def test_account_guard_precedes_stat():
    observer, _ = new_observer()
    def forbidden():
        raise AssertionError('stat before account guard')
    with pytest.raises(RuntimeError, match='account identity'):
        observer(SimpleNamespace(stat=forbidden), 0, 0)

def test_fixed_supported_scope_no_file_or_runtime_load():
    _, tree = new_observer()
    parent = next(node.value.value for node in tree.body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'PARENT' for t in node.targets))
    assert parent == '/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/software_runs/stage1_v10k_parent_runtime_identity'
    imports = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    assert imports == {'datetime', 'json', 'os', 'pathlib', 'stat', 'socket'}
    assert not any(isinstance(node, ast.Call) and ((isinstance(node.func, ast.Name) and node.func.id in {'open', 'exec', 'eval'}) or (isinstance(node.func, ast.Attribute) and node.func.attr in {'read_bytes', 'read_text', 'mkdir', 'unlink', 'write_text', 'write_bytes'})) for node in ast.walk(tree))
