"""Synthetic owner maps and daily publications only; no original experiment files."""
import unittest

import numpy as np

from scripts.revision import stage2_epa_position_daily_join_20261213_r1 as daily
from scripts.revision import stage2_epa_placement_fault_four_cells_20261213_r1 as cells
from scripts.revision import stage2_epa_placement_fault_shards_20261213_r1 as shards
from scripts.revision.stage2_epa_placement_fault_expansion_20261213_r1 import build_expansion
from tests.test_stage2_epa_placement_fault_expansion_20261213_r1 import synthetic


def fixture(case):
    args = synthetic(case)
    m = build_expansion(**args)
    grid = cells.GRID[case]
    totals = np.array(cells.TOTALS[case])
    n = totals//365 + (np.arange(365)[:,None]<totals%365)
    day = np.arange("2022-01-01","2023-01-01",dtype="datetime64[D]").astype("datetime64[us]").astype(np.int64)
    def arrays(width,value):
        return dict(day_start_us=day.copy(),valid_count=np.tile(n,(1,width//2)),
                    model_sse=np.full((365,width),float(value)))
    def normal(k):
        return m["normal"][f"{case}/{cells.PRIMARY}/k{k}"]
    ledger = [[case,daily.METHOD,k,v,"available",normal(k)["daily_columns"][v]] for k in grid for v in cells.VIEWS]
    primary = (normal(grid[0])["source_directory"],dict(scheduler_task_id="t30919",ledger_rows=ledger,
               future_read=False), arrays(88,1))
    control = m["normal"][f"{case}/physical_degree/k{grid[0]}"]
    controls = (control["source_directory"],dict(scheduler_task_id=control["task"],case=case,
                future_read=False,shard="deterministic"),args["control_columns"],arrays(len(args["control_columns"]),2))
    pilot = args["pilot"]
    cols = [dict(column=i,owner_key=o["owner_key"],view=v) for o in args["pilot_owners"]
            for i,v in zip(o["daily_columns"],cells.VIEWS)]
    pilots = (pilot["output"],pilot,cols,arrays(len(cols),4))
    groups = {}
    for key,ref in m["owners"].items():
        if ref["source"]!="primary":
            continue
        _,budget,priority,rate,method = key.split("/")
        k = int(budget[1:])
        old = k==grid[-1] and priority in ("random00","leverage")
        if old:
            ref["source_directory"] = "/historic"
            if grid[-1]==63:
                priority = "uniform_random_fixed_count" if priority=="random00" else "highest_training_leverage"
            key = priority+"/"+rate+"/"+method
        columns = groups.setdefault(ref["source_directory"],[])
        for v in cells.VIEWS:
            ref["daily_columns"][v] = len(columns)
            columns.append(dict(column=len(columns),case=case,method=method,original_budget=k,view=v,
                                owner_key=key,normal_daily_column=normal(k)["daily_columns"][v]))
    sources = []
    for directory,columns in groups.items():
        task = ("t38209" if grid[-1]==63 else "t38232") if directory=="/historic" else "synthetic-block"
        sources.append((directory,dict(case=case,scheduler_task_id=task,future_read=False),columns,arrays(len(columns),3)))
    pieces = []
    for piece in shards.partition(m,{k:12 for k,v in m["new_by_budget"].items() if v}):
        records = [dict(m["owners"][key],daily_columns=[2*i,2*i+1],
                        totals={v:dict(valid_count=total,model_sse=5*365.) for v,total in zip(cells.VIEWS,totals)})
                   for i,key in enumerate(piece["keys"])]
        pieces.append((piece,arrays(2*len(records),5),records))
    return dict(mapping=m,normal_primary=primary,controls=controls,primary_sources=sources,pilot=pilots,
                new_shards=pieces,cells=cells,shards=shards)


class Join(unittest.TestCase):
    def test_direct_columns_to_existing_assembler(self):
        for case in cells.GRID:
            data = fixture(case)
            data["new_shards"] = reversed(data["new_shards"])
            results = daily.join(**data)
            self.assertIs(results[0],data["mapping"])
            self.assertEqual("physical_only_QR" in results[0]["unavailable"],case=="L2__full_training")
            rows = cells.assemble(*results)
            # Even priorities use the pilot, odd priorities a new direct owner.
            r, = [r for r in rows if r["arm"]=="physical_degree" and r["budget"]==cells.GRID[case][5]
                  and r["family"]=="random" and r["percent"]==5]
            self.assertTrue(np.all(r["cf"]==(50*4+49*5)/99))
            self.assertTrue(np.all(r["mf"]==3))
            for row in rows:
                if row["structural"]:
                    self.assertTrue(np.array_equal(row["mf"],row["cf"]))

    def test_days_and_truth_counts_even_at_unchanged_totals(self):
        d = fixture("L1__full_training")
        arrays = d["pilot"][3]
        arrays["day_start_us"][[0,1]] = arrays["day_start_us"][[1,0]]
        with self.assertRaisesRegex(ValueError,"GMT"):
            daily.join(**d)
        arrays["day_start_us"].sort()
        arrays["valid_count"][:2,0] += [1,-1]
        with self.assertRaisesRegex(ValueError,"daily target"):
            daily.join(**d)

    def test_old_owner_and_unresolved_batch(self):
        d = fixture("L2__full_training")
        pilot, = [s for s in d["primary_sources"] if s[0]=="/historic"]
        pilot[2][0]["owner_key"] = "wrong"
        with self.assertRaisesRegex(ValueError,"primary owner"):
            daily.join(**d)
        d["primary_sources"].remove(pilot)
        with self.assertRaisesRegex(ValueError,"missing primary"):
            daily.join(**d)

    def test_shard_assignment_totals_and_weight(self):
        d = fixture("L1__full_training")
        pieces = d["new_shards"]
        pieces.append(pieces[0])
        with self.assertRaisesRegex(ValueError,"duplicate"):
            daily.join(**d)
        pieces.pop()
        pieces[0][1]["model_sse"][0,0] += 1.
        with self.assertRaisesRegex(ValueError,"SSE total"):
            daily.join(**d)
        pieces.pop(0)
        with self.assertRaisesRegex(ValueError,"missing direct"):
            daily.join(**d)
        d["mapping"]["ledger"][0]["weight_denominator"] = 1
        with self.assertRaisesRegex(ValueError,"weight"):
            daily.join(**d)
