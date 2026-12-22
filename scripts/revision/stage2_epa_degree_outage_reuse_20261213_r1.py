"""Separate EPA high-degree outage inventory. Pure metadata, no scoring or release.

Supply one reviewed build_expansion map, its bind_orders return value and the
same owner_plan. The caller binds the original fit, time axis, masks and daily
counts. A match to a planned expansion owner is a dependency, not a daily file.
"""
from collections import Counter


PRIMARY = "multilayer_informed_primary"
DEGREE = "physical_degree"
QR = "physical_only_QR"
METHOD = "sample_lmmse"
VIEWS = ("all_network", "fixed_sentinel")
GRID = {"L1__full_training": (2,4,8,11,15,23,32,38,47,53,63),
        "L2__full_training": (6,16,31,47,62,94,136,156,204,218,272)}
RATES = (5,10,20,30)


def _previous(mapping, orders, plan, arms):
    """Join primary columns to failed physical IDs; never index by survivors alone."""
    case = mapping["case"]
    row = {site:i for i,site in enumerate(plan["physical_ids"])}
    old = {}
    pending = {key for keys in mapping["new_by_budget"].values() for key in keys}
    referenced = {r[f] for r in mapping["ledger"] for f in ("primary_fault_owner","control_fault_owner")}
    if referenced != set(mapping["owners"]) or not pending <= referenced:
        raise ValueError("incomplete original ownership map")
    for key, ref in mapping["owners"].items():
        source = ref["source"]
        if source == "primary":
            base = plan["owners"][key]
            k = base["original_budget"]
            if (base["case"],base["method"],base["owner_key"],base["source_directory"]) != (
                    case, METHOD, key, ref["source_directory"]):
                raise ValueError("primary fault plan and direct columns differ")
            selected = orders[PRIMARY][:k]
            failed = [row[site] for site in base["failed_physical_ids"]]
        else:
            arm = key.split("/")[1]
            k, selected, failed = (ref[f] for f in ("original_budget","selected_rows","failed_rows"))
            lost = set(failed)
            if (source not in ("placement_pilot","new") or ref["owner_key"] != key
                    or arm not in arms or selected != orders[arm][:k]
                    or ref["survivors"] != [i for i in selected if i not in lost]
                    or (source == "new") != (key in pending)
                    or (source == "placement_pilot" and ref["task"] != mapping["pilot_task"])):
                raise ValueError("different direct control, prefix or solve order")
        identity = (tuple(selected), frozenset(failed))
        if (k not in GRID[case] or len(identity[1]) != len(failed) or not identity[1] < set(selected)
                or identity in old):
            raise ValueError("invalid or duplicate direct outage identity")
        old[identity] = key
    return old


def build_reuse(mapping, orders, plan):
    """Preserve all nominal contrasts; only new_by_budget needs additional work.

    Original direct keys remain usable in the source map. expansion_required
    lists those whose eventual daily columns must come from the old worklist.
    """
    case = mapping["case"]
    grid = GRID[case]
    arms = [DEGREE,"spatial_coverage"] + ([QR] if grid[-1]==63 else [])
    ids, ranking = plan["physical_ids"], plan["complete_training_ranking"]
    candidates = ranking[:grid[-1]]
    normal = mapping["normal"]
    if (plan["case"] != case or plan["future_read"] is not False or mapping["future_read"] is not False
            or mapping["method"] != METHOD or tuple(mapping["views"]) != VIEWS
            or len(set(ids)) != len(ids) or sorted(ranking) != list(range(len(ids)))
            or ranking[grid[-1]:] != plan["fixed_sentinel_rows"] or orders[PRIMARY] != candidates
            or (QR in orders) != (QR in arms) or any(sorted(orders[a]) != sorted(candidates) for a in arms)
            or set(normal) != {f"{case}/{a}/k{k}" for k in grid for a in (PRIMARY,*arms)}):
        raise ValueError("case, method, station axis or normal panel differs")
    direct = _previous(mapping, orders, plan, arms)
    owners, ledger, work, required = {}, [], {}, []
    for k in grid:
        work[str(k)] = []
        full = k == grid[-1]
        selected = {a:orders[a][:k] for a in (PRIMARY,*arms)}
        priority = {}
        for arm, rows in selected.items():
            active = set(rows)
            priority[arm] = [i for i in orders[DEGREE] if i in active]
        first = {}
        for rate in RATES:
            count = (k*rate+99)//100
            origin = first.setdefault(count,rate)
            suffix = f"k{k:04d}/high_degree/p{rate}/{METHOD}"
            for arm, rows in selected.items():
                failed = priority[arm][:count]
                lost = frozenset(failed)
                name = f"{case}/{arm}/{suffix}"
                norm = f"{case}/{arm}/k{k}"
                if full and arm != PRIMARY:
                    if failed != priority[PRIMARY][:count] or normal[norm] != normal[main_normal]:
                        raise ValueError("full-set outage or normal alias differs")
                    key = main
                else:
                    key = direct.setdefault((tuple(rows),lost),name)
                    if key not in owners:
                        ref = mapping["owners"].get(key)
                        owner = dict(owner_key=key,original_budget=k,selected_rows=rows,failed_rows=failed,
                                     failed_physical_ids=[ids[i] for i in failed],
                                     survivors=[i for i in rows if i not in lost])
                        if ref is None:
                            owner["source"] = "new"
                            work[str(k)].append(key)
                        elif ref["source"] == "new":
                            owner["source"] = "expansion"
                            required.append(key)
                        else:
                            owner.update({f:ref[f] for f in ("source","source_directory","daily_columns")})
                            if ref["source"] == "placement_pilot":
                                owner["task"] = ref["task"]
                        owners[key] = owner
                if arm == PRIMARY:
                    main, main_normal = key,norm
                else:
                    ledger.append(dict(control_key=name,arm=arm,original_budget=k,priority="high_degree",
                        nominal_percent=rate,failed_count=count,realized_fraction=count/k,
                        weight_numerator=1,weight_denominator=1,alias_of=None if rate==origin else origin,
                        primary_normal=main_normal,control_normal=norm,primary_fault_owner=main,
                        control_fault_owner=key,full_set_alias=full))
    return dict(case=case,method=METHOD,views=list(VIEWS),normal=normal,owners=owners,ledger=ledger,
                new_by_budget=work, expansion_required=required,unavailable=mapping["unavailable"],
                owner_counts=dict(Counter(o["source"] for o in owners.values())),
                nominal_contrasts=4*sum(not r["full_set_alias"] for r in ledger),
                rounding_alias_contrasts=4*sum(r["alias_of"] is not None for r in ledger),
                structural_full_set_contrasts=4*sum(r["full_set_alias"] for r in ledger),future_read=False)
