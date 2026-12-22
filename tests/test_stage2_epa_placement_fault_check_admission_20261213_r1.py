"""Saved-check metadata only. No node probe, numerical module or stored verification executed."""
import ast
import json
from unittest import TestCase

from scripts.revision import stage2_epa_placement_fault_check_admission_20261213_r1 as a
from tests.test_stage2_epa_placement_fault_check_20261213_r1 import pilot
from tests.test_stage2_epa_placement_fault_pilot_admission_20261213_r1 import fixture


def synthetic(case):
    _,spec,_,installed = fixture()
    original = pilot(case)
    d,c = original["expected"],spec["cases"][case]
    d.update(source_tasks={k:v["task"] for k,v in a.pilot._references(case,spec).items()},
             controls=c["controls"],priorities=spec["priorities"],nominal_percent=spec["nominal_percent"],
             failed_counts=c["failed_counts"],realized_fractions=[n/c["budget"] for n in c["failed_counts"]],
             json_outputs=["owner_records.json","columns.json","pairs.json","contrasts.json"])
    d["artifacts"] = {"day_start_us.npy":dict(shape=[365],dtype="int64")}
    for key in ("model_sse","matched_reference_sse","valid_count","position_delta_sse","degradation_delta_sse"):
        n = d["paired_columns"] if key.endswith("_delta_sse") else d["daily_columns"]
        d["artifacts"][key+".npy"] = dict(shape=[365,n],dtype="int64" if key=="valid_count" else "float64")
    original["original_bytes"] = len(json.dumps(d,sort_keys=True).encode())
    members = [dict(name=n,bytes=(a.prior.LOCAL/"scripts/revision"/n).stat().st_size) for n in a.NAMES]
    return original,spec,installed,dict(installed,members=members)


def observation(q):
    return dict(state="EPA_PILOT_CHECK_VISIBILITY_ONLY",node=q["node"],uid=1004,gid=1008,case=q["case"],
                task_id=q["original"]["task_id"],python=str(a.worker.PYTHON),runtime=a.worker.RUNTIME,
                modules=q["modules"],output=q["output"],output_absent=True,data_bodies_read=False,
                scientific_execution=False,capacity_reserved=False,captured_epoch=12345.,mem_available_kib=4194304,
                affinity_cpu_count=8,load1m=7.,input_bytes={
                    k:v.get("existing_observed_size",v["max_bytes"]-384) for k,v in q["inputs"].items()})


class StoredCheckAdmission(TestCase):
    def test_two_cases_no_model_or_raw_inputs(self):
        for case in a.worker.CASES:
            q = a.request(*synthetic(case))
            self.assertEqual(q["node"],"node002")
            self.assertEqual(set(q["modules"]),{"worker","verifier","pilot","placement"})
            self.assertEqual(len(q["inputs"]),30)
            self.assertEqual(sum(k.startswith("pilot.") for k in q["inputs"]),11)
            self.assertEqual(sum(v["path"].endswith(".npy") for v in q["inputs"].values()),15)
            self.assertNotIn("raw_truth",q["inputs"])
            self.assertNotIn("covariance",q["inputs"])
            self.assertNotEqual(q["output"],q["original"]["expected"]["output"])
            self.assertEqual(q["inputs"]["pilot.valid_count"]["max_bytes"]+365*2*8,
                             q["inputs"]["pilot.degradation_delta_sse"]["max_bytes"])
            facts = observation(q)
            self.assertIs(a.check(q,facts),facts)

    def test_reject_other_original_and_source_drift(self):
        orig,spec,old,check = synthetic(a.worker.CASES[0])
        for other in (dict(orig,node="node003"),dict(orig,original_exit_code=1),dict(orig,first_copy_bytes_compared=False)):
            with self.assertRaises(ValueError):
                a.request(other,spec,old,check)
        with self.assertRaisesRegex(ValueError,"two original"):
            a.request(orig,spec,old,old)
        orig["expected"]["source_tasks"]["primary_fault"] = "t44730"
        with self.assertRaisesRegex(ValueError,"pilot sources"):
            a.request(orig,spec,old,check)

    def test_alias_columns_and_sizes_are_not_interchangeable(self):
        args = synthetic(a.worker.CASES[1])
        q = a.request(*args)
        facts = observation(q)
        for role,size in (("pilot.complete",facts["input_bytes"]["pilot.complete"]+1),
                          ("pilot.model_sse",facts["input_bytes"]["pilot.position_delta_sse"]),
                          ("primary_fault.valid_count",1),("pilot.contrasts",262145)):
            changed = dict(facts,input_bytes={**facts["input_bytes"],role:size})
            with self.assertRaisesRegex(ValueError,"size differs"):
                a.check(q,changed)
        args[0]["expected"]["artifacts"]["model_sse.npy"]["shape"][1] += 2
        with self.assertRaisesRegex(ValueError,"daily or paired"):
            a.request(*args)

    def test_node_output_import_and_memory_are_fixed(self):
        q = a.request(*synthetic(a.worker.CASES[0]))
        facts = observation(q)
        for change in (dict(node="node005"),dict(task_id="t99911"),dict(modules={}),dict(output_absent=False),
                       dict(mem_available_kib=4194303),dict(load1m=7.2),dict(input_bytes={}),dict(data_bodies_read=True)):
            with self.assertRaises(ValueError):
                a.check(q,dict(facts,**change))

    def test_probe_open_scope(self):
        tree = ast.parse(a.NODE,feature_version=(3,10))
        calls = [n.func for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)]
        self.assertFalse({f.attr for f in calls} & {"load","check_saved","verify_stored","bind_orders","open","write_text"})
        self.assertCountEqual([ast.unparse(f.value) for f in calls if f.attr in ("read_text","read_bytes")],
                              ["folder / 'SOURCE_READY.json'", "pilotdir / '"+a.prior.NAMES[1]+"'", "P('/proc/meminfo')"])
