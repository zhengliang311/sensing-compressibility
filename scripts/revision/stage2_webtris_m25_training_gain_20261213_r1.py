"""M25: fixed-fit, single-target conditional sensitivity within six training weeks.

The caller binds the original support and numerical modules, supplies read-only
arrays, and keeps row detail on the compute node. No fit, scoring or I/O here.
"""
import numpy as np


FIT = "stage2_three_mature_train_only_covariance_20261110_r1"
PROFILE = "stage2_webtris_m25_training_support_worker_20261213_r1"
NUMERICAL = "code_snapshots/stage2_epa_88101_validation_service_20261109_r1/scripts/revision/stage2_train_only_sample_lmmse_validation.py"
SUPPORT = "code_snapshots/"+PROFILE+"/stage2_webtris_m25_training_support_20261213_r1.py"
COST = [4,10,22,26,32,40,43,52,52,58,73,79,125,125,175,182]
JSON_KEYS = ("boundary_manifest","boundary_complete","partition_complete","fit_complete","profile_complete")
EXTRA = {
    "center": ("boundary","train_center_log1p_volume.npy",[743],"float64"),
    "fit_ids": ("fit","physical_node_ids.npy",[743],"<U5"),
    "mean_model": ("fit","mean_model.npy",[743],"float64"),
    "covariance": ("fit","covariance.npy",[743,743],"float64"),
    "pattern_offset": ("profile","pattern_offset.npy",[17],"int64"),
    "pattern_bits": ("profile","pattern_bits.npy",[1098,65],"uint8"),
    "pattern_by_row": ("profile","pattern_by_row.npy",[16,4032],"int32"),
}


def source_inputs(support, raw_binding):
    """Data declarations only. No prediction, validation, or imputed signal."""
    files = support.source_inputs(raw_binding)
    data = support.ROOT/"data"
    folders = dict(boundary=data/raw_binding.BOUNDARY/"full_training",
                   fit=data/FIT/support.CASE, profile=data/PROFILE/support.CASE)
    for name in ("fit","profile"):
        files[name+"_complete"] = dict(path=str(folders[name]/"complete.json"),max_bytes=32768)
    for key,(name,filename,shape,dtype) in EXTRA.items():
        files[key] = dict(path=str(folders[name]/filename),max_bytes=int(np.prod(shape))*np.dtype(dtype).itemsize+512)
    return files


def _patterns(mask, cols, bits, labels):
    # t46062 sorted each budget's distinct masks lexicographically in packed order.
    packed = np.packbits(mask[:,cols], axis=1, bitorder="little")
    if (np.any(labels<0) or np.any(labels>=len(bits)) or not np.all(np.bincount(labels,minlength=len(bits)))
            or not np.array_equal(bits[labels,:packed.shape[1]],packed) or bits[:,packed.shape[1]:].any()
            or not np.array_equal(np.unique(bits,axis=0),bits)):
        raise ValueError("stored pattern assignment differs from observed retained masks")
    return np.unpackbits(bits,axis=1,count=len(cols),bitorder="little").astype(bool)


def _gain(core, covariance, available, target, rcond):
    aa = covariance[np.ix_(available,available)]
    rhs = covariance[available,target,None]  # one-column RHS for original Frobenius diagnostics
    lower = np.linalg.cholesky(aa)
    b = np.linalg.solve(lower.T,np.linalg.solve(lower,rhs))
    residual = aa @ b-rhs
    back = core._normalized_backward_error(aa,b,rhs,residual=residual)
    forward = core._conservative_forward_error_bound(coefficient=aa,solution=b,right_hand_side=rhs,
                                                     covariance_rcond_lower_bound=rcond,residual=residual)
    if (not np.isfinite([back,forward]).all() or back>core.SOLVE_BACKWARD_ERROR_MAX
            or forward>core.SOLVE_CONSERVATIVE_FORWARD_ERROR_BOUND_MAX):
        raise FloatingPointError(f"target solve backward={back}, forward={forward}")
    return b[:,0],back,forward


def _diagnose(core, raw, mask, cols, probes, center, mean, covariance, rcond, bits, labels, week):
    """A repeated pattern uses one gain over all weeks. Missing terms are not observed zeros."""
    groups = _patterns(mask,cols,bits,labels)
    target = probes[-1]
    if target in cols or len(raw)%week:
        raise ValueError("target must be unretained and weeks complete")
    n = len(raw)
    used = mask[:,probes[:-1]] & np.isin(probes[:-1],cols)
    terms = np.zeros((n,4))
    gain = np.full(n,np.nan)
    z = np.full(n,center[target]+mean[target])
    diagnostics = np.full((len(bits),2),np.nan)
    for i,group in enumerate(groups):
        available = cols[group]
        if not len(available):
            continue
        rows = np.flatnonzero(labels==i)
        try:
            with np.errstate(over="raise",invalid="raise",divide="raise"):
                b,back,forward = _gain(core,covariance,available,target,rcond)
                delta = np.log1p(raw[np.ix_(rows,available)])-center[available]-mean[available]
                products = delta*b
                gain[rows] = np.abs(b).sum()
                diagnostics[i] = back,forward
                others = np.ones(len(b),dtype=bool)
                for j,probe in enumerate(probes[:-1]):
                    hit = available==probe
                    if hit.any():
                        terms[rows,j] = products[:,hit][:,0]
                        others[hit] = False
                terms[rows,3] = products[:,others].sum(axis=1)
                displacement = delta @ b
                # Double-precision summation error, scaled by the sum of absolute terms.
                rounding = np.finfo(float).eps*(2*len(b)+4)*np.abs(products).sum(axis=1)
                if np.any(np.abs(terms[rows].sum(axis=1)-displacement)>rounding):
                    raise FloatingPointError("signed log contributions do not close")
                z[rows] = center[target]+(mean[target]+displacement)
        except (np.linalg.LinAlgError,FloatingPointError) as exc:
            raise FloatingPointError(f"k={len(cols)} pattern={i} first_row={rows[0]}: {exc}") from exc
    with np.errstate(over="ignore",invalid="ignore"):
        volume = np.expm1(z)
    failed = ~np.isfinite(z) | ~np.isfinite(volume)
    if failed.any():
        r = int(np.flatnonzero(failed)[0])
        raise FloatingPointError(f"k={len(cols)} pattern={labels[r]} row={r} nonfinite log or inverse")
    empty = ~groups[labels].any(axis=1)
    if not np.array_equal(~np.isfinite(gain),empty):
        raise FloatingPointError(f"k={len(cols)} missing or nonfinite gain")
    cells = []
    for w,start in enumerate(range(0,n,week),1):
        block = slice(start,start+week)
        prior = np.log1p(raw[:start,target][mask[:start,target]])
        values = z[block]
        g = gain[block][~empty[block]]
        low,high = (float(prior.min()),float(prior.max())) if prior.size else (None,None)
        cells.append(dict(week=w,rows=week,empty=int(empty[block].sum()),gain_defined=len(g),
            gain_mean=float(g.mean()) if len(g) else None,gain_max=float(g.max()) if len(g) else None,
            named_available=used[block].sum(axis=0).tolist(),signed_sums=terms[block].sum(axis=0).tolist(),
            fitted_log_range=[float(values.min()),float(values.max())],prior_observed=len(prior),
            earlier_log_range=[low,high],no_history=0 if prior.size else week,
            below=int((values<low).sum()) if prior.size else None,
            above=int((values>high).sum()) if prior.size else None))
    solved = groups.any(axis=1)
    summary = dict(budget=len(cols),patterns=len(groups),nonempty=int(solved.sum()),
        backward_max=float(diagnostics[solved,0].max()) if solved.any() else None,
        forward_max=float(diagnostics[solved,1].max()) if solved.any() else None,
        weeks=cells,nonfinite_rows=0,excluded_rows=0)
    return summary, dict(local_pattern=labels,pattern_backward_forward=diagnostics,gain_l1=gain,
                         named_available=used,signed_terms=terms,fitted_log=z,fitted_volume=volume)


def training_gain(support, raw_binding, core, metadata, arrays, budget):
    """One original prefix, all six weeks. Caller verifies t46062 acceptance before scheduling."""
    manifest,boundary,partition,fit,profile = (metadata[k] for k in JSON_KEYS)
    raw_binding.validate_metadata(manifest,boundary)
    if (budget not in support.BUDGETS or tuple(support.PROBES)!=("4212","508","3802","5622")
            or (profile["schema"],profile["scheduler_task_id"],profile["node"],profile["case"],
                profile["budgets"],profile["probes"],profile["nonempty_patterns_by_budget"],
                profile["validation_or_future_read"]) !=
               (PROFILE,"t46062","node003","webtris_l0",list(support.BUDGETS),list(support.PROBES),COST,False)):
        raise ValueError("accepted M25 support identity or budget differs")
    rcond = fit["fit_scalars"]["covariance_rcond_lower_bound"]
    if (fit["schema"],fit["scheduler_task_id"],fit["node"],fit["case"],fit["target"]["boundary_task"],
            fit["training_rows"],fit["observed_training_cells"],fit["validation_or_future_read"],
            fit["model_coordinate"],fit["shrinkage_policy"],fit["fit_scalars"]["shrinkage_alpha"],rcond) != (
            FIT,"t30921","node002","webtris_l0","t7278",4032,2981017,False,
            "filled_log1p_volume_minus_fitting_observed_mean",core.SHRINKAGE_POLICY,
            0.0005041670584836225,6.788977505679722e-7):
        raise ValueError("original M25 covariance identity differs")
    for key,(name,filename,shape,dtype) in EXTRA.items():
        source = manifest if name=="boundary" else fit
        if name!="profile" and source["artifacts"][filename]!=dict(shape=shape,dtype=dtype):
            raise ValueError("original declaration differs: "+key)
    for key,spec in {**raw_binding.array_contract(),**support.AXES,**EXTRA}.items():
        if list(arrays[key].shape)!=spec[-2] or arrays[key].dtype!=np.dtype(spec[-1]):
            raise ValueError("training shape or dtype differs: "+key)
    probes = support._bind_partition(partition,arrays)
    raw,mask,ticks = (arrays[k] for k in ("raw","mask","timestamps"))
    mean,cov,center = (arrays[k] for k in ("mean_model","covariance","center"))
    if (not np.array_equal(arrays["fit_ids"],arrays["ids"]) or not np.isfinite(mean).all()
            or not np.isfinite(center).all() or not np.isfinite(cov).all() or not np.array_equal(cov,cov.T)
            or ticks[0]!=int(np.datetime64(raw_binding.FIRST,"us").astype(np.int64)) or not np.all(np.diff(ticks)==900000000)
            or not mask[:,probes].all() or mask.sum()!=support.COUNT or np.isinf(raw).any() or (raw<0).any()
            or not np.array_equal(mask,np.isfinite(raw)) or not np.array_equal(arrays["pattern_offset"],np.cumsum([0]+COST))):
        raise ValueError("training axis, observed mask, profile or fit differs")
    i = support.BUDGETS.index(budget)
    cols = arrays["ranking"][:budget]
    if profile["probe_retained_by_budget"][i]!=np.isin(probes,cols).tolist():
        raise ValueError("diagnostic input membership differs")
    start,stop = arrays["pattern_offset"][i:i+2]
    summary,tables = _diagnose(core,raw,mask,cols,probes,center,mean,cov,rcond,
        arrays["pattern_bits"][start:stop],arrays["pattern_by_row"][i]-start,support.WEEK)
    if summary["nonempty"]!=COST[i]:
        raise ValueError("nonempty solve count differs from accepted profile")
    summary.update(case="webtris_l0",profile_task="t46062",fit_task="t30921",target="5622",
        term_order=["4212","508","3802","all_other_available"],global_pattern_start=int(start),
        fit_updated=False,validation_or_future_read=False)
    return summary,tables
