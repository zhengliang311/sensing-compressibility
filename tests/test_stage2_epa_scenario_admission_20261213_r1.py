"""Synthetic visibility and size declarations only; no data, scheduler or node access."""
import ast
import json
from pathlib import Path
from unittest import TestCase

from scripts.revision import stage2_epa_l1_fault_join_20261126_r1 as l1
from scripts.revision import stage2_epa_l2_fault_join_20261205_r1 as l2
from scripts.revision import stage2_epa_scenario_admission_20261213_r1 as admission


w = admission.worker


def receipt():
    folder = Path(admission.__file__).parent
    return dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY",
                members=[dict(name=n,bytes=(folder/n).stat().st_size) for n in admission.NAMES],
                first_copy_bytes_compared=True, scientific_execution=False)


def synthetic_files(join):
    case = join.CASE
    binding = dict(schema="stage2_epa_joint792_inference_20261205_r1_inputs",
                   inputs={case[:2].lower()+"_fault": dict(task_id=w.records.JOINS[case],
                                                         source_directory=join.specification()["output"])})
    batches = None
    if join is l2:
        batches = dict(state=l2.ACCEPTED_STATE, case=case, owner_plan_task="t39085", pilot_task="t38232",
            groups=[dict(main_record="main",independent_record="review",stored_record_prefix="verified")],
            items=[dict(batch=b, owners=n, task_id=f"t{i}", node="node001", group=0, stored_record="ok")
                   for i,(b,_,n) in enumerate(l2.BATCH_ROWS)])
    return w.source_files(join, binding, batches)


class ScenarioVisibility(TestCase):
    def test_bound_manifest_counts_and_compact_queries(self):
        ast.parse(admission.NODE)
        for join, n, modules in ((l1,25,4), (l2,497,5)):
            q = admission.request("node002",join.CASE,receipt())
            self.assertEqual(len(q["modules"]),modules)
            self.assertIn(l1.CASE,q["modules"])
            self.assertLess(len(json.dumps(q)),2500)
            self.assertNotIn("owner_records",json.dumps(q))
            paths = synthetic_files(join)
            self.assertEqual((len(paths),q["input_count"]),(n,n))
            self.assertEqual(paths[w.INPUTS],65536)
            self.assertEqual(w.BATCHES in paths,join is l2)
            self.assertEqual(sum(p.name=="owner_records.json" for p in paths),10 if join is l1 else 245)
            self.assertNotIn(join.PILOT/"owner_records.json",paths)

    def test_installation_and_case_binding(self):
        old = receipt()
        old["members"].reverse()
        for args in (("node001",l1.CASE,old),("node007",l1.CASE,receipt()),("node003","other",receipt())):
            with self.assertRaises(ValueError):
                admission.request(*args)

    def test_identity_counts_and_resource_checks(self):
        q = admission.request("node005",l2.CASE,receipt())
        f = dict(q,state=admission.STATE,uid=1004,gid=1008,python=str(w.PYTHON),
                 runtime=w.RUNTIME,output_absent=True,mem_available_kib=4194304,
                 affinity_cpu_count=8,load1m=7.,captured_epoch=100.,data_bodies_read=False,
                 capacity_reserved=False,scientific_execution=False)
        del f["installed"]
        self.assertIs(admission.check(q,f),f)
        for delta in (dict(case=l1.CASE),dict(join_task="t39084"),dict(modules={}),dict(input_count=496),
                      dict(data_bodies_read=True),dict(output_absent=False),dict(mem_available_kib=4194303),
                      dict(load1m=7.1),dict(captured_epoch=float("nan"))):
            with self.assertRaises(ValueError):
                admission.check(q,dict(f,**delta))
