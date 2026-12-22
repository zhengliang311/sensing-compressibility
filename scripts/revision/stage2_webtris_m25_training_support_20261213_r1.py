"""M25 support census on the six training weeks only. No worker, fitting or scoring.

The caller supplies the installed raw training binder and its bounded inputs.
Only the summary is intended for collection. Data tables use original physical
row order; weeks and budgets run along the first dimension unless noted below.
"""
from pathlib import PurePosixPath

import numpy as np


ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
RAW = "stage2_webtris_raw_training_mean_20261111_r1"
RAW_SOURCE = ROOT/"code_snapshots"/RAW/(RAW+".py")
PARTITION = "stage2_three_mature_random_sentinel_ids_20261111_r1"
CASE = "webtris_l0"
N, ROWS, WEEK, COUNT = 743, 4032, 672, 2981017
BUDGETS = (15,37,62,74,92,111,123,149,154,185,223,246,369,372,492,520)
PROBES = ("4212", "508", "3802", "5622")  # Target last, also bit 3 in the joint availability code.
AXES = {"ranking": ("constrained_ranking_rows.npy", [743], "int64"),
        "ranked_ids": ("constrained_ranked_physical_ids.npy", [743], "<U5"),
        "sentinels": ("fixed_sentinel_row_positions.npy", [75], "int64"),
        "sentinel_ids": ("fixed_sentinel_physical_ids.npy", [75], "<U5")}


def source_inputs(raw_binding):
    """Declarations only. No filled signal, covariance or held observations required."""
    if (raw_binding.NAME, raw_binding.ROOT, raw_binding.CASE) != (RAW, ROOT, CASE):
        raise ValueError("original M25 raw training binder required")
    files = raw_binding.source_inputs()
    partition = ROOT/"data"/PARTITION/"three_cases"
    files["partition_complete"] = dict(path=str(partition/"complete.json"), max_bytes=32768)
    for role, (filename, shape, dtype) in AXES.items():
        files[role] = dict(path=str(partition/CASE/filename), max_bytes=shape[0]*np.dtype(dtype).itemsize+512)
    return files


def _bind_partition(report, arrays):
    matches = [row for row in report["results"] if row["case"] == CASE]
    if (len(matches) != 1 or (report["schema"],report["state"],report["scheduler_task_id"],
            report["validation_coverage_or_errors_read"],report["future_read"]) !=
            (PARTITION,"ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY","t30932",False,False)):
        raise ValueError("original training partition missing or ambiguous")
    row = matches[0]
    if (row["ranking_task"],row["N"],row["K_op"],row["candidate_capacity"],row["fixed_sentinel_count"],
            row["original_budgets"],row["baseline_extra_mandatory_physical_ids"]) != (
            "t11469",N,123,668,75,list(BUDGETS),[]):
        raise ValueError("original training design differs")
    for filename, shape, dtype in AXES.values():
        if row["artifacts"][filename] != dict(shape=shape, dtype=dtype):
            raise ValueError("original ID declaration differs")
    ids, rank, held = (arrays[k] for k in ("ids","ranking","sentinels"))
    if (len(np.unique(ids)) != N or not np.array_equal(np.sort(rank), np.arange(N))
            or not np.array_equal(ids[rank], arrays["ranked_ids"])
            or not np.array_equal(np.sort(rank[668:]), held)
            or not np.array_equal(ids[held], arrays["sentinel_ids"])
            or held.tolist() != row["fixed_sentinel_row_positions"]
            or ids[held].tolist() != row["fixed_sentinel_physical_ids"]):
        raise ValueError("physical IDs, candidate ranking or fixed sentinels differ")
    positions = {name:i for i,name in enumerate(ids)}
    if any(name not in positions for name in PROBES):
        raise ValueError("diagnostic station missing from training axis")
    probes = np.asarray([positions[name] for name in PROBES], dtype=np.int64)
    if probes[-1] in rank[:max(BUDGETS)] or probes[-1] in held:
        raise ValueError("diagnostic target outside original unretained candidate scope")
    return probes


def _station_weeks(raw, mask, week):
    """Exact-value ragged table: offset[w*N+j:w*N+j+2] bounds site j in week w."""
    n = raw.shape[1]
    shape = len(raw)//week, n
    observed = mask.reshape(-1, week, n).sum(axis=1)
    out = dict(observed=observed, missing=week-observed,
               zero=(raw==0).reshape(-1, week, n).sum(axis=1))
    for name in ("minimum","maximum"):
        out[name] = np.full(shape, np.nan)
    for name in ("no_prior","below_prior","above_prior"):
        out[name] = np.zeros(shape, dtype=np.int64)
    lo, hi = np.full(n, np.inf), np.full(n, -np.inf)
    offset = np.zeros(observed.size+1, dtype=np.int64)
    values = np.empty(int(observed.sum()), dtype=np.float64)
    counts = np.empty(len(values), dtype=np.int32)
    for w in range(shape[0]):
        block = slice(w*week,(w+1)*week)
        x, valid = raw[block], mask[block]
        known = np.isfinite(lo)
        out["no_prior"][w] = observed[w]*(~known)
        out["below_prior"][w] = (valid & (x < lo) & known).sum(axis=0)
        out["above_prior"][w] = (valid & (x > hi) & known).sum(axis=0)
        for j in range(n):
            group = w*n+j
            z, f = np.unique(x[valid[:,j],j], return_counts=True)
            start, stop = offset[group], offset[group]+len(z)
            offset[group+1] = stop
            values[start:stop], counts[start:stop] = z, f
            if len(z):
                out["minimum"][w,j], out["maximum"][w,j] = z[0], z[-1]
        # The reference includes all earlier weeks and nothing from week w itself.
        lo = np.fmin(lo, out["minimum"][w])
        hi = np.fmax(hi, out["maximum"][w])
    if counts[:offset[-1]].sum() != observed.sum():
        raise ValueError("exact station frequency total differs")
    out.update(frequency_offset=offset, frequency_value=values[:offset[-1]], frequency_count=counts[:offset[-1]])
    return out


def _week_counts(index, weeks, n, n_weeks):
    return np.bincount(index*n_weeks+weeks, minlength=n*n_weeks).reshape(n,n_weeks)


def _joint(raw, mask, probes, weeks, n_weeks):
    valid = mask[:,probes]
    # Temporary -1 makes identical partially observed tuples comparable; restore NaN in storage.
    keys, inverse = np.unique(np.where(valid,raw[:,probes],-1.), axis=0, return_inverse=True)
    counts = _week_counts(inverse.reshape(-1), weeks, len(keys), n_weeks)
    codes = np.packbits(keys >= 0,axis=1,bitorder="little")[:,0]
    keys[keys < 0] = np.nan
    joint = np.zeros((16,n_weeks), dtype=np.int64)
    np.add.at(joint, codes, counts)
    if not np.array_equal(joint.sum(axis=0), np.bincount(weeks)):
        raise ValueError("joint probe availability differs")
    return dict(probe_rows=probes, joint_values=keys, joint_code=codes,
                joint_week_counts=counts, joint_mask_week_counts=joint)


def _census(raw, mask, rank, probes, budgets, week):
    """All detail arrays stay on the compute side; no observation values enter the summary."""
    if (raw.ndim!=2 or raw.shape!=mask.shape or mask.dtype!=np.bool_ or len(raw)%week
            or np.isinf(raw).any() or (raw<0).any() or not np.array_equal(mask,np.isfinite(raw))):
        raise ValueError("only NaN denotes missing; observed volumes must be finite and nonnegative")
    weeks = np.arange(len(raw))//week
    n_weeks = len(raw)//week
    out = _station_weeks(raw, mask, week)
    out.update(_joint(raw, mask, probes, weeks, n_weeks))
    target = mask[:, probes[-1]]
    # Pattern indices are global into the concatenated table, unique within a budget only.
    offset, bits, counts, hits = [0], [], [], []
    indices = np.empty((len(budgets),len(raw)), dtype=np.int32)
    available = np.empty_like(indices)
    cells, totals = [], []
    for i,k in enumerate(budgets):
        cols = rank[:k]
        selected = mask[:,cols]
        available[i] = selected.sum(axis=1)
        packed, inv = np.unique(np.packbits(selected,axis=1,bitorder="little"),axis=0,return_inverse=True)
        inv = inv.reshape(-1)
        indices[i] = offset[-1]+inv
        offset.append(offset[-1]+len(packed))
        bits.append(np.pad(packed, ((0,0),(0,(max(budgets)+7)//8-packed.shape[1]))))
        freq = _week_counts(inv, weeks, len(packed), n_weeks)
        co = _week_counts(inv[target], weeks[target], len(packed), n_weeks)
        if not np.all(freq.sum(axis=0)==week) or not np.array_equal(co.sum(axis=0), target.reshape(-1,week).sum(axis=1)):
            raise ValueError("pattern or target counts differ")
        counts.append(freq)
        hits.append(co)
        totals.append(int(np.count_nonzero(packed.any(axis=1))))
        for w in range(n_weeks):
            f = freq[:,w]
            seen = freq[:,:w].sum(axis=1)>0
            present = f>0
            cells.append([k,w+1,int(f.sum()),int(co[:,w].sum()),int(f[~packed.any(axis=1)].sum()),
                          int(present.sum()),int((f>1).sum()),int((present & seen).sum()) if w else None,
                          int((present & ~seen).sum()) if w else None,int(f[~seen].sum()) if w else None,
                          *[int(out[field][w,cols].sum()) for field in ("observed","no_prior","below_prior","above_prior")]])
    freq = np.concatenate(counts)
    out.update(pattern_offset=np.asarray(offset), pattern_bits=np.concatenate(bits),
               pattern_week_counts=freq, pattern_target_week_counts=np.concatenate(hits),
               pattern_prior_counts=freq.cumsum(axis=1)-freq, pattern_by_row=indices,
               available_sites_by_row=available)
    summary = dict(budgets=list(budgets), weeks=n_weeks, rows_per_week=week,
        observed=int(out["observed"].sum()), missing=int(out["missing"].sum()), zero=int(out["zero"].sum()),
        probes=list(PROBES), probe_retained_by_budget=[[int(j) in rank[:k] for j in probes] for k in budgets],
        joint_mask_week_counts=out["joint_mask_week_counts"].tolist(), nonempty_patterns_by_budget=totals,
        columns=["budget","week","rows","target_observed","empty_rows","patterns","patterns_repeated_in_week",
                 "patterns_seen_earlier","patterns_new","rows_new","available_cells","no_prior_cells",
                 "below_prior_cells","above_prior_cells"], cells=cells)
    return summary, out


def training_support(raw_binding, boundary_manifest, boundary_complete, partition_complete, arrays):
    """Pure computation. Supply arrays keyed as in source_inputs; no files are opened."""
    raw_binding.validate_metadata(boundary_manifest, boundary_complete)
    for role, (_, shape, dtype) in {**raw_binding.array_contract(), **AXES}.items():
        value = arrays[role]
        if list(value.shape)!=shape or value.dtype!=np.dtype(dtype):
            raise ValueError("original training axis or dtype differs: "+role)
    t = arrays["timestamps"]
    if (len(t) != ROWS or t[0] != int(np.datetime64(raw_binding.FIRST,"us").astype(np.int64))
            or t[-1] != int(np.datetime64(raw_binding.LAST,"us").astype(np.int64))
            or not np.all(np.diff(t)==900000000) or int(arrays["mask"].sum())!=COUNT):
        raise ValueError("training calendar or count differs")
    probes = _bind_partition(partition_complete, arrays)
    summary, tables = _census(arrays["raw"], arrays["mask"], arrays["ranking"], probes, BUDGETS, WEEK)
    summary.update(case=CASE, boundary_task="t7278", partition_task="t30932", calibration_performed=False,
                   validation_or_future_read=False)
    return summary, tables
