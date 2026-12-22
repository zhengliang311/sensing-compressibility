"""Synthetic source manifests and file sizes; no node or stored data."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from scripts.revision import stage2_pems_first_statistics_admission_20261214_r1 as a
from scripts.revision import stage2_pems_first_statistics_worker_20261213_r1 as worker
from scripts.revision import stage2_pems_first_statistics_binding_20261213_r1 as binding


class Visibility(TestCase):
    def setUp(self):
        self.sizes = {}

        def manifest(base, names):
            for i, name in enumerate(names, 1):
                self.sizes[base/name] = i*100
            return [dict(relative_path=p, byte_count=self.sizes[base/p]) for p in names]

        self.old = manifest(a.ORIGINAL, a.ORIGINAL_MEMBERS)
        self.new = manifest(a.SNAPSHOT, worker.MEMBERS)
        self.shard = binding.OUTPUT/"shards/train_only_sample_lmmse__r0000_0054/shard.json"
        self.sizes.update({self.shard: 200000, self.shard.parent/"resource.json": 1010,
                           a.ORIGINAL/"ordinary_preparation.json": 15678})
        self.runtime = SimpleNamespace(dont_write_bytecode=True,
            executable=binding.validation.PAIRED_PYTHON, version=binding.validation.PAIRED_PYTHON_VERSION)

        def mock(obj, attr, **opts):
            p = patch.object(obj, attr, **opts)
            self.addCleanup(p.stop)
            return p.start()

        mock(a, "sys", new=self.runtime)
        mock(binding.validation, "np", new=SimpleNamespace(__version__=binding.validation.PAIRED_NUMPY_VERSION))
        mock(a.socket, "gethostname", return_value="node002.site")
        mock(a.os, "getuid", create=True, return_value=1004)
        mock(a.os, "getgid", create=True, return_value=1008)
        mock(a.os, "getenv", return_value="1")
        mock(a.os, "access", return_value=True)
        mock(a.Path, "cwd").return_value.resolve.return_value = a.ROOT
        self.exists = mock(a.Path, "exists", return_value=False)
        mock(a.Path, "is_dir", return_value=True)
        mock(a.Path, "open", side_effect=AssertionError("file body read"))
        self.stat = mock(a, "_size", side_effect=self.sizes.__getitem__)
        self.spec = mock(a.importlib.util, "spec_from_file_location", return_value=Mock())
        mock(a.importlib.util, "module_from_spec", return_value=worker)
        self.load = mock(worker, "load_binding", return_value=binding)

    def probe(self):
        return a.inspect_node("node002", self.old, self.new)

    def test_source_layout_and_only_three_saved_dependencies(self):
        result = self.probe()
        self.spec.assert_called_once_with(worker.NAME, a.SNAPSHOT/worker.MEMBERS[0])
        self.load.assert_called_once_with()
        self.assertEqual([result[k] for k in ("original_member_count", "check_member_count")], [11, 3])
        self.assertEqual({c.args[0] for c in self.stat.call_args_list}, set(self.sizes))
        self.assertEqual(result["stored_bytes"], {"shard.json": 200000, "resource.json": 1010,
                                                 "ordinary_preparation.json": 15678})
        self.assertFalse(any(result[k] for k in ("resource_admission", "scientific_acceptance",
                                                "remaining_59_released", "scientific_inputs_read")))

    def test_incomplete_original_or_mismatched_checker_before_import(self):
        with self.assertRaisesRegex(ValueError, "installation"):
            a.inspect_node("node002", self.old[:7]+self.old[8:], self.new)
        self.new[2]["byte_count"] += 1
        with self.assertRaisesRegex(ValueError, "installation"):
            self.probe()
        self.load.assert_not_called()

    def test_wrong_runtime_and_occupied_checker(self):
        self.exists.return_value = True
        with self.assertRaisesRegex(ValueError, "occupied"):
            self.probe()
        self.exists.return_value = False
        self.runtime.executable = "/other/bin/python"
        with self.assertRaisesRegex(ValueError, "paired runtime"):
            self.probe()

    def test_wrong_shard_path_and_bounds(self):
        with patch.object(binding.validation, "_shard_path", return_value=self.shard.parent/"other.json"):
            with self.assertRaisesRegex(ValueError, "statistics path"):
                self.probe()
        self.sizes[self.shard] = 8*1024**2+1
        with self.assertRaisesRegex(ValueError, "shard.json"):
            self.probe()
        self.sizes[self.shard] = 1234
        self.sizes[self.shard.parent/"resource.json"] = 0
        with self.assertRaisesRegex(ValueError, "resource.json"):
            self.probe()
