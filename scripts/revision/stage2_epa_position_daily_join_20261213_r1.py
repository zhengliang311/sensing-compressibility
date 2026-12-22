"""Load no files. Join one accepted EPA placement map to original daily model losses.

The caller binds source directories and tasks to accepted originals. Pass
normal_primary=(directory, complete, arrays), controls and pilot each as
(directory, complete, columns, arrays), primary_sources as an iterable of
such four-tuples, and new_shards as (piece, arrays, records) from the
reviewed partition/evaluate interface. Arrays are named without .npy.
Only selected columns are copied, allowing one source at a time.
"""
from collections import defaultdict

import numpy as np


DAY = np.arange(1640995200000000, 1672531200000000, 86400000000, dtype=np.int64)
VIEWS = ("all_network", "fixed_sentinel")
METHOD = "sample_lmmse"


def _axes(arrays, width):
    days, n, loss = (arrays[k] for k in ("day_start_us","valid_count","model_sse"))
    if (days.dtype != np.int64 or not np.array_equal(days, DAY)
            or n.dtype != np.int64 or loss.dtype != np.float64
            or n.shape != (365,width) or loss.shape != n.shape):
        raise ValueError("original 2022 GMT daily axes differ")


def _pair(arrays, cols, counts):
    n, sse = arrays["valid_count"], arrays["model_sse"]
    if (len(set(cols)) != 2 or min(cols)<0 or max(cols)>=n.shape[1]
            or not np.array_equal(n[:,cols], counts)):
        raise ValueError("different daily target counts or columns")
    values = sse[:,cols]
    if not np.isfinite(values).all() or np.any(values<0) or np.any(values[counts==0]!=0):
        raise ValueError("invalid daily model SSE")
    return values


def _columns(ref):
    return [ref["daily_columns"][v] for v in VIEWS]


def _normals(mapping, primary, control, cells):
    case = mapping["case"]
    main_dir, main, raw = primary
    other_dir, other, columns, values = control
    grid = cells.GRID[case]
    if (main["scheduler_task_id"] != "t30919" or other["case"] != case or other["shard"] != "deterministic"
            or other["scheduler_task_id"] != mapping["pilot_source_tasks"]["normal_controls"]
            or main["future_read"] is not False or other["future_read"] is not False):
        raise ValueError("normal source identity")
    _axes(raw,88)
    _axes(values,len(columns))
    ledger = {(r[2],r[3]):r[5] for r in main["ledger_rows"] if r[:2]==[case,METHOD] and r[4]=="available"}
    if (set(ledger)!={(k,v) for k in grid for v in VIEWS} or len(set(ledger.values()))!=2*len(grid)
            or min(ledger.values())<0 or max(ledger.values())>=88):
        raise ValueError("normal primary daily ledger")
    counts = raw["valid_count"][:,[ledger[grid[0],v] for v in VIEWS]]
    if (tuple(counts.sum(axis=0))!=cells.TOTALS[case] or np.any(counts<0) or np.any(counts[:,1]>counts[:,0])):
        raise ValueError("wrong primary scoring population")
    normal, used = {}, set()
    for k in grid:
        key = f"{case}/{cells.PRIMARY}/k{k}"
        base = mapping["normal"][key]
        if (base["task"]!="t30919" or base["source_directory"]!=main_dir
                or _columns(base)!=[ledger[k,v] for v in VIEWS]):
            raise ValueError("primary normal reference")
        normal[key] = _pair(raw,_columns(base),counts)
        for arm in cells.ARMS if grid[-1]==63 else cells.ARMS[:2]:
            control_key = f"{case}/{arm}/k{k}"
            ref = mapping["normal"][control_key]
            if k==grid[-1]:
                if ref!=base:
                    raise ValueError("full-set normal alias")
                normal[control_key] = normal[key]
                continue
            cols = _columns(ref)
            if (ref["task"]!=other["scheduler_task_id"] or ref["source_directory"]!=other_dir
                    or used.intersection(cols) or any(columns[i]!=dict(coordinate_key=control_key,view=v)
                                                      for i,v in zip(cols,VIEWS))):
                raise ValueError("control normal reference")
            used.update(cols)
            normal[control_key] = _pair(values,cols,counts)
    if used!=set(range(len(columns))) or set(normal)!=set(mapping["normal"]):
        raise ValueError("missing or extra normal columns")
    return normal,counts,ledger


def _primary_key(case, task, key, k):
    # The original full-budget pilots predate the canonical owner-plan names.
    if task not in ("t38209","t38232"):
        return key
    l1 = case=="L1__full_training"
    name,budget,priority,rate,method = key.split("/")
    if ((task,k)!=(("t38209",63) if l1 else ("t38232",272)) or name!=case or budget!=f"k{k:04d}"
            or method!=METHOD or priority not in ("random00","leverage")):
        raise ValueError("wrong legacy pilot owner")
    if l1:
        priority = {"random00":"uniform_random_fixed_count","leverage":"highest_training_leverage"}[priority]
    return "/".join((priority,rate,method))


def join(mapping, normal_primary, controls, primary_sources, pilot, new_shards, *, cells, shards):
    """Return the four inputs to four_cells.assemble / the case tuple for family.infer.

    Pass the original four_cells and shards modules. Never aggregate by the
    number of owners: the unchanged nominal ledger restores every 1/99 weight.
    """
    case = mapping["case"]
    grid = cells.GRID[case]
    arms = cells.ARMS if grid[-1]==63 else cells.ARMS[:2]
    if mapping["method"]!=METHOD or tuple(mapping["views"])!=VIEWS or mapping["future_read"] is not False:
        raise ValueError("different placement map")
    pairs = cells._index(mapping,arms,grid)
    sources = defaultdict(dict)
    owners = mapping["owners"]
    for (_,k,_,_), (key,_) in pairs.items():
        directory = owners[key]["source_directory"]
        if sources[directory].setdefault(key,k)!=k:
            raise ValueError("cross-budget primary owner")
    normal,counts,ledger = _normals(mapping,normal_primary,controls,cells)
    faults = {}
    for directory, report, columns, arrays in primary_sources:
        if directory not in sources or report["case"]!=case or report["future_read"] is not False:
            raise ValueError("extra or repeated primary source")
        _axes(arrays,len(columns))
        used = set()
        for key,k in sources.pop(directory).items():
            cols = _columns(owners[key])
            expected = _primary_key(case,report["scheduler_task_id"],key,k)
            faults[key] = _pair(arrays,cols,counts)
            for i,v in zip(cols,VIEWS):
                row = columns[i]
                if (i in used or (row["column"],row["case"],row["method"],row["original_budget"],row["view"],
                        row["owner_key"],row["normal_daily_column"])!=(i,case,METHOD,k,v,expected,ledger[k,v])):
                    raise ValueError("primary owner column differs")
                used.add(i)
    if sources:
        raise ValueError("missing primary fault source")

    directory, report, columns, arrays = pilot
    _axes(arrays,len(columns))
    if (report["scheduler_task_id"]!=mapping["pilot_task"] or report["case"]!=case
            or report["output"]!=directory or report["future_read"] is not False):
        raise ValueError("wrong placement pilot")
    used = set()
    for key,ref in owners.items():
        if ref["source"]!="placement_pilot":
            continue
        cols = _columns(ref)
        if (ref["source_directory"]!=directory or ref["task"]!=mapping["pilot_task"] or used.intersection(cols)
                or any(columns[i]!=dict(column=i,owner_key=key,view=v) for i,v in zip(cols,VIEWS))):
            raise ValueError("placement pilot column differs")
        faults[key] = _pair(arrays,cols,counts)
        used.update(cols)
    if used!=set(range(len(columns))):
        raise ValueError("unassigned placement pilot columns")

    for piece,arrays,records in new_shards:
        resolved = shards._owners(mapping,piece)
        _axes(arrays,2*len(resolved))
        for i,(row,record) in enumerate(zip(resolved,records,strict=True)):
            key,cols = row["owner_key"],[2*i,2*i+1]
            if key in faults or record["daily_columns"]!=cols or any(record[k]!=v for k,v in row.items()):
                raise ValueError("duplicate or misassigned shard owner")
            values = _pair(arrays,cols,counts)
            for j,view in enumerate(VIEWS):
                total = record["totals"][view]
                if (total["valid_count"]!=int(counts[:,j].sum()) or
                        not np.isclose(values[:,j].sum(),total["model_sse"],rtol=1e-12,atol=1e-8)):
                    raise ValueError("new owner count or model SSE total differs")
            faults[key] = values
    if set(faults)!=set(owners):
        raise ValueError("missing direct fault owner")
    return mapping,normal,faults,counts
