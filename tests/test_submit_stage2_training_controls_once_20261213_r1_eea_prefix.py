"""Exercise the recorded 4096 -> 512 estimate and the pre-collection stop with no live calls."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_stage2_training_controls_once_20261213_r1 as c

W=c.remaining
GAP=c.read("logs/stage2_eea_t46092_prefix_precollection_20261213_1549_r1.json")


def fixture(i):
    identity=GAP["prior_records"][i]
    item=c.descriptor(W,identity["group"],identity["node"])
    row=dict(item,**GAP["queue"][i],protect_from_auto_eviction=True,skip_launch_staging=True,est_vram_mb=0,
             dispatch_attempt_count=1,exit_status_path="/tmp/scheduleurm_exit_"+identity["id"]+"_synthetic",
             exit_status_token="synthetic",log_path="/tmp/sched_"+identity["id"]+".log")
    return item,row


class EeaEstimate(unittest.TestCase):
    def test_four_recorded_estimates_no_resource_rewrite(self):
        for i in range(4):
            item,row=fixture(i)
            state=c.match(W,row,item,row["id"])
            self.assertEqual((state["submitted_ram_mb"],state["queue_ram_mb"],state["estimate_update"]["observed_mb"]),
                             (4096,512,159))
            self.assertEqual(item["ram_mb"],4096)

    def test_changed_memory_or_identity_never_accepted(self):
        item,row=fixture(0)
        change=row["last_resource_estimate_update"]
        for patch_row in (dict(ram_resource_family="different"),dict(node="node004"),dict(no_auto_requeue=False),
                          dict(signature="other"),dict(ram_mb_explicit=False),dict(cpu_cores=2)):
            with self.assertRaises(RuntimeError):
                c.match(W,dict(row,**patch_row),item,row["id"])
        for delta in (dict(sample_count=1),dict(evidence_scope="project"),dict(ts=row["started_at"]+1),
                      dict(new_ram_mb=500),dict(observed_mb=450),dict(old_ram_mb=512)):
            with self.assertRaises(RuntimeError):
                c.match(W,dict(row,last_resource_estimate_update=dict(change,**delta)),item,row["id"])
        with self.assertRaises(RuntimeError):
            c.match(c.degree,row,item,row["id"])

    def test_prefix_excludes_all_explicit_families(self):
        item,row=fixture(0)
        for key in ("ram_resource_family","resource_family","resource_class"):
            with self.assertRaisesRegex(RuntimeError,"prefix estimate"):
                c.match(W,dict(row,**{key:"explicit"}),item,row["id"])
        self.assertEqual(c.match(W,dict(row,resource_family=None,resource_class=None),item,row["id"])["queue_ram_mb"],512)

    def test_first_readback_only_after_original_local_stop(self):
        item,row=fixture(0)
        group=item["group"]
        exists=Path.exists
        def before_first(p):
            if p.name.startswith(W.NAME+"."+group+"."):
                return p==c.path(W,group,"collect.disposition")
            return False if p.name==group and p.parent.name==W.CASE else exists(p)
        with patch.object(Path,"exists",before_first),patch.object(c,"save") as save, \
                patch.object(c.records,"exact_queue_records",return_value={row["id"]:row}), \
                patch.object(c.c.protocol,"keys",return_value={}), \
                patch.object(c.access,"KeyObservationSession",side_effect=TimeoutError) as session:
            with self.assertRaisesRegex(RuntimeError,"original collection disposition"):
                c.collect(W,group)
            with self.assertRaises(ValueError):
                c.collect(W,"physical_degree_k0044",first_t46092=True)
            with patch.object(Path,"exists",lambda p:p==c.path(W,group,"readback_intent") or before_first(p)):
                with self.assertRaises(RuntimeError):
                    c.collect(W,group,first_t46092=True)
            row["finished_at"]+=1
            with self.assertRaisesRegex(ValueError,"terminal or estimate"):
                c.collect(W,group,first_t46092=True)
            row["finished_at"]-=1
            save.assert_not_called()
            session.assert_not_called()
            with self.assertRaises(TimeoutError):
                c.collect(W,group,first_t46092=True)
            session.assert_called_once()
            save.assert_called_once()
            self.assertEqual(save.call_args.args[:3],(W,group,"readback_intent"))


if __name__=="__main__":
    unittest.main()
