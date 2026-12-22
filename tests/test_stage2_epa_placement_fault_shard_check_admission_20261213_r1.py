"""No node call. Deployment receipts and stored input sizes are synthetic."""
import ast
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import stage2_epa_placement_fault_shard_check_admission_20261213_r1 as a
from tests.test_stage2_epa_placement_fault_shard_check_20261213_r1 import prepared


def receipt(names):
    members = [dict(name=name, bytes=Path(a.__file__).with_name(name).stat().st_size) for name in names]
    return dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", members=members,
                first_copy_bytes_compared=True, scientific_execution=False)


def fixture():
    original = prepared()[0]
    m = original["shard_request"]["map_report"]
    case = m["case"]
    copy = dict(state="MAP_FIRST_COPY_PENDING_ACCEPTANCE", case=case, node=m["node"],
                task_id=m["scheduler_task_id"], pilot_task_id=m["pilot_task_id"],
                verification_task_id=m["verification_task_id"], original_bytes=1828,
                original=f"logs/{a.mapper.NAME}_originals/{case}/complete.json", original_exit_code=0,
                original_exit_token_matches=True, first_copy_bytes_compared=True, scientific_acceptance=False)
    records = {f"logs/{a.shard.NAME}.source.prepared.json":receipt(a.prior.NAMES),
               f"logs/{a.mapper.NAME}.source.prepared.json":receipt(a.prior.maps.NAMES),
               f"logs/{a.mapper.NAME}.{case}.first_copy.json":copy}
    return original, receipt(a.NAMES), records


def query(original, installed, records):
    with patch.object(a.prior, "read", side_effect=records.__getitem__):
        return a.request(original, installed)


def facts(q):
    return dict({k:q[k] for k in a.IDENTITY}, state=a.STATE, uid=1004, gid=1008, python=str(a.worker.PYTHON),
                runtime=a.worker.RUNTIME, output_absent=True, data_bodies_read=False, scientific_execution=False,
                capacity_reserved=False, input_bytes={k:v["max_bytes"] for k,v in q["inputs"].items()},
                mem_available_kib=4096*1024, affinity_cpu_count=4, load1m=3., captured_epoch=10.)


class Admission(TestCase):
    def test_original_instance_and_stat_only_scope(self):
        ast.parse(a.NODE)
        original, installed, records = fixture()
        q = query(original, installed, records)
        self.assertEqual(a.mapper.decode_request(q["packed"]), original)
        self.assertEqual(sorted(len(r["members"]) for r in q["snapshots"].values()), [2,2,3])
        self.assertEqual({k for k in q["inputs"] if k.startswith("pilot.")},
                         {"pilot.day_start_us","pilot.valid_count"})
        self.assertEqual(q["inputs"]["pilot.valid_count"]["max_bytes"], 365*2*8+512)
        self.assertEqual(q["inputs"]["shard.valid_count"]["max_bytes"], 365*4*8+512)
        self.assertEqual(q["inputs"]["shard.complete"]["bytes"], original["first_copy"]["original_bytes"])
        self.assertEqual(q["output"], str(a.worker.OUTPUT/q["case"]/q["shard"]))
        self.assertLess(len(json.dumps(q)), 32768)
        reply = facts(q)
        self.assertIs(a.check(q,reply),reply)

    def test_wrong_installed_members_or_map_copy(self):
        original, installed, records = fixture()
        with self.assertRaisesRegex(ValueError, "installed"):
            query(original, dict(installed, members=installed["members"][:1]), records)
        records[f"logs/{a.mapper.NAME}.L1__full_training.first_copy.json"]["task_id"] = "t99991"
        with self.assertRaisesRegex(ValueError, "original map"):
            query(original, installed, records)

    def test_reject_missing_or_truncated_inputs_and_capacity_shortfall(self):
        q = query(*fixture())
        f = facts(q)
        for key, decrement in (("map.complete",1), ("map.map",1), ("shard.complete",1),
                               ("pilot.valid_count",512), ("shard.model_sse",512)):
            sizes = f["input_bytes"].copy()
            sizes[key] -= decrement
            with self.assertRaisesRegex(ValueError, "size"):
                a.check(q,dict(f,input_bytes=sizes))
        for changed in (dict(node="node002"), dict(task_id="t99990"), dict(output_absent=False),
                        dict(data_bodies_read=True), dict(input_bytes={}), dict(mem_available_kib=4096*1024-1),
                        dict(affinity_cpu_count=0), dict(load1m=3.1)):
            with self.assertRaises(ValueError):
                a.check(q,dict(f,**changed))
