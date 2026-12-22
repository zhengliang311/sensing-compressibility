"""FIRST RAM cases for the new PATH-only installer and destination scope."""
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

PATH = Path(__file__).resolve().parents[1] / "scripts/revision/observe_tamu_py311_reader_installer_target_once_20261025_r1.py"
spec = importlib.util.spec_from_file_location("reader_installer_target_new", PATH)
entry = importlib.util.module_from_spec(spec); sys.modules[spec.name] = entry; spec.loader.exec_module(entry)


class FirstNewInstallerMetadataContracts(unittest.TestCase):
    def test_path_absence_does_not_search_or_execute_another_installer(self):
        calls = []
        result = entry.probe_conda(lambda name: calls.append(name), lambda *args, **kwargs: self.fail("no command without PATH-visible conda"))
        self.assertEqual(calls, ["conda"])
        self.assertEqual(result["state"], "HOLD_NO_CONDA_VISIBLE_IN_THIS_LOGIN_PATH")
        self.assertIsNone(result["path"])

    def test_found_path_receives_only_bounded_version_command(self):
        calls = []
        def run(argv, **kwargs):
            calls.append((argv, kwargs))
            return SimpleNamespace(returncode=0, stdout=b"conda 24.11.3\n", stderr=b"")
        result = entry.probe_conda(lambda name: "/observed/conda", run)
        self.assertEqual(calls, [(["/observed/conda", "--version"], dict(capture_output=True, check=False, timeout=20))])
        self.assertEqual(result["version_result"]["stdout"], "conda 24.11.3\n")
        with self.assertRaises(RuntimeError):
            entry.probe_conda(lambda name: "/observed/conda", lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=b"x" * 1025, stderr=b""))
        paths = dict(parent=entry.TOOL.rsplit("/", 1)[0], tool=entry.TOOL, archives=entry.TOOL + "/archives",
            package_cache=entry.TOOL + "/pkgs", reader_prefix=entry.TOOL + "/reader_prefix")
        report = dict(state="TAMU_READER_INSTALLER_TARGET_METADATA_ONLY", host="zndx", uid=1004, gid=1008,
            installer=result, paths={key: dict(path=path, exists=key == "parent", kind="directory" if key == "parent" else None,
                operator_writable=key == "parent") for key, path in paths.items()},
            **{key: False for key in ("glibc_reprobed", "file_contents_read", "home_scanned", "directories_created",
                "archive_bodies_read", "cache_read", "new_hashes", "package_or_environment_installed",
                "existing_environment_modified", "stage2_environment_borrowed", "scientific_execution")})
        self.assertTrue(entry.qualify(report)["path_visible_installer_and_unoccupied_destination"])
        report["paths"]["tool"]["exists"] = True
        self.assertFalse(entry.qualify(report)["path_visible_installer_and_unoccupied_destination"])


if __name__ == "__main__":
    unittest.main()
