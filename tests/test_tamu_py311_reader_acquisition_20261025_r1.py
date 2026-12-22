"""First RAM contracts for the new fixed archive acquisition only."""
from copy import deepcopy
from io import BytesIO
import importlib.util
from pathlib import Path
import sys
import time
import unittest

PATH = Path(__file__).resolve().parents[1] / "scripts/revision/acquire_tamu_py311_reader_archives_once_20261025_r1.py"
spec = importlib.util.spec_from_file_location("tamu_reader_acquisition_new", PATH)
entry = importlib.util.module_from_spec(spec); sys.modules[spec.name] = entry; spec.loader.exec_module(entry)


class FirstNewAcquisitionContracts(unittest.TestCase):
    def test_actual_manifest_and_returned_package_paths_are_exact(self):
        plan = entry.accepted_plan(); packages = entry.checked_packages(plan)
        self.assertEqual((len(packages), sum(row["bytes"] for row in packages)), (39, 103981526))
        report = dict(state="TAMU_READER_39_ARCHIVES_ACQUIRED_SIZE_BOUND_ONLY", gateway_user="erzhu419", directory=entry.DIRECTORY,
            archives=[dict(name=row["name"], version=row["version"], build=row["build"], subdir=row["subdir"], url=row["url"], bytes=row["bytes"],
                server_path=entry.DIRECTORY + "/archives/" + entry.PurePosixPath(entry.urlsplit(row["url"]).path).name) for row in packages],
            package_count=39, package_bytes=103981526, all39_size_bound=True, environment_installed=False,
            scientific_cache_read=False, scientific_execution=False, archive_body_local_disk=False, plan_resolved_again=False)
        self.assertIs(entry.qualify(report, packages), report)
        mismatch = deepcopy(plan); mismatch["packages"][0]["build"] += "_different"
        with self.assertRaises(RuntimeError): entry.checked_packages(mismatch)
        wrong_size = deepcopy(report); wrong_size["archives"][0]["bytes"] += 1
        with self.assertRaises(RuntimeError): entry.qualify(wrong_size, packages)

    def test_size_bound_stream_stops_on_short_or_excess_response(self):
        output = BytesIO()
        self.assertEqual(entry.copy_response(BytesIO(b"abcdef"), output, 6, time.monotonic() + 5), 6)
        self.assertEqual(output.getvalue(), b"abcdef")
        for content in (b"abcde", b"abcdefg"):
            with self.assertRaises(RuntimeError):
                entry.copy_response(BytesIO(content), BytesIO(), 6, time.monotonic() + 5)


if __name__ == "__main__":
    unittest.main()
