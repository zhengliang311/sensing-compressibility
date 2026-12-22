"""Synthetic metadata only. Neither results nor original arrays are opened."""
from collections import Counter
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

import numpy as np

from scripts.revision import stage2_epa_placement_fault_expansion_20261213_r1 as x
from scripts.revision import stage2_epa_placement_fault_inputs_20261213_r1 as pairs
from scripts.revision import stage2_epa_matched_placement_scoring_20261115_r1 as placement
from scripts.revision.stage2_epa_persistent_fault_inputs_20261125_r1 import persistent_fault_design


def synthetic(case):
    spec = json.loads((Path(__file__).resolve().parents[1]/"configs"/
                       "stage2_epa_placement_fault_pilot_binding_20261213_r1.json").read_bytes())["worker_spec"]
    cfg = spec["cases"][case]
    axis, src = list(range(cfg["K"])), cfg["primary_fault"]
    orders = {arm:axis[i:]+axis[:i] for i,arm in enumerate((x.PRIMARY,*cfg["controls"]))}
    ledger = [r for r in placement.build_ledger(case,orders) if r["order_name"] in placement.DETERMINISTIC]
    columns = []
    for row in ledger:
        if row["status"]=="computed":
            row["daily_columns"] = {}
            for v in x.VIEWS:
                row["daily_columns"][v]=len(columns)
                columns.append(dict(coordinate_key=row["coordinate_key"],view=v))

    # Repeated priorities create exact aliases across random draws and deterministic stress.
    priorities = {f"random{i:02d}":(axis if i%2==0 else axis[::-1]) for i in range(99)}
    priorities["leverage"] = [1,3,0,2]+axis[4:]
    ids = [str(10000+i) for i in range(cfg["N"])]
    ranking = list(range(cfg["N"]))
    sentinels = ranking[len(axis):]
    plan = dict(case=case,physical_ids=ids,complete_training_ranking=ranking,fixed_sentinel_rows=sentinels,
                full_candidate_priorities=priorities,owners={},ledger=[],future_read=False)
    joined = dict(normal_references=[],nominal_coordinates=[],future_read=False)
    primary = []
    seen, fault_columns = {}, []
    for k in placement.CASES[case]["budgets"]:
        normal = {}
        for v in x.VIEWS:
            normal[v]=len(primary)
            joined["normal_references"].append(dict(original_budget=k,method=x.METHOD,view=v,
                source_task="t30919",source_directory=spec["data_root"]+"/"+spec["normal_primary"]["directory"],
                source_column=len(primary)))
            primary.append([case,x.METHOD,k,v,"available",len(primary)])
        for p in ("random00","leverage",*(f"random{i:02d}" for i in range(1,99))):
            for rate in (5,10,20,30):
                key = f"{case}/k{k:04d}/{p}/p{rate}/sample_lmmse"
                lost = [i for i in priorities[p] if i<k][:(k*rate+99)//100]
                ident = (k,tuple(sorted(lost)))
                if ident not in seen:
                    directory = spec["data_root"]+"/"+src["directory"] if k==cfg["budget"] else "/synthetic"
                    start = len(fault_columns) if k==cfg["budget"] else 2*len(seen)
                    seen[ident] = key,directory,[start,start+1]
                    plan["owners"][key] = dict(owner_key=key,case=case,original_budget=k,method=x.METHOD,
                        source_directory=directory,failed_physical_ids=sorted(ids[i] for i in lost),
                        **{src["owner_field"]:src["owner_group"]})
                    if k==cfg["budget"]:
                        for v in x.VIEWS:
                            fault_columns.append(dict(case=case,column=len(fault_columns),owner_key=key,view=v,
                                original_budget=k,method=x.METHOD,normal_daily_column=normal[v]))
                owner,folder,cols = seen[ident]
                record = dict(case=case,original_budget=k,method=x.METHOD,coordinate_key=key,
                    nominal_percent=rate,failed_count=len(lost),owner_key=owner,weight_numerator=1,
                    family="random" if p!="leverage" else "leverage",replicate=int(p[6:]) if p!="leverage" else None,
                    weight_denominator=99 if p!="leverage" else 1)
                plan["ledger"].append(record)
                joined["nominal_coordinates"].append(dict(record,source_directory=folder,source_daily_columns=cols))
    fault_columns.extend([dict(owner_key="other") for _ in range(src["source_columns"]-len(fault_columns))])
    binding = SimpleNamespace(physical_ids=np.asarray(ids),complete_ranking=np.asarray(ranking),
                              sentinel_rows=np.asarray(sentinels))
    old, paired = pairs.pair_pilot(spec,case,binding,orders,plan,fault_columns,primary,ledger,columns,persistent_fault_design)
    records = [dict(r,daily_columns=[2*i,2*i+1]) for i,r in enumerate(old)]
    tasks = {key:cfg[key]["task"] for key in ("placement","normal_controls","priority_plan","primary_fault")}
    pilot = dict(scheduler_task_id="synthetic",schema=spec["schema"],case=case,method=x.METHOD,
                 valid_counts=cfg["valid_counts"],source_tasks=dict(tasks,normal_primary="t30919"),
                 controls=cfg["controls"],original_budget=cfg["budget"],output=spec["data_root"]+"/"+spec["schema"]+"/"+case,
                 computed_owner_coordinates=len(old),nominal_conditions=len(paired),future_read=False)
    return dict(case=case,spec=spec,orders=orders,plan=plan,joined=joined,control_ledger=ledger,
                control_columns=columns,pilot=pilot,pilot_pairs=paired,pilot_owners=records)


class Expansion(unittest.TestCase):
    def test_both_grids_ownership_and_weights(self):
        for case,arms,pilot in (("L1__full_training",3,23),("L2__full_training",2,94)):
            result=x.build_expansion(**synthetic(case))
            rows, owners = result["ledger"], result["owners"]
            self.assertEqual(len({r["control_key"] for r in rows}),arms*11*400)
            self.assertEqual(result["nominal_contrasts"],arms*320)
            self.assertEqual(result["structural_full_set_contrasts"],arms*32)
            self.assertEqual(any(r["arm"]==x.QR for r in rows),arms==3)
            self.assertEqual(x.QR in result["unavailable"],arms==2)
            tasks = [k for group in result["new_by_budget"].values() for k in group]
            self.assertEqual(Counter(tasks),Counter(k for k,o in owners.items() if o["source"]=="new"))
            self.assertEqual(set(owners),{r[f] for r in rows for f in ("primary_fault_owner","control_fault_owner")})
            weights=Counter()
            for r in rows:
                group = r["arm"],r["original_budget"],r["nominal_percent"],r["priority"]=="leverage"
                weights[group]+=r["weight_numerator"]
                self.assertEqual(r["weight_denominator"],1 if group[-1] else 99)
                if r["full_set_alias"]:
                    self.assertEqual(r["primary_fault_owner"],r["control_fault_owner"])
                    self.assertEqual(result["normal"][r["primary_normal"]],result["normal"][r["control_normal"]])
                if r["original_budget"]==pilot and r["priority"] in ("random00","random02","leverage"):
                    self.assertEqual(owners[r["control_fault_owner"]]["source"],"placement_pilot")
            self.assertEqual(len(weights),arms*11*8)
            self.assertTrue(all(v==(1 if k[-1] else 99) for k,v in weights.items()))

    def test_no_survivor_only_merges(self):
        panel=x.build_expansion(**synthetic("L1__full_training"))
        a,b = [r["control_fault_owner"] for r in panel["ledger"] if r["original_budget"]==2
               and r["nominal_percent"]==5 and r["priority"]=="leverage" and r["arm"]!=x.QR]
        self.assertNotEqual(a,b)
        self.assertEqual(panel["owners"][a]["survivors"],panel["owners"][b]["survivors"])
        self.assertTrue(any({a,b}.issubset(g["owner_keys"]) for g in panel["same_survivors_only_not_reused"]))

    def test_no_missing_pilot_or_weight_changes(self):
        data=synthetic("L2__full_training")
        first=data["joined"]["nominal_coordinates"][0]
        first["weight_denominator"]=1
        with self.assertRaisesRegex(ValueError,"weight"):
            x.build_expansion(**data)
        first["weight_denominator"]=99
        data["pilot_pairs"][0]["control_fault_owner"]="another budget"
        with self.assertRaisesRegex(ValueError,"pilot four-cell"):
            x.build_expansion(**data)

    def test_accepted_column_order_and_normal_sources(self):
        for case in x.GRID:
            data=synthetic(case)
            result=x.build_expansion(**data)
            self.assertEqual(result["pilot_source_tasks"],data["pilot"]["source_tasks"])
            for key,ref in result["normal"].items():
                source = ("normal_primary" if ref["task"]=="t30919" else "normal_controls")
                if source=="normal_primary":
                    directory=data["spec"][source]["directory"]
                else:
                    directory=data["spec"]["cases"][case][source]["directory"]
                self.assertEqual(ref["source_directory"],data["spec"]["data_root"]+"/"+directory,key)
            data["pilot_owners"][0]["daily_columns"].reverse()
            with self.assertRaisesRegex(ValueError,"pilot daily column order"):
                x.build_expansion(**data)
