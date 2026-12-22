"""New exact software-directory creation only; in-memory fake paths."""
import ast
import json
from pathlib import Path
import pytest

SCOPE = Path(__file__).resolve().parents[1] / 'logs/sensing_py310_output_parent_directory_preparation_scope_20261010_r1.json'

def new_preparer():
    source = json.loads(SCOPE.read_text(encoding='utf-8'))['remote_source']
    tree = ast.parse(source)
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef))
    namespace = {}
    exec(compile(ast.Module(body=[function], type_ignores=[]), '<new-directory-scope>', 'exec'), namespace)
    return namespace['prepare_directories'], tree

class FakePath:
    def __init__(self, path, existing, denied=None):
        self.path, self.existing, self.denied = path, existing, denied
    def __truediv__(self, name):
        return FakePath(self.path + '/' + name, self.existing, self.denied)
    def __str__(self):
        return self.path
    def exists(self):
        return self.path in self.existing
    def is_dir(self):
        return self.existing.get(self.path) == 'directory'
    def mkdir(self):
        if self.path in self.existing:
            raise FileExistsError(self.path)
        if self.path == self.denied:
            raise PermissionError(self.path)
        self.existing[self.path] = 'directory'

def test_create_only_two_directories_below_existing_root():
    prepare, tree = new_preparer()
    existing, created = {'root': 'directory'}, []
    prepare(FakePath('root', existing), created)
    assert created == ['root/software_runs', 'root/software_runs/stage1_v10k_parent_runtime_identity']
    assert set(existing) == {'root', *created}
    assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in {'chmod', 'unlink', 'write_bytes', 'write_text', 'read_bytes', 'read_text'} for n in ast.walk(tree))

def test_existing_target_never_overwritten():
    prepare, _ = new_preparer()
    existing = {'root': 'directory', 'root/software_runs': 'directory', 'root/software_runs/stage1_v10k_parent_runtime_identity': 'directory'}
    before, created = dict(existing), []
    with pytest.raises(FileExistsError):
        prepare(FakePath('root', existing), created)
    assert existing == before and created == []

def test_permission_failure_retains_partial_creation_no_cleanup():
    prepare, _ = new_preparer()
    existing, created = {'root': 'directory'}, []
    with pytest.raises(PermissionError):
        prepare(FakePath('root', existing, 'root/software_runs/stage1_v10k_parent_runtime_identity'), created)
    assert created == ['root/software_runs'] and existing['root/software_runs'] == 'directory'
