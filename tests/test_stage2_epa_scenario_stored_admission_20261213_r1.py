"""In-memory handoff only; no node, stored products or original receipts."""
import ast
import json
from pathlib import Path
from unittest import TestCase

from scripts.revision import stage2_epa_scenario_stored_admission_20261213_r1 as admission
from tests.test_stage2_epa_scenario_admission_20261213_r1 import receipt


source = admission.prior.worker
worker = admission.worker


def fixture(case):
    node,task = "node004","t90001"
    report = dict(source.expected(case,task,node), detail_bytes=420000)
    copy = dict(state="SCENARIO_FIRST_COPY_PENDING_ACCEPTANCE", task_id=task, node=node, case=case,
                join_task=report["join_task"], original_bytes=15500, original_exit_code=0,
                original=f"logs/{source.NAME}_originals/{case}/complete.json", original_exit_token_matches=True,
                first_copy_bytes_compared=True, scientific_acceptance=False)
    member = dict(name=worker.NAME+".py",bytes=Path(worker.__file__).stat().st_size)
    return dict(first_copy=copy,expected=report), dict(receipt(),members=[member]), receipt()


class StoredVisibility(TestCase):
    def test_same_node_compact_queries_for_both_scales(self):
        ast.parse(admission.NODE)
        for case,n in ((source.dist.L1,26),(source.dist.L2,498)):
            original,installed,old = fixture(case)
            q = admission.request(original,installed,old)
            self.assertEqual((q["node"],q["input_count"],q["task_id"]),("node004",n,"t90001"))
            self.assertEqual(q["output"],str(worker.OUTPUT/case))
            self.assertEqual(q["modules"]["stored"],str(worker.SNAPSHOT/admission.NAMES[0]))
            self.assertEqual(q["modules"]["worker"],str(source.SNAPSHOT/(source.NAME+".py")))
            self.assertNotIn("expected",q)
            self.assertLess(len(json.dumps(q)),3200)

    def test_no_mixed_copy_or_install(self):
        original,installed,old = fixture(source.dist.L1)
        for change in (dict(node="node001"),dict(original_exit_code=1),dict(original_exit_token_matches=False)):
            bad = dict(original,first_copy=dict(original["first_copy"],**change))
            with self.assertRaises(ValueError):
                admission.request(bad,installed,old)
        for new,previous in ((old,old),(installed,installed)):
            with self.assertRaises(ValueError):
                admission.request(original,new,previous)

    def test_stat_length_and_capacity_limits(self):
        q = admission.request(*fixture(source.dist.L2))
        facts = dict(q,state=admission.STATE,uid=1004,gid=1008,python=str(worker.PYTHON),
                     runtime=worker.RUNTIME,output_absent=True,mem_available_kib=4194304,
                     affinity_cpu_count=4,load1m=3.,captured_epoch=125.,data_bodies_read=False,
                     scientific_execution=False,capacity_reserved=False)
        self.assertIs(admission.check(q,facts),facts)
        for delta in (dict(original_bytes=15501),dict(detail_bytes=419999),dict(task_id="t90002"),
                      dict(input_count=497),dict(scope="original"),dict(node="node003"),dict(output_absent=False),
                      dict(mem_available_kib=4194303),dict(load1m=3.1),dict(data_bodies_read=True)):
            with self.assertRaises(ValueError):
                admission.check(q,dict(facts,**delta))
