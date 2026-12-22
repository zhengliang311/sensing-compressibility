"""FIRST new existing-prefix metadata/native/real-source binding contracts."""
import io
import json
from pathlib import Path, PurePosixPath
import sys
from types import SimpleNamespace
import unittest

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import verify_tamu_existing_reader_native_20261028_r1 as worker
import prepare_submit_tamu_existing_reader_native_once_20261028_r1 as dispatch


class MemoryMetadata:
    def __init__(self, value): self.body = json.dumps(value)
    def open(self, *args, **kwargs): return io.StringIO(self.body)


class FirstExistingReaderContracts(unittest.TestCase):
    def test_actual_large_conda_filelist_shape_returns_only_four_identity_fields(self):
        expected = dict(name="scipy", version="1.17.1", build="py311hbe70eeb_1", subdir="linux-64")
        value = dict(expected, files=["lib/python3.11/site-packages/scipy/package/module.py"] * 30000)
        source = MemoryMetadata(value)
        self.assertGreater(len(source.body.encode()), 1048576)
        directory = SimpleNamespace(glob=lambda pattern: [source])
        result = worker.installed_records(directory, [expected])
        self.assertEqual(result, [expected])
        self.assertEqual(set(result[0]), set(worker.FIELDS))
        self.assertLess(len(json.dumps(result)), 256)

    def test_wrong_identity_still_rejected_and_native_uses_existing_isolated_python(self):
        expected = dict(name="pandas", version="3.0.2", build="py311h8032f78_0", subdir="linux-64")
        directory = SimpleNamespace(glob=lambda pattern: [MemoryMetadata(dict(expected, build="wrong"))])
        with self.assertRaisesRegex(RuntimeError, "closure differs"):
            worker.installed_records(directory, [expected])
        calls = []
        reply = dict(versions=worker.VERSIONS, native_imports_performed=True, scientific_cache_read=False, scientific_execution=False)
        def runner(command, **kwargs):
            calls.append((command, kwargs))
            return SimpleNamespace(returncode=0, stderr=b"", stdout=json.dumps(reply).encode())
        self.assertEqual(worker.native_imports(worker.PREFIX, worker.VERSIONS, runner=runner), reply)
        self.assertEqual(calls[0][0][:4], [str(worker.PREFIX / "bin/python"), "-I", "-B", "-c"])
        self.assertEqual(calls[0][1], dict(stdin=worker.subprocess.DEVNULL, capture_output=True, check=False, timeout=120))
        self.assertNotIn("pickle", worker.NATIVE)

    def test_real_local_worker_and_remote_name_match_new_software_only_cli(self):
        self.assertEqual(Path(worker.__file__).name, worker.WORKER_NAME)
        self.assertTrue((LOCAL / "scripts/revision" / worker.WORKER_NAME).is_file())
        self.assertEqual(PurePosixPath(dispatch.SOURCE).name, worker.WORKER_NAME)
        config = dispatch.definition()
        self.assertEqual(len(config["packages"]), 39)
        task = dispatch.description()
        self.assertEqual((task["cpu"], task["ram_mib"], task["allowed_nodes"], task["result_sync"]), (1, 4096, ["node002"], False))
        self.assertIn(dispatch.SOURCE, task["command"])
        self.assertEqual(task["argv"][task["argv"].index("--max-auto-retry") + 1], "0")
        self.assertNotEqual(task["signature"], dispatch.shared.old.SIGNATURE)
        for text in ("micromamba", "--offline", "--file", "--download"):
            self.assertNotIn(text, task["command"])


if __name__ == "__main__": unittest.main()
