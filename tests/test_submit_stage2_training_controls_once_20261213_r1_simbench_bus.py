"""Bus decomposition: admission and scheduling use only the accepted score panel."""
import shlex
import subprocess
import unittest
from unittest.mock import patch

from scripts.revision import submit_stage2_training_controls_once_20261213_r1 as c

W,T=c.sim_bus,c.sim_time


def decisions():
    p=c.sim_contrast
    point=dict(task_id="t46076",node="node001",original_exit_code=0,original_bytes=9625,
               original=f"logs/{p.NAME}_originals/{p.CASE}/{p.GROUP}/complete.json",future_read=False)
    original=f"logs/{T.NAME}_originals/{T.CASE}/{T.GROUP}/complete.json"
    common=dict(task_id="t46110",node="node001",original=original,original_exit_code=0,original_bytes=11968)
    verdict="PASS_RETROSPECTIVE_SEGMENT_STABILITY_ONLY"
    return {c.path(p,p.GROUP,"first_copy"):dict(point,original_exit_token_matches=True,first_copy_bytes_compared=True),
            "logs/stage2_simbench_t46076_contrast_main_acceptance_20261213_1519_r1.json":dict(
                point,main="PASS_SIMBENCH_MATCHED_POINT_CONTRASTS_ONLY",paired_points=32,distinct_physical_sets=16,
                source_tasks=["t30954","t46071","t46059","t30949","t30930"]),
            "logs/stage2_simbench_t46076_contrast_independent_acceptance_20261213_1519_r1.json":dict(
                point,independent="PASS_POSITION_POINT_CONTRASTS_ONLY",budgets=T.analysis.BUDGETS),
            c.path(T,T.GROUP,"first_copy"):dict(common,original_exit_token_matches=True,first_copy_bytes_compared=True),
            "logs/stage2_simbench_time_t46110_main_acceptance_20261213_1619_r1.json":dict(
                common,main=verdict,expected_cells=32,omissions_checked=192,future_read=False,
                sources=dict(degree="t46071",placement="t46059",points="t46076",primary="t30954",sentinel_complete="t30949")),
            "logs/stage2_simbench_time_t46110_independent_acceptance_20261213_1619_r1.json":dict(
                common,independent=verdict,segment_rows=[672]*5+[154])}


class BusController(unittest.TestCase):
    def test_validation_only_command(self):
        with patch.object(c,"read",side_effect=decisions().__getitem__),patch.object(c,"require_simbench_contrast") as parent:
            item=c.descriptor(W,W.GROUP,"node003")
        parent.assert_called_once_with()
        args=c.validation_arguments(item)
        self.assertNotIn("--allow-cpu-training",args)
        self.assertNotIn("--cpu-training-justification",args)
        self.assertEqual(args[args.index("--ram-resource-family")+1],c.VALIDATION_RAM[W])
        self.assertNotEqual(c.VALIDATION_RAM[W],c.VALIDATION_RAM[T])
        self.assertLess(len(subprocess.list2cmdline(args)),8191)
        self.assertEqual(shlex.split(item["cmd"])[-4:],[str(W.SNAPSHOT/(W.NAME+".py")),"--case",W.CASE,"--write"])
        self.assertEqual((item["output"],item["cpu_cores"],item["ram_mb"],item["no_auto_requeue"]),
                         (W.expected("t99000","node003")["output"],1,4096,True))
        self.assertEqual([v["name"] for v in c.package(W)[1]],[W.NAME+".py",W.analysis.__name__+".py"])
        source=c.node_source(W,W.GROUP)
        compile(source,"bus","exec")
        self.assertIn("adapter=worker.analysis",source)
        self.assertIn("declared=worker.source_inputs()",source)

    def test_partial_time_decision_denies_install(self):
        files=decisions()
        files["logs/stage2_simbench_time_t46110_independent_acceptance_20261213_1619_r1.json"]["independent"]="PENDING"
        with patch.object(c,"read",side_effect=files.__getitem__),patch.object(c,"require_simbench_contrast"), \
             patch.object(c,"save",side_effect=AssertionError),patch.object(c.access,"KeyObservationSession",side_effect=AssertionError), \
             self.assertRaisesRegex(ValueError,"accepted t46110"):
            c.install(W)

    def test_one_missing_score_denies_admission(self):
        inputs=c.dependencies(W)
        self.assertEqual(len(inputs),37)
        self.assertTrue(all(v["path"].endswith(".json") for v in inputs.values()))
        self.assertEqual(sum(v["path"].endswith("/score.json") for v in inputs.values()),32)
        rows={k:dict(role=k,path=v["path"],ready=True,bytes=v.get("existing_observed_size",300000))
              for k,v in inputs.items()}
        facts=dict(state="NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY",node="node003",case=W.CASE,
                   uid=1004,gid=1008,runtime=W.RUNTIME,arrays_read=False,scientific_execution=False,
                   capacity_reserved=False,resource_ready=True,inputs=list(rows.values()))
        item=dict(node="node003",family=W.CASE,group=W.GROUP)
        c.check_admission(item,inputs,facts)
        rows["degree_971_score"]["ready"]=False
        with self.assertRaisesRegex(RuntimeError,"original files"):
            c.check_admission(item,inputs,facts)


if __name__=="__main__":
    unittest.main()
