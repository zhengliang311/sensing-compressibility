"""First new software-only contracts; no network, filesystem archive or science."""
import io
import json
import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import provision_stage1_l5_tamu_pandas232_reader_once_20261020_r7 as provision


class NewReaderContracts(unittest.TestCase):
    def test_download_source_builds_summary_with_isolated_ram_mocks(self):
        bodies = {}
        class MemoryFile(io.BytesIO):
            def close(self):
                pass
        class TextFile(io.StringIO):
            def close(self):
                pass
        class MemoryPath:
            def __init__(self, value):
                self.value = value
            def __truediv__(self, name):
                return MemoryPath(self.value + "/" + name)
            @property
            def parent(self):
                return MemoryPath(self.value.rsplit("/", 1)[0])
            def exists(self):
                return False
            def mkdir(self, **_):
                pass
            def open(self, mode):
                stream = MemoryFile() if mode == "xb" else TextFile()
                bodies[self.value] = stream
                return stream
            def stat(self):
                return types.SimpleNamespace(st_size=len(bodies[self.value].getvalue()))
            def __str__(self):
                return self.value
        wheel_body = b"memory-only-wheel-placeholder"
        release = dict(info=dict(name="pandas", version="2.3.2"), urls=[dict(filename=provision.WHEEL,
            packagetype="bdist_wheel", yanked=False, url="https://files.pythonhosted.org/example/" + provision.WHEEL, size=len(wheel_body))])
        output = io.StringIO()
        with patch("pathlib.Path.home", return_value=MemoryPath("/memory/gateway")), patch("urllib.request.urlopen", side_effect=[MemoryFile(json.dumps(release).encode()), MemoryFile(wheel_body)]), patch.dict(sys.modules, {"pwd": types.SimpleNamespace(getpwuid=lambda _: types.SimpleNamespace(pw_name="gateway-user"))}), patch.object(os, "getuid", return_value=1004, create=True), patch("socket.gethostname", return_value="gateway-host"), patch.object(sys, "argv", ["probe", provision.NAME, provision.WHEEL]), patch.object(sys, "stdout", output):
            exec(compile(provision.DOWNLOAD, "<isolated-download-source>", "exec"), {"official_wheel": provision.official_wheel})
        result = json.loads(output.getvalue())
        self.assertEqual(result["state"], "OFFICIAL_MATCHED_WHEEL_DOWNLOADED_ON_GATEWAY_ONLY")
        self.assertEqual(result["gateway_user"], "gateway-user")
        self.assertEqual(result["binding"]["bytes"], len(wheel_body))
        self.assertTrue(any(path.endswith("/download.json") for path in bodies))

    def test_failed_pip_keeps_only_two_bounded_causal_tails(self):
        class MemoryPath:
            def __init__(self, body):
                self.body = body
            def open(self, mode):
                self.assert_mode = mode
                return io.BytesIO(self.body)
        out = MemoryPath(b"discarded_prefix" + b"o" * 2048)
        err = MemoryPath(b"discarded_prefix" + b"e" * 2025 + b"causal_install_failure!")
        message = provision.pip_failure_message(1, out, err)
        self.assertNotIn("discarded_prefix", message)
        self.assertIn("causal_install_failure!", message)
        self.assertLess(len(message), 4300)

    def test_exact_official_abi_wheel(self):
        row = dict(filename=provision.WHEEL, packagetype="bdist_wheel", yanked=False,
            url="https://files.pythonhosted.org/packages/example/" + provision.WHEEL, size=12500000)
        release = dict(info=dict(name="pandas", version="2.3.2"), urls=[row])
        self.assertEqual(provision.official_wheel(release)["bytes"], 12500000)
        release["urls"][0]["filename"] = provision.WHEEL.replace("manylinux_2_17", "manylinux_2_24")
        with self.assertRaisesRegex(ValueError, "one matching"):
            provision.official_wheel(release)

    def test_installed_requirements_and_optional_markers(self):
        metadata = "Name: pandas\nVersion: 2.3.2\nRequires-Python: >=3.9\nRequires-Dist: numpy>=1.23.2; python_version == '3.10'\nRequires-Dist: python-dateutil>=2.8.2\nRequires-Dist: scipy>=9; extra == 'test'\n"
        wheel = "Tag: cp310-cp310-manylinux_2_17_x86_64\nTag: cp310-cp310-manylinux2014_x86_64\n"
        environment = dict(python_full_version="3.10.14", python_version="3.10")
        versions = {"numpy": "2.1.3", "python-dateutil": "2.9.0.post0"}
        value = provision.wheel_requirements(metadata, wheel, versions, environment)
        self.assertEqual(len(value["applicable_requires_dist"]), 2)
        del versions["python-dateutil"]
        with self.assertRaisesRegex(ValueError, "python-dateutil"):
            provision.wheel_requirements(metadata, wheel, versions, environment)

    def test_ram_relay_is_bounded_and_exclusive(self):
        body = b"x" * (2 * 1048576 + 13)
        reads, modes, saved = [], [], []
        class Stream(io.BytesIO):
            def read(self, size=-1):
                reads.append(size)
                return super().read(size)
            def close(self):
                pass
        source, destination = Stream(body), Stream()
        class SFTP:
            def __init__(self, incoming):
                self.incoming = incoming
            def __enter__(self):
                return self
            def __exit__(self, *_):
                pass
            def get_channel(self):
                return types.SimpleNamespace(settimeout=lambda _: None)
            def stat(self, _):
                return types.SimpleNamespace(st_size=len(body) if self.incoming else len(destination.getvalue()))
            def open(self, path, mode):
                modes.append((path, mode))
                return source if self.incoming else destination
        session = types.SimpleNamespace(gateway=types.SimpleNamespace(open_sftp=lambda: SFTP(True)),
            hpc=types.SimpleNamespace(open_sftp=lambda: SFTP(False)))
        with patch.object(provision, "save", side_effect=lambda *args: saved.append(args)):
            value = provision.relay(session, "/gateway/new/wheel.whl", len(body))
        self.assertEqual(destination.getvalue(), body)
        self.assertEqual(max(reads), 1048576)
        self.assertEqual(modes[-1], (provision.ARCHIVE, "wx"))
        self.assertFalse(value["local_disk_archive"])
        self.assertFalse(value["direct_server_connection_claimed"])
        self.assertEqual(saved[0][0], "relay_result")


if __name__ == "__main__":
    unittest.main()
