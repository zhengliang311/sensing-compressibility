import ast
import importlib.util
import io
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
PATH=ROOT/'scripts/revision/observe_stage1b_expanded_real_sources_once_20261020_r7.py'
spec=importlib.util.spec_from_file_location('new_expanded_sources',PATH)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class NewExpandedSourceScopeTests(unittest.TestCase):
    def test_header_only_and_absent_file(self):
        scope={'__name__':'new_metadata_test'};exec(compile(module.SOURCE,'<new-metadata>','exec'),scope)
        body=b'physical_id,latitude,longitude\n\xffunread_values'
        path=mock.Mock();path.is_file.return_value=True
        path.stat.return_value=SimpleNamespace(st_size=len(body));path.open.return_value=io.BytesIO(body)
        self.assertEqual(scope['file_record'](path,True)['columns'],['physical_id','latitude','longitude'])
        path.is_file.return_value=False
        self.assertFalse(scope['file_record'](path)['present'])

    def test_fixed_nonrecursive_listing_and_python310_syntax(self):
        ast.parse(PATH.read_text(encoding='utf-8'),feature_version=(3,10))
        ast.parse(module.SOURCE,feature_version=(3,10))
        scope={'__name__':'new_metadata_test'};exec(compile(module.SOURCE,'<new-metadata>','exec'),scope)
        path=mock.Mock();path.is_dir.return_value=True
        entries=[SimpleNamespace(name='one.npz',is_file=lambda:True),
                 SimpleNamespace(name='two.txt',is_file=lambda:True),
                 SimpleNamespace(name='nested',is_file=lambda:False)]
        with mock.patch.object(scope['os'],'scandir') as scan:
            scan.return_value.__enter__.return_value=iter(entries)
            result=scope['directory_record'](path,'.npz')
            self.assertEqual(result['matching_files'],1)
            self.assertEqual(result['example_names'],['one.npz'])
            scan.assert_called_once_with(path)


if __name__=='__main__':unittest.main()
