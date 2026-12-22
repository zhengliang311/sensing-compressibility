"""Synthetic map admission only. No production records, node probe, scheduler or data."""
import ast
import json
from pathlib import Path
from unittest import TestCase

from scripts.revision import stage2_epa_placement_fault_map_admission_20261213_r1 as admission
from tests.test_stage2_epa_placement_fault_map_binding_20261213_r1 import L1, L2, bind, sample


def fixture(case):
    req = bind(case, *sample(case))
    folder = Path(admission.__file__).parent
    members = [dict(name=n,bytes=(folder/n).stat().st_size) for n in admission.NAMES]
    installed = dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY",members=members,
                     first_copy_bytes_compared=True,scientific_execution=False)
    return req, installed


def synthetic(q):
    facts = {k:q[k] for k in ("node","case","pilot_task_id","verification_task_id","modules","output")}
    return dict(facts,state=admission.STATE,uid=1004,gid=1008,python=str(admission.worker.PYTHON),
                runtime=admission.worker.RUNTIME,output_absent=True,mem_available_kib=4194304,
                affinity_cpu_count=8,load1m=7.,captured_epoch=100.,data_bodies_read=False,
                capacity_reserved=False,scientific_execution=False,
                input_bytes={k:v.get("bytes",v["max_bytes"]) for k,v in q["inputs"].items()})


class MapVisibility(TestCase):
    def test_two_accepted_handoffs_stat_only(self):
        ast.parse(admission.NODE)
        for case in (L1,L2):
            req, installed = fixture(case)
            q = admission.request("node001",case,req,installed)
            self.assertEqual(set(q["modules"]),{"worker","inputs","expansion","pilot","placement"})
            self.assertEqual(len(q["inputs"]),14)
            self.assertEqual(sum(v["path"].endswith(".json") for v in q["inputs"].values()),12)
            self.assertEqual(q["inputs"]["pilot.complete"]["bytes"],req["checked"]["original_bytes"])
            self.assertFalse(set(req) & set(q))
            self.assertLess(len(json.dumps(q)),16384)
            facts = synthetic(q)
            self.assertIs(admission.check(q,facts),facts)

    def test_missing_decision_wrong_case_or_old_installation(self):
        req, installed = fixture(L1)
        for case, packet, receipt in ((L1,dict(req,independent={}),installed),
                                      (L2,req,installed),
                                      (L1,req,dict(installed,members=installed["members"][1:]))):
            with self.assertRaises(ValueError):
                admission.request("node003",case,packet,receipt)

    def test_reject_mixed_roles_sizes_and_capacity(self):
        q = admission.request("node006",L2,*fixture(L2))
        f = synthetic(q)
        sizes = f["input_bytes"]
        wrong = dict(sizes)
        wrong["other"] = wrong.pop("pilot.pairs")
        for delta in (dict(input_bytes=wrong),dict(node="node001"),dict(output_absent=False),
                      dict(modules={}),dict(verification_task_id=q["pilot_task_id"]),dict(data_bodies_read=True),
                      dict(runtime={}),dict(mem_available_kib=4194303),dict(affinity_cpu_count=0),dict(load1m=7.1)):
            with self.assertRaises(ValueError):
                admission.check(q,dict(f,**delta))
        for key, shift in (("pilot_source",-1),("placement_source",-1),("pilot.complete",1),
                           ("joined.nominal_owner_join",1),("priority_plan.owner_plan",1)):
            with self.assertRaisesRegex(ValueError,"input size"):
                admission.check(q,dict(f,input_bytes={**sizes,key:sizes[key]+shift}))
