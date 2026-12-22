"""Exercise the EEA parameter-join boundary without installing, dispatching or scoring."""
import json
from pathlib import Path
import shlex
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_stage2_training_controls_once_20261213_r1 as c

W=c.eea_join
PARTIAL="logs/stage2_eea_controls_first18_decisions_20261213_1549_r1.json"


def synthetic():
    files={c.JOIN_DECISIONS:{"main":["a"],"independent":["b"]}}
    rows=[]
    for i,g in enumerate(W.KEYS):
        w=c.degree if g==c.degree.SHARD else c.remaining
        t,node=("t46070","node005") if w is c.degree else (f"t{98000+i}","node002")
        rc=dict(task_id=t,node=node,group=g)
        files[c.path(w,g,"receipt")]=rc
        original=f"logs/{w.NAME}_originals/{w.CASE}/{g}/complete.json"
        item=dict(rc,original=original,original_bytes=3697,original_exit_code=0)
        files[c.path(w,g,"first_copy")]=dict(item,first_copy_bytes_compared=True,original_exit_token_matches=True)
        rows.append(dict(item,selected_lambda=0.0001 if w is c.degree else 0.01))
    files["a"]=dict(main="PASS_TRAINING_CALIBRATION_ONLY",controls=rows)
    files["b"]=dict(independent="PASS_TRAINING_CALIBRATION_ONLY",results=[dict(r) for r in reversed(rows)])
    return files


class JoinControl(unittest.TestCase):
    def test_real_partial_index_never_releases(self):
        real=c.read
        with patch.object(c,"read",side_effect=lambda p:real(PARTIAL if p==c.JOIN_DECISIONS else p)), \
                patch.object(c.access,"KeyObservationSession",side_effect=AssertionError), \
                patch.object(c,"save",side_effect=AssertionError),self.assertRaisesRegex(ValueError,"36 distinct"):
            c.install(W)

    def test_full_synthetic_ownership_and_cli_projection(self):
        records=synthetic()
        real=c.read
        with patch.object(c,"read",side_effect=lambda p:records[p] if p in records and
                          p!=c.path(c.degree,c.degree.SHARD,"first_copy") else real(p)):
            item=c.descriptor(W,W.GROUP,"node002")
        argv=shlex.split(item["cmd"])
        bound=json.loads(argv[argv.index("--binding")+1])
        self.assertEqual(bound["owners"],item["control_owners"])
        self.assertEqual(len(item["control_parameters"]),36)
        self.assertEqual(item["output"],W.expected("t99900","node002")["output"])
        self.assertEqual(item["control_parameters"][W.KEYS[0]],0.01)
        self.assertEqual(item["control_parameters"][c.degree.SHARD],0.0001)
        self.assertTrue(item["no_auto_requeue"])
        self.assertLess(len(subprocess.list2cmdline(c.c.arguments(item))),8191)
        self.assertEqual(c.package(W)[1][1]["name"],W.join.__name__+".py")
        self.assertEqual(len(c.dependencies(W)),67)
        src=c.node_source(W,W.GROUP)
        compile(src,"join","exec")
        self.assertIn("worker.source_inputs(worker.load_modules().calibration)",src)
        self.assertIn("adapter=worker.join",src)

    def test_admission_checks_accepted_sizes_before_dispatch(self):
        item=dict(family=W.CASE,group=W.GROUP,node="node002",
                  control_owners={c.degree.SHARD:["t46070","node005",3697],
                                  "physical_only_QR_k0103":["t46082","node003",4462]})
        inputs=c.dependencies(W)
        rows={k:dict(role=k,path=v["path"],ready=True,bytes=v.get("existing_observed_size",4462))
              for k,v in inputs.items()}
        facts=dict(state="NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY",node=item["node"],case=W.CASE,
                   uid=1004,gid=1008,runtime=dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1"),
                   arrays_read=False,scientific_execution=False,capacity_reserved=False,resource_ready=True,
                   inputs=list(rows.values()))
        c.check_admission(item,inputs,facts)
        rows["physical_only_QR_k0103"]["bytes"]-=1
        with self.assertRaisesRegex(RuntimeError,"accepted EEA calibration size differs: physical_only_QR_k0103"):
            c.check_admission(item,inputs,facts)

    def test_wrong_owner_lambda_or_duplicate(self):
        for field,changed in (("task_id","t99999"),("selected_lambda",1.),("original_bytes",4000)):
            f=synthetic()
            f["b"]["results"][0][field]=changed
            with patch.object(c,"read",side_effect=f.__getitem__),self.assertRaisesRegex(ValueError,"parameter differs"):
                c.accepted_controls(f[c.JOIN_DECISIONS])
        f=synthetic()
        f["a"]["controls"].append(f["a"]["controls"][0])
        with patch.object(c,"read",side_effect=f.__getitem__),self.assertRaisesRegex(ValueError,"duplicate"):
            c.accepted_controls(f[c.JOIN_DECISIONS])


if __name__=="__main__":
    unittest.main()
