"""SimBench degree validation: accepted local decisions and in-memory fixtures only."""
import base64
import json
from pathlib import Path
import shlex
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_stage2_training_controls_once_20261213_r1 as c

W = c.sim_degree
GROUP = "physical_degree"
TASK, NODE = "t900101", "node003"


def report():
    rows=[]
    for k in W.degree.BUDGETS:
        views={name:dict(target_observation_count=3514*n,prediction_coverage_given_observed_truth=1,
                         zero_observation_node_count=0,sum_squared_error=2.,matched_reference_sum_squared_error=1.)
               for name,n in (("all_network",1942),("fixed_sentinel",195),("dynamic_unretained",1942-k))}
        rows.append(dict(budget=k,views=views,owner=GROUP,status="new_degree",
                         numerical_diagnostics={W.BACK:1e-13,W.FORWARD:1e-8}))
    return dict(W.expected(TASK,NODE),results=rows,aliases=[],new_predictions=16,elapsed_seconds=34.,peak_rss_kib=500000)


class SimBenchDegree(unittest.TestCase):
    def test_accepted_metadata_and_distinct_validation_command(self):
        # These five files are only compact decisions/first-copy provenance, not service outputs.
        item=c.descriptor(W,GROUP,NODE)
        self.assertIs(c.CASES["simbench_degree"],W)
        self.assertEqual(item["output"],W.expected(TASK,NODE)["output"])
        self.assertEqual(shlex.split(item["cmd"])[-4:],[str(W.SNAPSHOT/(W.NAME+".py")),"--case","simbench_l0","--write"])
        args=c.validation_arguments(item)
        self.assertIn("validation scoring",args[args.index("--description")+1])
        self.assertNotIn("--allow-cpu-training",args)
        self.assertNotIn("--cpu-training-justification",args)
        self.assertIn("--no-auto-requeue",args)
        self.assertEqual(args.count("--ram-resource-family"),1)
        self.assertEqual(args[args.index("--ram-resource-family")+1],
                         "sensing-compressibility/simbench-l0/physical-degree-validation-4g")
        self.assertEqual([args[args.index(s)+1] for s in ("--cpu","--ram-mb","--allowed-node")],["1","4096",NODE])
        self.assertEqual([m["name"] for m in c.package(W)[1]],[W.NAME+".py",W.degree.__name__+".py"])
        for w,group in ((c.simbench,GROUP),(W,"placement"),(c.degree,GROUP),(W,c.degree.SHARD)):
            with self.assertRaises(ValueError):
                c.descriptor(w,group,NODE)

    def test_each_case_and_original_decision_is_mandatory(self):
        old=c.read
        for path,key,value in ((c.path(c.simbench,"placement","main"),"main","PASS"),
                (c.path(c.simbench,"placement","independent"),"task_id","t46058"),
                (c.path(c.simbench,"placement","first_copy"),"original_exit_token_matches",False),
                (c.SIM_MAIN,"state","UNREVIEWED"),(c.SIM_INDEPENDENT,"scientific_acceptance",False)):
            def changed(p):
                row=old(p)
                if p==path:
                    row[key]=value
                return row
            with patch.object(c,"read",side_effect=changed),self.assertRaises(ValueError):
                c.require_simbench_degree()

    def test_node_declarations_and_storage_bound(self):
        item=dict(node=NODE,family=W.CASE,group=GROUP)
        inputs=c.dependencies(W)
        self.assertEqual(len(inputs),23)
        self.assertEqual(inputs["truth"]["read_phase"],"downstream_scoring_after_prediction")
        self.assertEqual(inputs["placement_complete"]["existing_observed_size"],6337)
        self.assertEqual(inputs["primary_complete"]["existing_observed_size"],26558)
        probe=c.node_source(W,GROUP)
        compile(probe,"<degree validation admission>","exec")
        self.assertIn("service,shared=worker.load_modules()",probe)
        self.assertIn("declared=adapter.source_inputs(service)",probe)
        self.assertIn("available_output_bytes=available_output_bytes,numerical_sources=numerical_sources",probe)
        self.assertNotIn("scoring_truth(",probe)
        self.assertNotIn("load_case(",probe)
        self.assertGreater(c.SIM_OUTPUT_MIN,16*3514*1942*8)
        facts=dict(state="NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY",case=W.CASE,node=NODE,uid=1004,gid=1008,
                   runtime=W.RUNTIME,resource_ready=True,arrays_read=False,scientific_execution=False,
                   capacity_reserved=False,available_output_bytes=c.SIM_OUTPUT_MIN,
                   numerical_sources={k:str(c.sim_service.NUMERICAL_SNAPSHOT/"scripts/revision"/(v+".py"))
                                      for k,v in c.sim_service.MODULE_NAMES.items()},
                   inputs=[dict(role=k,path=r["path"],bytes=r.get("existing_observed_size",r["max_bytes"]),ready=True)
                           for k,r in inputs.items()])
        c.check_admission(item,inputs,facts)
        for bad in (dict(numerical_sources={}),dict(available_output_bytes=c.SIM_OUTPUT_MIN-1),
                    dict(resource_ready=False),dict(arrays_read=True)):
            with self.assertRaises(RuntimeError):
                c.check_admission(item,inputs,dict(facts,**bad))

    def test_original_terminal_and_first_copy_only(self):
        with patch.object(c,"require_simbench_degree"):
            item=c.descriptor(W,GROUP,NODE)
        receipt=dict(item,state=c.c.original.SUBMITTED,task_id=TASK,result_sync=False,scientific_acceptance=False)
        row=dict(item,id=TASK,protect_from_auto_eviction=True,skip_launch_staging=True,est_vram_mb=0,
                 status="running",started_at=1,dispatch_attempt_count=3,exit_status_token="synthetic",
                 exit_status_path="/tmp/scheduleurm_exit_"+TASK+"_fixture",log_path="/tmp/sched_"+TASK+".log")
        for change in (dict(ram_mb=512),dict(ram_resource_family=None),dict(ram_resource_family="other")):
            with self.assertRaisesRegex(RuntimeError,"resource family"):
                c.match(W,dict(row,**change),item,TASK)
        body=c.compact(report()).encode()
        capture=dict(task_id=TASK,node=NODE,original_exit_code=0,original_exit_token_matches=True,
                     state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY",remote_path=item["output"]+"/complete.json",
                     bytes=len(body),data_base64=base64.b64encode(body).decode())
        with patch.object(c,"require_simbench_degree"),patch.object(c,"read",return_value=receipt), \
             patch.object(c.records,"exact_queue_records",return_value={TASK:row}),patch.object(c,"save") as saved, \
             patch.object(c.access,"KeyObservationSession") as session,patch.object(c.c.protocol,"keys",return_value={}), \
             patch.object(Path,"exists",return_value=False),patch.object(Path,"mkdir"), \
             patch.object(Path,"open") as new,patch.object(Path,"read_bytes",return_value=body):
            self.assertEqual(c.collect(W,GROUP)["state"],c.c.original.NOT_TERMINAL)
            session.assert_not_called()
            row.update(status="done",exit_code=0,finished_at=31)
            node=session.return_value.__enter__.return_value.node
            node.return_value=SimpleNamespace(returncode=0,stdout=json.dumps(capture),stderr="")
            first=c.collect(W,GROUP)
            node.assert_called_once()
            new.assert_called_once_with("xb")
            new.return_value.__enter__.return_value.write.assert_called_once_with(body)
            self.assertEqual(first["original_bytes"],len(body))
            self.assertEqual(first["ram_resource_family"],c.SIM_RAM_FAMILY)
            self.assertEqual((first["submitted_ram_mb"],first["queue_ram_mb"]),(4096,4096))
            self.assertFalse(first["scientific_acceptance"])
            self.assertEqual(saved.call_args.args[2],"first_copy")
            capture["original_exit_token_matches"]=False
            node.return_value=SimpleNamespace(returncode=0,stdout=json.dumps(capture),stderr="")
            with self.assertRaisesRegex(RuntimeError,"original exit"):
                c.collect(W,GROUP)
            new.assert_called_once()


if __name__=="__main__":
    unittest.main()
