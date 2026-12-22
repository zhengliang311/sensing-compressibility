"""TAMU controller: no time series, no validation, no scheduling during tests."""
import shlex
import subprocess
import unittest
from unittest.mock import patch

from scripts.revision import submit_stage2_training_controls_once_20261213_r1 as c

W,T=c.tamu_positions,c.tamu_order


def decisions():
    def record(w,task,size):
        return dict(task_id=task,node="node002",original_exit_code=0,original_bytes=size,
                    original=f"logs/{w.NAME}_originals/{w.CASE}/{w.GROUP}/complete.json",
                    original_exit_token_matches=True,first_copy_bytes_compared=True)
    source=record(c.tamu,"t46079",1745)
    topo=dict(source,validation_or_future_read=False,topology=dict(path_status="ALL_TARGET_PATHS_STORED",artifact=T.ARTIFACT))
    ordered=record(T,"t46111",2612)
    order=dict(ordered,target_count=1125,fixed_sentinels=113,budgets=T.BUDGETS)
    return {c.path(c.tamu,c.tamu.GROUP,"first_copy"):source,c.path(T,T.GROUP,"first_copy"):ordered,
            "logs/stage2_tamu_t46079_topology_main_acceptance_20261213_1519_r1.json":
                dict(topo,main="PASS_TOPOLOGY_REACHABILITY_ONLY",budgets=T.BUDGETS),
            "logs/stage2_tamu_t46079_topology_independent_acceptance_20261213_1519_r1.json":
                dict(topo,independent="PASS_TOPOLOGY_REACHABILITY_ONLY",declared_artifact=T.ARTIFACT),
            "logs/stage2_tamu_t46111_order_main_acceptance_20261213_1649_r1.json":
                dict(order,main="PASS_ELECTRICAL_COVERAGE_ORDER_ONLY",unique_bus_ids=1012,overlap=0,
                     validation_or_future_read=False),
            "logs/stage2_tamu_t46111_order_independent_acceptance_20261213_1649_r1.json":
                dict(order,independent="PASS_ELECTRICAL_COVERAGE_ORDER_ONLY",K=951,distinct_physical_ids=1012,
                     sentinel_overlap=0,order_filename=T.ORDER_FILE)}


class TrainingOrders(unittest.TestCase):
    def test_training_identity(self):
        with patch.object(c,"read",side_effect=decisions().__getitem__), patch.object(c,"require_tamu_topology") as prior:
            item=c.descriptor(W,W.GROUP,"node001")
        prior.assert_called_once_with()
        args=c.c.arguments(item)
        self.assertIn("--allow-cpu-training",args)
        self.assertLess(len(subprocess.list2cmdline(args)),8191)
        self.assertEqual(shlex.split(item["cmd"])[-4:],[str(W.SNAPSHOT/(W.NAME+".py")),"--case",W.CASE,"--write"])
        self.assertEqual((item["output"],item["cpu_cores"],item["ram_mb"],item["no_auto_requeue"]),
                         (W.expected("t99999","node001")["output"],1,4096,True))
        self.assertEqual([v["name"] for v in c.package(W)[1]],[W.NAME+".py",W.placement.__name__+".py"])
        source=c.node_source(W,W.GROUP)
        compile(source,"positions","exec")
        self.assertIn("adapter=worker.placement",source)
        self.assertIn("worker.load_modules()",source)
        self.assertIn("available_output_bytes=available_output_bytes",source)

    def test_wrong_fixed_ids_stop_before_install(self):
        files=decisions()
        files["logs/stage2_tamu_t46111_order_independent_acceptance_20261213_1649_r1.json"]["sentinel_overlap"]=1
        with patch.object(c,"read",side_effect=files.__getitem__), patch.object(c,"require_tamu_topology"), \
             patch.object(c,"save",side_effect=AssertionError),patch.object(c.access,"KeyObservationSession",side_effect=AssertionError), \
             self.assertRaisesRegex(ValueError,"accepted t46111"):
            c.install(W)

    def test_only_original_weights_and_order(self):
        deps=c.dependencies(W)
        self.assertEqual(len(deps),20)
        self.assertTrue(deps["sequence"]["path"].endswith("/"+T.ORDER_FILE))
        self.assertTrue(deps["weights"]["path"].endswith("/W_dist.npz"))
        self.assertFalse(set(deps)&{"distance","bus","branch","truth","prediction","model","topology"})
        rows={k:dict(role=k,path=d["path"],ready=True,bytes=d.get("existing_observed_size",1024)) for k,d in deps.items()}
        facts=dict(state="NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY",node="node001",case=W.CASE,
                   uid=1004,gid=1008,runtime=W.RUNTIME,arrays_read=False,scientific_execution=False,
                   available_output_bytes=12*1024**2,capacity_reserved=False,resource_ready=True,inputs=list(rows.values()))
        item=dict(node="node001",family=W.CASE,group=W.GROUP)
        c.check_admission(item,deps,facts)
        with self.assertRaisesRegex(RuntimeError,"output space"):
            c.check_admission(item,deps,dict(facts,available_output_bytes=10**7))
        rows["coverage"]["bytes"]-=1
        with self.assertRaisesRegex(RuntimeError,"original files"):
            c.check_admission(item,deps,facts)


if __name__=="__main__":
    unittest.main()
