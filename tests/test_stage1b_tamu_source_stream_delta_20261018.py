"""New transfer/header publication only, using tiny synthetic source files."""
import importlib.util
from contextlib import contextmanager
import io
import json
from pathlib import Path
import unittest


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts/revision/upload_stage1b_tamu_load_source_stream_once_20261018.py"
SPEC = importlib.util.spec_from_file_location("new_tamu_upload", MODULE_PATH)
UPLOAD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(UPLOAD)
RECEIVER = {"__name__": "new_tamu_synthetic_receiver"}
exec(compile(UPLOAD.RECEIVER_SOURCE, "<new_tamu_receiver>", "exec"), RECEIVER)


@contextmanager
def workspace_fixture(name):
    root = MODULE_PATH.parents[2] / "logs/stage1b_tamu_source_stream_synthetic_fixture_20261018_r1" / name
    root.mkdir(parents=True)
    yield root


class NewTAMUStream(unittest.TestCase):
    def fixture(self, root, *, date_label="Date"):
        source = root / "repository"
        source.mkdir()
        csv = ("PWOPFTimePoint,,,,,\n" + date_label + ",Time,Num Load,Total MW Load,Total Mvar Load,Bus 1001 #1 MW\n"
               "1/1/2016,12:00:00 AM,1,4,1,4\n").encode()
        bodies = [csv, b"F_BUS,T_BUS,BR_X\n1001,1002,0.1\n", b"BUS_I\n1001\n1002\n"]
        records = []
        for (name, _), body in zip(UPLOAD.EXPECTED, bodies):
            path = source / "data/tamu" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            records.append(dict(source_relative="data/tamu/" + name, relative_path=name, bytes=len(body)))
        wire = io.BytesIO()
        UPLOAD.write_archive(wire, records, repository=source)
        wire.seek(0)
        return wire, [(row["relative_path"], row["bytes"]) for row in records]

    def test_first_copy_verification_header_then_complete(self):
        with workspace_fixture("success") as temporary:
            root = Path(temporary)
            wire, expected = self.fixture(root)
            target = root / "new_source"
            result = RECEIVER["receive_archive"](wire, target, expected, io.StringIO())
            self.assertTrue(result["destination_readback_digests_match"])
            self.assertTrue(result["complete_published_last"])
            self.assertEqual(result["load_header"]["MW_contribution_columns"], 1)
            self.assertEqual(result["load_header"]["first_calendar_label"], {"Date": "1/1/2016", "Time": "12:00:00 AM"})
            self.assertFalse(result["payload_fields_numerically_parsed"])
            self.assertEqual(json.loads((target / "complete.json").read_text()), result)
            self.assertEqual(json.loads((target / "owner.json").read_text())["owner"], UPLOAD.OWNER)

    def test_unexpected_header_preserves_copy_without_complete(self):
        with workspace_fixture("bad_header") as temporary:
            root = Path(temporary)
            wire, expected = self.fixture(root, date_label="WrongDate")
            target = root / "new_source"
            with self.assertRaisesRegex(RuntimeError, "Date/Time absent"):
                RECEIVER["receive_archive"](wire, target, expected, io.StringIO())
            self.assertTrue((target / "owner.json").is_file())
            self.assertTrue((target / expected[0][0]).is_file())
            self.assertFalse((target / "complete.json").exists())


if __name__ == "__main__":
    unittest.main()
