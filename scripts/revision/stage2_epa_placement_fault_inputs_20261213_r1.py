"""In-memory pairing of the two EPA location/outage pilots. No files or scoring.

The worker must first bind the source identities and use the original
bind_orders() on the saved training partition; 'orders' is its return value.
"""


def _one(rows, description):
    result = list(rows)
    if len(result) != 1:
        raise ValueError(f"expected one {description}, got {len(result)}")
    return result[0]


def pair_pilot(spec, case, binding, orders, plan, fault_columns,
               primary_normal_ledger, control_ledger, control_columns, fault_design):
    """Return a direct computation list plus the four cell references per contrast."""
    cfg = spec["cases"][case]
    k, method, views = cfg["budget"], spec["method"], spec["views"]
    primary = spec["primary"]
    src = cfg["primary_fault"]
    ids = binding.physical_ids.tolist()
    candidates = binding.complete_ranking[:cfg["K"]].tolist()
    if (plan["case"] != case or ids != plan["physical_ids"]
            or binding.complete_ranking.tolist() != plan["complete_training_ranking"]
            or binding.sentinel_rows.tolist() != plan["fixed_sentinel_rows"]
            or orders[primary] != candidates or len(fault_columns) != src["source_columns"]):
        raise ValueError("original placement and fault axes differ")

    normal = {}
    for view in views:
        row = _one((r for r in primary_normal_ledger if r[:4] == [case, method, k, view]),
                   "primary normal " + view)
        if row[4] != "available" or type(row[5]) is not int:
            raise ValueError("primary normal unavailable")
        normal[view] = row[5]
    controls = {}
    for arm in cfg["controls"]:
        key = f"{case}/{arm}/k{k}"
        row = _one((r for r in control_ledger if r["coordinate_key"] == key), key)
        if (row["status"] != "computed" or row["owner_key"] != key
                or row["selected_rows"] != orders[arm][:k]):
            raise ValueError("normal control is not the expected direct prefix")
        controls[arm] = row["daily_columns"]
        for view in views:
            col = control_columns[controls[arm][view]]
            if (col["coordinate_key"], col["view"]) != (key, view):
                raise ValueError("normal control column differs")

    direct, pairs, owner_by_sets = [], [], {}
    for priority_name in spec["priorities"]:
        priority = plan["full_candidate_priorities"][priority_name]
        if sorted(priority) != sorted(candidates):
            raise ValueError("saved fault priority is not a candidate permutation")
        for rate, count in zip(spec["nominal_percent"], cfg["failed_counts"], strict=True):
            suffix = f"k{k:04d}/{priority_name}/p{rate}/{method}"
            key = f"{case}/{suffix}"
            row = _one((r for r in plan["ledger"] if r["coordinate_key"] == key), key)
            owner = plan["owners"][row["owner_key"]]
            main_fault = fault_design(orders[primary][:k], priority, rate)
            if (owner[src["owner_field"]] != src["owner_group"]
                    or owner["source_directory"] != spec["data_root"] + "/" + src["directory"]
                    or owner["failed_physical_ids"] != sorted(ids[i] for i in main_fault["failed_rows"])
                    or row["failed_count"] != count or row["weight_numerator"] != 1
                    or row["weight_denominator"] != (1 if priority_name == "leverage" else 99)):
                raise ValueError("primary fault owner, failed set or weight differs")
            cols = {}
            for view in views:
                col = _one((c for c in fault_columns if c["owner_key"] == row["owner_key"]
                            and c["view"] == view), key + "/" + view)
                if (col["case"], col["original_budget"], col["method"], col["normal_daily_column"]) != (
                        case, k, method, normal[view]) or fault_columns[col["column"]] != col:
                    raise ValueError("primary fault column differs")
                cols[view] = col["column"]
            for arm in cfg["controls"]:
                selected = orders[arm][:k]
                design = fault_design(selected, priority, rate)
                failed = design["failed_rows"].tolist()
                if len(failed) != count:
                    raise ValueError("control failed count differs")
                # Even identical outage IDs cannot alias different retained sets.
                identity = (tuple(sorted(ids[i] for i in selected)), tuple(sorted(ids[i] for i in failed)))
                control_key = f"{case}/{arm}/{suffix}"
                if identity not in owner_by_sets:
                    owner_by_sets[identity] = control_key
                    direct.append(dict(owner_key=control_key, selected_rows=selected, failed_rows=failed,
                                       survivors=design["surviving_retained_rows"].tolist()))
                pairs.append(dict(control_key=control_key, control_fault_owner=owner_by_sets[identity],
                                  control_normal=controls[arm], primary_normal=normal, primary_fault=cols,
                                  primary_fault_owner=row["owner_key"], priority=priority_name,
                                  nominal_percent=rate, failed_count=count, original_budget=k))
    if len(pairs) != cfg["nominal_new_controls"]:
        raise ValueError("incomplete nominal pilot")
    return direct, pairs
