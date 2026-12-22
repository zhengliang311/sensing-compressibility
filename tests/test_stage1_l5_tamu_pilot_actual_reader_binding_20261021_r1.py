"""Only the new actual linked-report binding, without remote or science."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import prepare_submit_stage1_l5_tamu_native_pilots_once_20261020_r7 as pilots


class ActualReaderBinding(unittest.TestCase):
    def test_actual_linked_report_path_supplies_reader_ready(self):
        report = dict(state="TAMU_PANDAS232_NATIVE_READER_SOFTWARE_READY_ONLY", reader_target=pilots.reader.TARGET,
            native_nan_semantics=True, source_cache_native_load_verified=False,
            nodes=[dict(node=node) for node in pilots.NODES])
        with patch.object(Path, "read_text", autospec=True, return_value=json.dumps(report)) as read:
            self.assertEqual(pilots.reader_ready(), report)
        read.assert_called_once_with(pilots.READER_REPORT, encoding="utf-8")
        self.assertEqual(pilots.READER_REPORT.name, "stage1_l5_tamu_pandas232_reader_linked_installation_20261021_r2.report.json")
        self.assertNotEqual(pilots.READER_REPORT, Path(str(pilots.reader.BASE) + ".report.json"))


if __name__ == "__main__":
    unittest.main()
