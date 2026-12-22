"""First independent-reader transfer/installation contracts; RAM only."""
import ast
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import prepare_submit_tamu_py311_reader_offline_once_20261025_r1 as entry


class FirstReaderInstallationDelta(unittest.TestCase):
    def test_actual39_manifest_new_explicit_environment_and_single_node_task(self):
        manifest = entry.bound_manifest()
        packages = entry.worker.checked_manifest(manifest)
        self.assertEqual((len(packages), sum(row["bytes"] for row in packages)), (39, 103981526))
        text = entry.worker.explicit_text(packages)
        self.assertTrue(text.startswith("@EXPLICIT\nfile:///home/zhengliang01/"))
        self.assertEqual(text.count("file://"), 39)
        self.assertNotIn("https://", text)
        self.assertEqual(entry.worker.install_argv(), [entry.worker.INSTALLER, "--no-rc", "--root-prefix", entry.TOOL + "/root",
            "create", "--yes", "--offline", "--copy", "--prefix", entry.TOOL + "/reader_prefix", "--platform", "linux-64", "--file", entry.TOOL + "/local_explicit.txt"])
        env = entry.worker.install_environment(dict(PYTHONPATH="old", CONDA_PREFIX="old", CONDA_OVERRIDE_GLIBC="2.39", KEEP="yes"))
        self.assertNotIn("PYTHONPATH", env); self.assertNotIn("CONDA_PREFIX", env); self.assertNotIn("CONDA_OVERRIDE_GLIBC", env)
        self.assertEqual(env["CONDA_PKGS_DIRS"], entry.TOOL + "/pkgs")
        self.assertEqual(env["MAMBA_ROOT_PREFIX"], entry.TOOL + "/root")
        self.assertEqual(env["KEEP"], "yes")
        item = entry.description("node002")
        self.assertEqual((item["allowed_nodes"], item["cpu"], item["ram_mib"], item["result_sync"]), (["node002"], 1, 4096, False))
        self.assertIn("--max-auto-retry", item["argv"])
        bad = deepcopy(manifest); bad["packages"][0]["archive"] = "/old/stage2/archive.conda"
        with self.assertRaises(RuntimeError): entry.worker.checked_manifest(bad)

    def test_bounded_wx_relay_first_failure_preserves_partial_without_later_stat(self):
        packages = [dict(name="first", server_path="/gpu2/first", archive="/hpc/first", bytes=1048593),
            dict(name="second", server_path="/gpu2/second", archive="/hpc/second", bytes=19)]
        files = {row["server_path"]: b"x" * row["bytes"] for row in packages}; written = {}; calls = []; reads = []; saved = []
        fail = {"short": False}
        class Input(io.BytesIO):
            def read(self, size): reads.append(size); return super().read(size)
        class Output:
            def __init__(self, name): self.name = name; written[name] = bytearray()
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def write(self, value): written[self.name].extend(value)
            def flush(self): pass
        class SFTP:
            def __init__(self, source): self.source = source
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def get_channel(self): return SimpleNamespace(settimeout=lambda value: None)
            def stat(self, name):
                calls.append(("source_stat" if self.source else "destination_stat", name))
                return SimpleNamespace(st_size=len(files[name] if self.source else written[name]))
            def open(self, name, mode):
                calls.append(("open", name, mode))
                if self.source:
                    value = files[name]
                    return Input(value[:-1] if fail["short"] else value)
                return Output(name)
        session = SimpleNamespace(gateway=SimpleNamespace(open_sftp=lambda: SFTP(True)), hpc=SimpleNamespace(open_sftp=lambda: SFTP(False)))
        with patch.object(entry, "save", side_effect=lambda label, value: saved.append((label, value))):
            result = entry.relay(session, packages)
        self.assertEqual(result["package_bytes"], 1048612)
        self.assertTrue(all(size <= 1048576 for size in reads))
        self.assertEqual([row for row in calls if row[0] == "open" and row[2] != "rb"], [("open", "/hpc/first", "wx"), ("open", "/hpc/second", "wx")])
        self.assertEqual([len(written[row["archive"]]) for row in packages], [1048593, 19])
        calls.clear(); reads.clear(); written.clear(); saved.clear(); fail["short"] = True
        with patch.object(entry, "save", side_effect=lambda label, value: saved.append((label, value))):
            with self.assertRaises(RuntimeError): entry.relay(session, packages)
        self.assertEqual(saved[-1][1]["state"], "HOLD_NEW_READER_RELAY_PARTIAL_OR_UNCERTAIN_NO_REPLAY")
        self.assertEqual(saved[-1][1]["active_copied_bytes"], 1048592)
        self.assertFalse(any("second" in str(row) or row[0] == "destination_stat" for row in calls))

    def test_actual_node_visibility_uses_new_inputs_only_and_python310_ast(self):
        archive = entry.TOOL + "/archives/example.conda"
        packages = [dict(archive=archive, bytes=17)]
        sizes = {entry.SOURCE: 23, entry.PYTHON: 50, entry.worker.INSTALLER: 18292808, archive: 17,
            entry.TOOL + "/TRANSFER_READY.json": 100, entry.TOOL + "/local_explicit.txt": 100}
        opened = []
        class MemoryPath:
            def __init__(self, value): self.value = str(value)
            def __truediv__(self, value): return MemoryPath(self.value + "/" + str(value))
            def is_file(self): return self.value in sizes
            def exists(self): return self.value in sizes
            def stat(self): return SimpleNamespace(st_size=sizes[self.value])
            def read_text(self):
                opened.append(self.value)
                if self.value != "/proc/meminfo": raise AssertionError("no archive or cache body may be read")
                return "MemAvailable: 8388608 kB\n"
        modules = dict(pathlib=SimpleNamespace(Path=MemoryPath), os=SimpleNamespace(getuid=lambda: 1004, getgid=lambda: 1008,
            access=lambda *args: True, X_OK=1, sched_getaffinity=lambda pid: {0}),
            socket=SimpleNamespace(gethostname=lambda: "node002"), shutil=SimpleNamespace(disk_usage=lambda path: SimpleNamespace(free=4 * 1024**3)))
        argv = ["check", "node002", entry.TOOL, entry.SOURCE, "23", entry.PYTHON, entry.worker.INSTALLER, json.dumps(packages)]
        output = io.StringIO()
        with patch.dict(sys.modules, modules), patch.object(sys, "argv", argv), redirect_stdout(output):
            exec(compile(entry.NODE, "new_reader_one_node_visibility", "exec"), {})
        report = json.loads(output.getvalue())
        self.assertTrue(report["ready_at_capture"])
        self.assertFalse(report["native_prefix_or_cache_accepted"])
        self.assertEqual(opened, ["/proc/meminfo"])
        for source in (entry.CLAIM, entry.FINALIZE, entry.NODE, Path(entry.__file__).read_bytes(), Path(entry.worker.__file__).read_bytes(), Path(__file__).read_bytes()):
            ast.parse(source, feature_version=(3, 10))


if __name__ == "__main__": unittest.main()
