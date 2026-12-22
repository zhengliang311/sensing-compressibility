"""Synthetic identities only; no original files, arrays, compute or submissions."""
import unittest

from scripts.revision import stage2_epa_placement_fault_expansion_inputs_20261213_r1 as x


def fixture(case):
    c = x.CASES[case]
    cfg = dict(budget=c["budget"])
    for k, folder in (("priority_plan",c["plan"]+"/"+case+"/owner_plan"),
                      ("placement",x.PLACEMENT+"/"+case),
                      ("normal_controls",x.NORMAL+"/"+case+"/deterministic")):
        cfg[k] = dict(task=c[k],directory=folder)
    spec = dict(schema=x.PILOT,data_root=str(x.DATA),cases={case:cfg},future_read=False,
                normal_primary=dict(task="t30919",directory=x.NORMAL_BASE))
    binding = dict(schema="stage2_epa_joint792_inference_20261205_r1_inputs",inputs={
        "normal":dict(task_id="t30919",source_directory=str(x.DATA/x.NORMAL_BASE)),
        case[:2].lower()+"_fault":dict(task_id=c["joined"],source_directory=str(x.DATA/c["join"]/case))})
    return spec,binding


class Metadata(unittest.TestCase):
    def test_fixed_json_sets(self):
        for case, tasks in (("L1__full_training",{"t38233","t39084","t30955","t30957","t46055"}),
                            ("L2__full_training",{"t39085","t44730","t30956","t30958","t46056"})):
            files = x.source_inputs(case,*fixture(case))
            self.assertEqual({v["task_id"] for v in files.values()},tasks)
            self.assertEqual(len({v["path"] for v in files.values()}),12)
            self.assertTrue(all(v["path"].endswith(".json") and case in v["path"] for v in files.values()))
            self.assertTrue(files["joined.nominal_owner_join"]["path"].endswith("/nominal_owner_join.json"))
            self.assertTrue(files["normal_controls.columns"]["path"].endswith("/deterministic/columns.json"))

    def test_wrong_original_join_or_pilot_alone_cannot_supply_acceptance(self):
        case="L1__full_training"
        spec, accepted = fixture(case)
        accepted["inputs"]["l1_fault"]["task_id"]="t44730"
        with self.assertRaisesRegex(ValueError,"accepted source"):
            x.source_inputs(case,spec,accepted)
        with self.assertRaisesRegex(ValueError,"verification identities"):
            x._decisions(case,{}, {}, {}, dict(scheduler_task_id="t46055"))

    def test_join_matches_by_key_not_batch_order(self):
        case="L2__full_training"
        owners={str(i):dict(source_directory="batch") for i in range(7798)}
        ledger=[dict(coordinate_key=str(i),owner_key=str(i%7798),weight_denominator=99) for i in range(8800)]
        plan=dict(case=case,schema=x.CASES[case]["plan"],future_read=False,owners=owners,
                  ledger=ledger,all_random_replicates_retained=99)
        joined=dict(future_read=False,normal_references=[{}]*44,
                    nominal_coordinates=[dict(r,source_directory="batch") for r in reversed(ledger)])
        x._join(case,plan,joined)
        joined["nominal_coordinates"][0]["weight_denominator"]=1
        with self.assertRaisesRegex(ValueError,"nominal coordinate"):
            x._join(case,plan,joined)
