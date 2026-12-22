"""Exercise the complete JSON-only handoff with generated losses and the original source layout."""
import json
from pathlib import PurePosixPath
from unittest import TestCase
from unittest.mock import MagicMock

from scripts.revision import stage2_epa_scenario_worker_20261213_r1 as worker
from tests.test_stage2_epa_scenario_records_20261213_r1 import config, fixture, l1, l2


class WorkerHandoff(TestCase):
    def test_two_source_layouts_through_publication(self):
        inputs = config("stage2_epa_joint792_inference_20261205_r1.accepted_inputs.json")
        batches = config("stage2_epa_l2_fault_join_20261205_r1.accepted_batches.json")
        for join, expected_count in ((l1, 25), (l2, 497)):
            case = join.CASE
            base, parts = worker.records.layout(join, inputs, batches)
            joined, descriptive, sources = fixture(case)
            files = {worker.INPUTS: inputs, base/"nominal_owner_join.json": joined,
                     base/"descriptive.json": descriptive,
                     base/"complete.json": dict(join.specification()["expected_complete"],
                         scheduler_task_id=worker.records.JOINS[case], stored_daily_counts_exact=True,
                         original_random_weights_preserved=True)}
            if join is l2:
                files[worker.BATCHES] = batches
                files[base/"source_bindings.json"] = dict(accepted_batches=batches, original_sources=parts)
            # Synthetic losses, only the source widths, IDs and available fields follow the real layout.
            refs = {}
            regular = iter(sources[0][2])
            for part in parts:
                root = PurePosixPath(part["source_directory"])
                header = files[root/"complete.json"] = dict(case=case, scheduler_task_id=part["task_id"],
                                                           daily_columns=2*part["owners"], future_read=False)
                if part is parts[-1]:
                    header["records"] = sources[1][2]
                    continue
                header["block" if join is l1 else "batch"] = part["batch"]
                data = files[root/"owner_records.json"] = []
                for i in range(part["owners"]):
                    row = next(regular)
                    row["daily_columns"] = [2*i, 2*i+1]
                    refs[row["owner_key"]] = (str(root), row["daily_columns"])
                    data.append(row)
            for ref in joined["nominal_coordinates"]:
                if ref["source_directory"] == "pilot":
                    ref["source_directory"] = str(join.PILOT)
                else:
                    ref["source_directory"], ref["source_daily_columns"] = refs[ref["owner_key"]]
            allowed = worker.source_files(join, inputs, batches)
            self.assertEqual(len(allowed), expected_count)
            self.assertEqual(set(files), set(allowed))
            opened = set()
            def read(path, limit):
                self.assertNotIn(path, opened)
                self.assertEqual(allowed[path], limit)
                self.assertLessEqual(len(json.dumps(files[path]).encode()), limit)
                opened.add(path)
                return files[path]
            io = MagicMock()
            io.read_json = read
            rows = worker.records.recover(join, read(worker.INPUTS, 65536),
                       read(worker.BATCHES, 65536) if join is l2 else None, io=io, distribution=worker.dist)
            self.assertEqual(opened, set(files))
            directory = MagicMock()
            report = worker.expected(case, "t99993", "node002")
            length = worker.publish(directory, report, rows)
            self.assertLessEqual(length, 32768)
            bodies = directory.__truediv__.return_value.open.return_value.__enter__.return_value.write.call_args_list
            detail, small = (json.loads(call.args[0]) for call in bodies)
            self.assertEqual(small["detail_bytes"], len(bodies[0].args[0]))
            self.assertEqual(len(detail), small["empirical_groups"])
            self.assertEqual(len(detail[-1]["rmse_by_replicate"]), 99)
            self.assertEqual(small["rows"][-1][-4:], [1., 3., 0, 1])
            self.assertFalse(small["scientific_acceptance"])
