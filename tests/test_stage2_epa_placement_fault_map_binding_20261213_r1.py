"""Synthetic acceptance packets only. No pilot, verifier, queue, stored array or real record."""
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import stage2_epa_placement_fault_map_binding_20261213_r1 as b
from tests.test_stage2_epa_placement_fault_check_20261213_r1 import pilot
from tests.test_stage2_epa_placement_fault_expansion_inputs_20261213_r1 import fixture


c = b.check
L1,L2 = b.inputs.CASES


def sample(case):
    cfg = b.inputs.CASES[case]
    pid,node = cfg["pilot"],cfg["node"]
    tid = "t900009" if case==L1 else "t900010"
    spec,accepted = fixture(case)
    spec.update(priorities=["random00","leverage"],nominal_percent=[5,10,20,30])
    row = spec["cases"][case]
    row.update(primary_fault=dict(task="t38238" if case==L1 else "t42273"),
               controls=["physical_degree","spatial_coverage"]+(["physical_only_QR"] if case==L1 else []),
               failed_counts=[2,3,5,7] if case==L1 else [5,10,19,29])
    req = dict(pilot(case),task_id=pid,node=node)
    d = req["expected"]
    d.update(scheduler_task_id=pid,node=node,controls=row["controls"],priorities=spec["priorities"],
             nominal_percent=spec["nominal_percent"],failed_counts=row["failed_counts"],
             realized_fractions=[n/row["budget"] for n in row["failed_counts"]],
             source_tasks={key:v["task"] for key,v in c.pilot.w._references(case,spec).items()},
             json_outputs=[key+".json" for key in c.w.verify.TABLES])
    d["artifacts"] = {"day_start_us.npy":dict(shape=[365],dtype="int64")}
    for key in ("valid_count",*c.w.verify.LOSSES,*c.w.verify.DIFFS):
        width = d["paired_columns"] if key in c.w.verify.DIFFS else d["daily_columns"]
        d["artifacts"][key+".npy"] = dict(shape=[365,width],dtype="int64" if key=="valid_count" else "float64")
    rec = dict(c.descriptor(req),state=c.c.original.SUBMITTED,task_id=tid,result_sync=False,scientific_acceptance=False)
    source = f"{c.BASE}_originals/{case}/complete.json"
    copied = dict(state="STORED_CHECK_FIRST_COPY_PENDING_ACCEPTANCE",task_id=tid,pilot_task_id=pid,node=node,
                  case=case,original=source,original_bytes=1800,original_exit_code=0,original_exit_token_matches=True,
                  first_copy_bytes_compared=True,scientific_acceptance=False)
    report = dict(c.w.specification(req)["expected_complete"],scheduler_task_id=tid,elapsed_seconds=12.,
                  worker_peak_rss_KiB=32048,diagnostic_maxima=dict(maximum_normalized_backward_error=1e-14,
                  maximum_conservative_forward_error_bound=1e-8),nominal_point_directions={
                      key:dict(positive=0,negative=d["paired_columns"],zero=0)
                      for key in ("position_gain","degradation_difference")})
    data = {c.path(case,"receipt"):rec,c.path(case,"first_copy"):copied,
            c.path(case,"collect.disposition"):dict(copied),source:report}
    for role in ("main","independent"):
        data[f"{c.pilot.BASE}.{case}.{role}_acceptance.json"] = dict(case=case,pilot_task_id=pid,
            verification_task_id=tid,pilot_original=f"{c.pilot.BASE}_originals/{case}/complete.json",
            verification_original=source,**{role:b.PASS})
    return spec,accepted,req,data


def bind(case,spec,accepted,req,data):
    # The existing reviewed pilot reader returns its already-bound request.
    with patch.object(c,"read",side_effect=data.__getitem__),patch.object(c,"reviewed",return_value=spec), \
         patch.object(c,"original",return_value=req),patch.object(b.joint,"accepted_bindings",return_value=(accepted,b"")):
        return b.request(case)


class Handoff(TestCase):
    def test_separate_cases_no_favorable_direction_required(self):
        for case in (L1,L2):
            package = bind(case,*sample(case))
            self.assertEqual(set(package),{"spec","accepted_inputs","original","checked","main","independent"})
            self.assertEqual(package["checked"]["task_id"],b.inputs.CASES[case]["pilot"])
            self.assertEqual(package["main"]["verification_task_id"],package["checked"]["scheduler_task_id"])

    def test_decisions_not_transferable(self):
        for role,key,value in (("main","main","PASS"),("independent","independent","PENDING"),
                               ("main","case",L2),("independent","verification_task_id","t900010"),
                               ("main","pilot_original","other.json")):
            args = sample(L1)
            args[-1][f"{c.pilot.BASE}.{L1}.{role}_acceptance.json"][key] = value
            with self.assertRaisesRegex(ValueError,"decision"):
                bind(L1,*args)

    def test_wrong_exit_or_summary(self):
        args = sample(L2)
        data = args[-1]
        for label in ("first_copy","collect.disposition"):
            data[c.path(L2,label)]["original_exit_code"] = 1
        with self.assertRaisesRegex(ValueError,"exit"):
            bind(L2,*args)
        args = sample(L2)
        report = args[-1][f"{c.BASE}_originals/{L2}/complete.json"]
        report["nominal_point_directions"]["position_gain"]["negative"] -= 1
        with self.assertRaisesRegex(ValueError,"directions"):
            bind(L2,*args)

    def test_mixed_join_or_substituted_pilot(self):
        args = sample(L1)
        args[1]["inputs"]["l1_fault"]["task_id"] = "t44730"
        with self.assertRaisesRegex(ValueError,"accepted source"):
            bind(L1,*args)
        args = sample(L1)
        args[2]["expected"]["elapsed_seconds"] += 1
        with self.assertRaisesRegex(ValueError,"receipt"):
            bind(L1,*args)
