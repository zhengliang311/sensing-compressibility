"""No map output, scientific data, live queue or remote probe; in-memory cases."""
import ast
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import stage2_epa_placement_fault_shard_admission_20261213_r1 as a


def fixture(case):
    m = a.mapper
    cfg = m.CASES[case]
    grid = list(m.expansion.GRID[case])
    controls = ["physical_degree","spatial_coverage"]+(["physical_only_QR"] if case.startswith("L1") else [])
    report = dict(schema=m.NAME,state=m.STATE,case=case,scheduler_task_id="t99990",node="node005",
        output=str(m.OUTPUT/case), map_file="map.json",map_bytes=2345678,pilot_task_id=cfg["pilot"],
        verification_task_id="t99989",priority_plan_task=cfg["priority_plan"],nominal_join_task=cfg["joined"],
        nominal_weights_exact=True,method=m.expansion.METHOD,views=list(m.expansion.VIEWS),
        future_read=False,runtime=m.RUNTIME,budgets=grid,controls=controls,
        by_budget=[dict(budget=k,new_owners=3 if k!=grid[-1] else 0) for k in grid])
    req = dict(map_report=report,budget=grid[0],start=1,stop=3)
    copied = dict(state="MAP_FIRST_COPY_PENDING_ACCEPTANCE",task_id="t99990",pilot_task_id=cfg["pilot"],
        verification_task_id="t99989",node="node005",case=case,original=f"logs/{m.NAME}_originals/{case}/complete.json",
        original_bytes=3932,original_exit_code=0,original_exit_token_matches=True,first_copy_bytes_compared=True,
        scientific_acceptance=False)
    folder = Path(a.__file__).parent
    installed = dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY",
                     members=[dict(name=n,bytes=(folder/n).stat().st_size) for n in a.NAMES],
                     first_copy_bytes_compared=True,scientific_execution=False)
    return req,copied,installed


def query(case,req,copied,installed):
    # Static original protocol and source installation receipts only.
    original = a.read
    record = f"logs/{a.mapper.NAME}.{case}.first_copy.json"
    with patch.object(a,"read",side_effect=lambda name:copied if name==record else original(name)):
        return a.request("node001",case,req,installed)


def facts(q):
    result = {k:q[k] for k in ("node","case","shard","map_task_id","output","old_code")}
    return dict(result,state=a.STATE,uid=1004,gid=1008,python=str(a.worker.PYTHON),runtime=a.worker.RUNTIME,
                output_absent=True,input_bytes={k:v["max_bytes"] for k,v in q["inputs"].items()},
                affinity_cpu_count=4,load1m=3.,mem_available_kib=4194304,captured_epoch=10.,
                data_bodies_read=False,scientific_execution=False,capacity_reserved=False)


class ShardAdmission(TestCase):
    def test_native_inputs_and_small_stat_query(self):
        ast.parse(a.NODE)
        for case in a.worker.COUNTS:
            req,copy,installed = fixture(case)
            q = query(case,req,copy,installed)
            self.assertEqual(len(q["snapshots"]),3)
            self.assertEqual(len(q["old_code"]),15)
            self.assertEqual(len(q["inputs"]),29)
            self.assertNotIn("normal_controls.model_sse",q["inputs"])
            self.assertEqual(q["inputs"]["raw_truth"]["read_phase"],"downstream_scoring")
            self.assertEqual(q["inputs"]["map.complete"]["bytes"],copy["original_bytes"])
            self.assertEqual(q["inputs"]["map.map"]["bytes"],req["map_report"]["map_bytes"])
            self.assertEqual(q["output"],str(a.worker.OUTPUT/case/q["shard"]))
            self.assertLess(len(json.dumps(q)),32768)
            reply = facts(q)
            self.assertIs(a.check(q,reply),reply)

    def test_first_copy_origin_install_and_range(self):
        case = "L1__full_training"
        req,copy,installed = fixture(case)
        for bad in (dict(copy,original_exit_code=1),dict(copy,node="node001"),
                    dict(copy,task_id="t99991"),dict(copy,original_bytes=32769)):
            with self.assertRaisesRegex(ValueError,"publication"):
                query(case,req,bad,installed)
        with self.assertRaisesRegex(ValueError,"snapshot"):
            query(case,req,copy,dict(installed,members=installed["members"][:1]))
        with self.assertRaisesRegex(ValueError,"range"):
            query(case,dict(req,stop=4),copy,installed)

    def test_both_map_sizes_and_resource_boundary(self):
        case = "L2__full_training"
        q = query(case,*fixture(case))
        f = facts(q)
        for key in ("map.complete","map.map"):
            bad = dict(f["input_bytes"])
            bad[key] -= 1
            with self.assertRaisesRegex(ValueError,"size"):
                a.check(q,dict(f,input_bytes=bad))
        for change in (dict(shard="wrong"),dict(output_absent=False),dict(old_code={}),dict(runtime={}),
                       dict(data_bodies_read=True),dict(input_bytes={}),dict(affinity_cpu_count=0),
                       dict(load1m=3.01),dict(mem_available_kib=4194303)):
            with self.assertRaises(ValueError):
                a.check(q,dict(f,**change))
