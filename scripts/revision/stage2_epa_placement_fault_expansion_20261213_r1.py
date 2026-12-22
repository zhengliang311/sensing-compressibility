"""In-memory §4.2 deterministic EPA placement/outage task map, one case at a time.

Inputs are the reviewed pilot spec, placement.bind_orders result, the original
owner_plan.json, nominal_owner_join.json, deterministic ledger/columns and that
case's accepted pilot complete/owner_records/pairs. The caller binds the source
files and pilot decisions. No fitting, scoring, random generation, I/O or release.
"""
from collections import Counter, defaultdict


PRIMARY = "multilayer_informed_primary"
QR = "physical_only_QR"
METHOD = "sample_lmmse"
VIEWS = ("all_network", "fixed_sentinel")
GRID = {"L1__full_training": (2,4,8,11,15,23,32,38,47,53,63),
        "L2__full_training": (6,16,31,47,62,94,136,156,204,218,272)}
PRIORITIES = ("random00", "leverage") + tuple(f"random{i:02d}" for i in range(1,99))
RATES = (5,10,20,30)


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _index(records, field):
    rows = {r[field]: r for r in records}
    _require(len(rows) == len(records), "duplicate " + field)
    return rows


def _normal(spec, case, orders, joined, ledger, columns):
    cfg = spec["cases"][case]
    grid = GRID[case]
    primary = {}
    for row in joined["normal_references"]:
        if row["method"] != METHOD:
            continue
        k, view = row["original_budget"], row["view"]
        _require(row.get("case",case) == case and k in grid and view in VIEWS
                 and row["source_task"] == "t30919"
                 and row["source_directory"] == spec["data_root"]+"/"+spec["normal_primary"]["directory"]
                 and view not in primary.setdefault(k,{}), "primary normal reference")
        primary[k][view] = row["source_column"]
    _require(len({i for pair in primary.values() for i in pair.values()}) == 2*len(grid),
             "incomplete primary normal columns")

    rows = _index(ledger, "coordinate_key")
    refs = {}
    for k in grid:
        primary_key = f"{case}/{PRIMARY}/k{k}"
        base = rows[primary_key]
        _require(base["owner_key"] == primary_key and base["status"] == "primary_reuse"
                 and base["selected_rows"] == orders[PRIMARY][:k], "normal primary order")
        refs[primary_key] = dict(task="t30919", daily_columns=primary[k],
                                 source_directory=spec["data_root"]+"/"+spec["normal_primary"]["directory"])
        for arm in cfg["controls"]:
            key = f"{case}/{arm}/k{k}"
            row = rows[key]
            _require(row["selected_rows"] == orders[arm][:k], "normal prefix")
            if k == grid[-1]:
                _require(row["status"] == "exact_set_alias" and row["owner_key"] == primary_key
                         and set(row["selected_rows"]) == set(base["selected_rows"]), "full-set normal alias")
                refs[key] = refs[primary_key]
            else:
                _require(row["status"] == "computed" and row["owner_key"] == key, "normal owner differs")
                for view in VIEWS:
                    i = row["daily_columns"][view]
                    _require(0 <= i < len(columns) and columns[i] == dict(coordinate_key=key, view=view),
                             "normal view column")
                refs[key] = dict(task=cfg["normal_controls"]["task"], daily_columns=row["daily_columns"],
                                 source_directory=spec["data_root"]+"/"+cfg["normal_controls"]["directory"])
        if QR not in cfg["controls"]:
            _require(rows[f"{case}/{QR}/k{k}"]["status"] == "unavailable", "L2 physical QR hold")
    return refs


def _primary(case, k, priority, rate, failed_ids, row, owners):
    owner = owners[row["owner_key"]]
    directed = priority == "leverage"
    family, rep, denominator = ("leverage", None, 1) if directed else ("random", int(priority[6:]), 99)
    _require((row["case"],row["original_budget"],row["family"],row["replicate"],row["nominal_percent"],
              row["failed_count"],row["weight_numerator"],row["weight_denominator"])
             == (case,k,family,rep,rate,len(failed_ids),1,denominator), "original priority, rate or weight")
    _require((owner["case"],owner["original_budget"],owner["method"],owner["owner_key"],
              owner["failed_physical_ids"],owner["source_directory"])
             == (case,k,METHOD,row["owner_key"],failed_ids,row["source_directory"]), "primary fault owner")
    cols = row["source_daily_columns"]
    _require(len(cols)==2 and cols[0]>=0 and cols[1]==cols[0]+1, "original two-view columns")
    return dict(source="primary",source_directory=row["source_directory"],daily_columns=dict(zip(VIEWS,cols)))


def build_expansion(case, spec, orders, plan, joined, control_ledger, control_columns,
                    pilot, pilot_owners, pilot_pairs):
    """Return the per-budget owner worklists and all weighted, direct four-cell references.

    A task is one as-yet-uncomputed owner. Group tasks into shards only after
    measuring the case's pilot. Nominal aliases retain their own normal arm,
    fault priority and weight, never an average from the earlier primary panel.
    """
    cfg, grid = spec["cases"][case], GRID[case]
    arms = ["physical_degree","spatial_coverage"] + ([QR] if case=="L1__full_training" else [])
    _require(spec["primary"]==PRIMARY and spec["method"]==METHOD and spec["views"]==list(VIEWS)
             and spec["nominal_percent"]==list(RATES) and spec["priorities"]==list(PRIORITIES[:2])
             and cfg["controls"]==arms and cfg["K"]==grid[-1] and cfg["budget"]==grid[5]
             and plan["case"]==case and plan["future_read"] is False and joined["future_read"] is False,
             "wrong deterministic expansion scope")
    ids, ranking = plan["physical_ids"], plan["complete_training_ranking"]
    candidates = ranking[:cfg["K"]]
    priorities = plan["full_candidate_priorities"]
    _require(len(set(ids))==len(ids)==cfg["N"] and sorted(ranking)==list(range(len(ids)))
             and ranking[cfg["K"]:] == plan["fixed_sentinel_rows"] and candidates==orders[PRIMARY]
             and (QR in orders)==(QR in arms) and set(priorities)==set(PRIORITIES)
             and all(sorted(p)==sorted(candidates) for p in [*(orders[a] for a in arms), *priorities.values()]),
             "station axis, placement or priority differs")
    pilot_sources = {key:cfg[key]["task"] for key in ("placement","normal_controls","priority_plan","primary_fault")}
    pilot_sources["normal_primary"] = spec["normal_primary"]["task"]
    _require((pilot["case"],pilot["method"],pilot["original_budget"],pilot["controls"],pilot["future_read"])
             == (case,METHOD,grid[5],arms,False) and pilot["schema"]==spec["schema"]
             and pilot["source_tasks"]==pilot_sources and pilot["valid_counts"]==cfg["valid_counts"]
             and pilot["output"]==spec["data_root"]+"/"+spec["schema"]+"/"+case
             and pilot["nominal_conditions"]==len(pilot_pairs)==len(arms)*8
             and pilot["computed_owner_coordinates"]==len(pilot_owners), "wrong placement pilot")
    normal = _normal(spec, case, orders, joined, control_ledger, control_columns)
    published = _index([r for r in joined["nominal_coordinates"] if r["method"]==METHOD],"coordinate_key")
    _require(len(published)==len(grid)*400, "incomplete original sample-LMMSE panel")
    old = _index(pilot_owners,"owner_key")
    previous = _index(pilot_pairs,"control_key")
    _require(all(r["daily_columns"]==[2*i,2*i+1] for i,r in enumerate(pilot_owners)),
             "pilot daily column order")
    owners, by_budget, ledger, survivor_matches = {}, {}, [], []
    primary_columns = set()
    for k in grid:
        pending = by_budget[str(k)] = []
        primary_key = f"{case}/{PRIMARY}/k{k}"
        # All axes below are within this fixed case, method, budget, fit and mask.
        selected = {a:orders[a][:k] for a in [PRIMARY,*arms]}
        prefixes = {a:frozenset(selected[a]) for a in selected}
        direct, surviving = {}, defaultdict(list)
        for priority in PRIORITIES:
            # One restriction per arm/priority; the four stress counts are nested prefixes.
            failed_order = {a:[i for i in priorities[priority] if i in prefixes[a]] for a in selected}
            for rate in RATES:
                count = (k*rate+99)//100
                suffix = f"k{k:04d}/{priority}/p{rate}/{METHOD}"
                row = published[f"{case}/{suffix}"]
                failed = failed_order[PRIMARY][:count]
                main = row["owner_key"]
                source = _primary(case,k,priority,rate,sorted(ids[i] for i in failed),row,plan["owners"])
                if main not in owners:
                    columns = {(source["source_directory"],i) for i in source["daily_columns"].values()}
                    _require(primary_columns.isdisjoint(columns), "overlapping direct primary columns")
                    primary_columns.update(columns)
                    surviving[prefixes[PRIMARY].difference(failed)].append(main)
                _require(owners.setdefault(main,source)==source, "one primary owner, inconsistent columns")
                for arm in arms:
                    key = f"{case}/{arm}/{suffix}"
                    normal_key = f"{case}/{arm}/k{k}"
                    lost = failed_order[arm][:count]
                    unavailable = frozenset(lost)
                    if k==grid[-1]:
                        _require(prefixes[arm]==prefixes[PRIMARY] and unavailable==frozenset(failed),
                                 "full-set outage differs")
                        owner = main
                    else:
                        # Retain the actual fitted solve order, even for an equal surviving set.
                        owner = direct.setdefault((tuple(selected[arm]), unavailable),key)
                    if k==grid[5] and priority in PRIORITIES[:2]:
                        pair = previous.pop(key, None)
                        _require(pair and pair["control_fault_owner"]==owner and pair["primary_fault_owner"]==main
                                 and pair["control_normal"]==normal[normal_key]["daily_columns"]
                                 and pair["primary_normal"]==normal[primary_key]["daily_columns"]
                                 and pair["primary_fault"]==source["daily_columns"], "pilot four-cell reference")
                    if owner==key:
                        survivors = [i for i in selected[arm] if i not in unavailable]
                        surviving[frozenset(survivors)].append(key)
                        work = dict(owner_key=key, original_budget=k, selected_rows=selected[arm],
                                    failed_rows=lost, survivors=survivors)
                        if k==grid[5] and priority in PRIORITIES[:2]:
                            record = old.pop(key,None)
                            _require(record and all(record[f]==work[f] for f in ("selected_rows","failed_rows","survivors")),
                                     "pilot control owner")
                            owners[key] = dict(source="placement_pilot", task=pilot["scheduler_task_id"],
                                               source_directory=pilot["output"],
                                               daily_columns=dict(zip(VIEWS,record["daily_columns"])), **work)
                        else:
                            owners[key] = dict(source="new", **work)
                            pending.append(key)
                    ledger.append(dict(control_key=key,arm=arm,original_budget=k,priority=priority,nominal_percent=rate,
                        failed_count=count,realized_fraction=count/k,weight_numerator=1,weight_denominator=row["weight_denominator"],
                        control_normal=normal_key,primary_normal=primary_key,control_fault_owner=owner,
                        primary_fault_owner=main,full_set_alias=k==grid[-1]))
        # Same surviving IDs alone never redirect a computation or an original reference.
        survivor_matches.extend(dict(original_budget=k,owner_keys=keys)
                                for keys in surviving.values() if len(keys)>1)
    _require(not old and not previous, "unmatched pilot data")
    return dict(case=case,method=METHOD,views=list(VIEWS),unavailable=cfg.get("unavailable",{}),
                normal=normal,owners=owners,ledger=ledger,new_by_budget=by_budget,
                same_survivors_only_not_reused=survivor_matches,
                pilot_task=pilot["scheduler_task_id"],pilot_source_tasks=pilot_sources,
                owner_counts=dict(Counter(o["source"] for o in owners.values())),
                nominal_conditions=len(ledger),nominal_contrasts=len(arms)*(len(grid)-1)*2*8*2,
                structural_full_set_contrasts=len(arms)*2*8*2,future_read=False)
