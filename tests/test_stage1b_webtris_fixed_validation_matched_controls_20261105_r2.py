"""Only the new real WebTRIS schema/directory distinction; no scientific rerun."""
import base64
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import stage1b_webtris_fixed_validation_matched_controls_20261105_r2 as worker


class FirstWebTRISSchemaContinuation(unittest.TestCase):
    def test_first_actual_graph_schema_passes_while_its_directory_name_still_fails(self):
        record = json.loads((ROOT / "logs/stage1b_webtris_t8397_graph_original_20261018_r1/complete.json").read_text())
        worker.validate_graph(record)
        item = worker.specification()
        self.assertEqual(item["graph_schema"], record["schema"])
        self.assertEqual(item["graph_schema"], "stage1b_webtris_traffic_training_graph_20261018_r1")
        self.assertEqual(item["graph_name"], "stage1b_webtris_traffic_graph_20261018_r1")
        with self.assertRaisesRegex(RuntimeError, "exact own WebTRIS graph publication schema"):
            worker.validate_graph({**record, "schema": item["graph_name"]})
        self.assertEqual((item["N"], item["K"], item["rows"], item["primary_task"], item["input_task"], item["physical"],
            item["root_seed"], item["family_index"], item["fold_index"]),
            (743, 123, 2016, "t28710", "t28705", "W_dist.npz", 20261018, 2, 3))
        config = ROOT / "configs" / (worker.NAME + ".json")
        self.assertEqual(json.loads(config.read_text()), worker.binding_definition())
        self.assertEqual(tuple(worker.CASES), ("webtris_l0",))
        inputs = worker.source_inputs()
        self.assertEqual(len(inputs), 14)
        self.assertTrue(all("\\" not in x["path"] and x["path"].startswith("/home/") for x in inputs.values()))
        self.assertNotIn("original_tamu_random_math", inputs)
        paths = [ROOT / "scripts/revision" / (worker.NAME + ".py"), config]
        wire = json.dumps([dict(name=p.name, bytes=p.stat().st_size, body_b64=base64.b64encode(p.read_bytes()).decode()) for p in paths])
        self.assertLessEqual(len(wire.encode("ascii")), 65536)


if __name__ == "__main__": unittest.main()
